# Exact presentation helpers from Chillout 44db0d58; no Core/DB runtime imported.
import json,re
from html import escape
def _schema(name, path, *, model=None, selected=None, comparison=None, states=None):
    value = {
        "@context": "https://schema.org",
        "@type": "ProductGroup" if model else "Product",
        "name": name,
        "url": "https://sjekkpris.no" + path,
    }
    if model:
        value["@id"] = value["url"] + "#model-presentation"
        value["variesBy"] = "https://schema.org/color"
        value["hasVariant"] = [
            {
                "@type": "Product",
                "name": name + " – " + v["label"],
                "color": v["label"],
                "url": value["url"] + "?farge=" + v["selector"],
            }
            for v in model["members"]
        ]
        for item, member in zip(value["hasVariant"], model["members"], strict=True):
            projection = (
                states[(model["reference"], member["selector"])]["projection"] if states else None
            )
            if projection:
                _schema_facts(item, projection["comparison"], projection["image"])
    if selected:
        value["color"] = selected["label"]
    image = (comparison or {}).get("identity", {}).get("image")
    if image:
        value["image"] = image["url"]
    if not model and comparison:
        _schema_facts(value, comparison, image)
    # No invented availability, rating, shipping, aggregate model price or identifiers.
    return value

def _schema_facts(value, comparison, image):
    if image:
        value["image"] = image["url"]
    offers = []
    for row in comparison["offers"]:
        price = row.get("item_price")
        link = row.get("link") or {}
        path = link.get("clickout_url")
        eligible = ((row.get("ranking") or {}).get("item_price") or {}).get("ranking_eligible")
        if (
            not price
            or not isinstance(path, str)
            or link.get("clickout_available") is not True
            or eligible is not True
            or not re.fullmatch(r"/go/tgt_[A-Za-z0-9]+", path)
        ):
            continue
        minor = price["minor"]
        if type(minor) is not int or minor < 0:
            raise ValueError("source money")
        offers.append(
            {
                "@type": "Offer",
                "price": f"{minor // 100}.{minor % 100:02}",
                "priceCurrency": price["currency"],
                "url": "https://sjekkpris.no" + path,
                "seller": {"@type": "Organization", "name": row["advertiser"]},
            }
        )
    if offers:
        value["offers"] = offers

def _clean(html, path, name, replacements, *, schema=None):
    import analytics_consent

    for markup in (
        analytics_consent.head_markup(),
        analytics_consent.body_markup(),
        analytics_consent.footer_link(),
    ):
        html = html.replace(markup, "")
    html = html.replace("<summary>", '<summary aria-label="Meny">', 1)
    for old, new in sorted(replacements.items(), key=lambda x: -len(x[0])):
        html = html.replace(old, new)
    # Keep the existing opaque /go/ binding, but make its preview destination
    # loopback-local. Never follow or copy a provider URL into the artifact.
    html = re.sub(r'href="https://[^"/]+(/go/[A-Za-z0-9_-]+)"', r'href="\1"', html)
    canonical = "https://sjekkpris.no" + path
    extra = (
        '<link rel="canonical" href="' + escape(canonical, quote=True) + '">'
        '<meta name="description" content="'
        + escape(name + " – produktinformasjon og priser hos SjekkPris.", quote=True)
        + '">'
    )
    if schema:
        extra += (
            '<script type="application/ld+json">'
            + json.dumps(schema, ensure_ascii=False).replace("<", "\\u003c")
            + "</script>"
        )
    if '<meta name="robots" content="noindex">' not in html:
        raise ValueError("noindex missing")
    html = re.sub(
        r"(<main[^>]*>)",
        r'\1<aside class="sp-panel" '
        r'aria-label="Privat forhåndsvisning"><p>Privat readinessbygg · '
        r"datert øyeblikksbilde. Butikkhandlinger er sperret.</p></aside>",
        html,
        count=1,
    )
    extra += "<style>.sp-listing h1{overflow-wrap:anywhere}</style>"
    return html.replace("</head>", extra + "</head>")

