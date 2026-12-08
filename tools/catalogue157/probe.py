"""Private file-to-site receiver probe; never connects to Chillout or publishes."""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import resource
import sys
import time
from urllib.parse import parse_qs, unquote, urlsplit

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "site"))
import build
import check_output

PROPERTY = "sjekkpris-no"
ORIGIN = os.environ["CHILLOUT_ORIGIN"]
PINNED_SHA256 = "a8602cac0f86a7de4d9a21060581d5e1e1fc2fea2a5e175be859b2de1eb33a59"

class FileCatalogue:
    """Serve the existing read contract from the transferred bytes, unchanged."""
    def __init__(self, payload: dict, *, current_offers: bool = False):
        if payload.get("property_id") != PROPERTY or payload.get("domain") != "sjekkpris.no":
            raise ValueError("Unexpected property")
        self.locale = payload["locales"]["nb"]
        self.catalogue = self.locale["catalogue"]
        self.products = {}
        for product in self.locale["products"]:
            identity = product["identity"]
            key = (identity["namespace"], identity["local_slug"])
            if key in self.products or product.get("property_id") != PROPERTY:
                raise ValueError("Duplicate route or wrong property")
            self.products[key] = product
        routes = [(p["namespace"], p["local_slug"]) for p in self.catalogue["products"]]
        if len(routes) != len(set(routes)) or set(routes) != set(self.products):
            raise ValueError("Catalogue and details differ")
        self.presented_without_offers = []
        if current_offers:
            cards = []
            for card in self.catalogue["products"]:
                key = (card["namespace"], card["local_slug"])
                detail = self.products[key]
                eligible = any(o.get("ranking", {}).get("item_price", {}).get("ranking_eligible") is True
                               for o in detail["offers"])
                if card["lowest_item_price"] is None and not eligible:
                    # Display Chillout's existing eligibility decision; never
                    # infer stock/absence or recompute a price winner here.
                    assert detail["lowest_item_price"] is None
                    assert detail["lowest_known_total_price"] is None
                    self.products[key] = {**detail, "offers": []}
                    card = {**card, "offer_count": 0}
                    self.presented_without_offers.append(key)
                cards.append(card)
            self.catalogue = {**self.catalogue, "products": cards}
        self.requests = 0

    def get(self, url: str) -> dict:
        parsed = urlsplit(url)
        if parsed.scheme or parsed.netloc or parse_qs(parsed.query) != {"locale": ["nb"]}:
            raise ValueError("Unsupported local lookup")
        self.requests += 1
        prefix = f"/api/v1/properties/{PROPERTY}/catalogue"
        if parsed.path == prefix:
            return self.catalogue
        rest = parsed.path.removeprefix(prefix + "/").split("/")
        if parsed.path.startswith(prefix + "/") and len(rest) == 3 and rest[-1] == "offers":
            return self.products[(unquote(rest[0]), unquote(rest[1]))]
        raise ValueError("Unknown local lookup")

def main() -> None:
    current_offers = sys.argv[1:] == ["--current-offers"]
    if sys.argv[1:] and not current_offers:
        raise SystemExit("Usage: python probe.py [--current-offers]")
    started = time.perf_counter()
    raw = (ROOT / "input/catalogue.json").read_bytes()
    control = json.loads((ROOT / "input/control-metadata.json").read_bytes())
    digest = hashlib.sha256(raw).hexdigest()
    assert digest == PINNED_SHA256 == control["payload_sha256"]
    assert len(raw) == control["payload_bytes"] == 787950
    assert control["contract_version"] == "chillout.catalogue-export.v1"
    assert control["state"] == "ready" and control["revision"] == 3
    client = FileCatalogue(json.loads(raw), current_offers=current_offers)
    assert len(client.products) == control["product_count"] == 157
    load_seconds = time.perf_counter() - started
    os.environ["CHILLOUT_ORIGIN"] = ORIGIN
    os.environ.pop("CHILLOUT_READ_KEY", None)
    network_attempts = []
    def no_network(event, args):
        if event in {"socket.connect", "socket.getaddrinfo"}:
            network_attempts.append(event)
            raise RuntimeError("This private build must not use network")
    sys.addaudithook(no_network)
    label = "current-offers" if current_offers else "unchanged"
    out = ROOT / "output" / (label + "-site")
    started = time.perf_counter()
    count = build.build(client, out, base="/", noindex=True)
    render_seconds = time.perf_counter() - started
    started = time.perf_counter()
    problems = check_output.check(out)
    output_check_seconds = time.perf_counter() - started
    assert not problems, problems
    assert count == 157
    search = json.loads((out / "search-index.json").read_bytes())
    pages = list((out / "p").glob("*/*/index.html"))
    assert len(pages) == len(search) == 157
    assert all('<meta name="robots" content="noindex">' in p.read_text() for p in out.rglob("*.html"))
    assert not network_attempts
    expected_search = {f"/p/{p['namespace']}/{p['local_slug']}/": p
                       for p in client.catalogue["products"]}
    assert {p["url"] for p in search} == set(expected_search)
    for item in search:
        assert item["name"] == expected_search[item["url"]]["local_name"]
    if current_offers:
        assert len(client.presented_without_offers) == 11
        for ns, slug in client.presented_without_offers:
            page = (out / "p" / ns / slug / "index.html").read_text()
            assert "Ingen tilbud akkurat nå." in page
            assert "https://sjekkpris.no/go/" not in page
            assert '<td class="sp-stock">' not in page
            assert '<table class="sp-offers' not in page
    report = {
        "kind": "private_receiver_probe",
        "renderer_commit": "b1e18b31e1c75401c3e8479bb948d6f85a7d9f38",
        "catalogue_sha256": digest, "catalogue_bytes": len(raw),
        "source_run": control["source_run"],
        "evaluated_at": control["evaluated_at"],
        "property_id": PROPERTY,
        "product_pages": len(pages),
        "search_products": len(search),
        "search_with_price": sum(p["price"] is not None for p in search),
        "search_without_price": sum(p["price"] is None for p in search),
        "category_pages": len(list((out / "kategori").glob("*/index.html"))),
        "all_html_pages": len(list(out.rglob("*.html"))),
        "input_load_seconds": load_seconds,
        "render_seconds": render_seconds,
        "output_check_seconds": output_check_seconds,
        "local_lookups": client.requests,
        "network_attempts": len(network_attempts),
        "peak_process_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "output_leak_check": "PASS",
        "noindex": True,
        "public_publication": False,
        "data_mutation": False,
        "view": label,
        "hidden_ineligible_offer_rows": len(client.presented_without_offers),
        "complete_publication_parity": False,
        "known_review_items": [
            ("11 ineligible historical rows hidden by explicit display projection; raw data unchanged"
             if current_offers else "Historical ineligible offer rows are still shown by legacy renderer"),
            "No canonical, sitemap or Product JSON-LD is generated by this legacy build",
            "Image bytes and live clickout destinations are not requested in this test",
            "This proves this Chat7 Work receipt, not another Work session",
        ],
    }
    (ROOT / "output" / (label + "-report.json")).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()

