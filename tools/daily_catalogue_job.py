"""Website-owned single catalogue job. Reuses verified receive and existing renderer.

No deploy, owner-review fabrication, GitHub dispatch or account changes. A caller
provides the existing website receiver callable, never executable code from input.
"""

import hashlib
import json
import os
import tempfile
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path


@contextmanager
def exclusive(root):
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (root / "job.lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt

            lock.seek(0)
            lock.write(b"0")
            lock.flush()
            lock.seek(0)
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                raise ValueError("catalogue_job_busy") from None
        else:
            import fcntl

            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                raise ValueError("catalogue_job_busy") from None
        try:
            yield
        finally:
            if os.name == "nt":
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(lock, fcntl.LOCK_UN)


def inventory(root, *, exclude=()):
    rows = []
    for path in sorted(Path(root).rglob("*")):
        if path.is_symlink():
            raise ValueError("catalogue_job_symlink")
        if path.is_file():
            if path.relative_to(root).as_posix() in exclude:
                continue
            rows.append(
                (
                    path.relative_to(root).as_posix(),
                    hashlib.sha256(path.read_bytes()).hexdigest(),
                )
            )
    return hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest()


def checkpoint(path, document):
    pending = path.with_suffix(".pending")
    with pending.open("w", encoding="utf-8") as out:
        json.dump(document, out, sort_keys=True)
        out.flush()
        os.fsync(out.fileno())
    os.replace(pending, path)


RECEIPT_NAME = "catalogue-version.json"
RECEIPT_VERSION = "sjekkpris.catalogue-publication.v1"
RECEIPT_VERSION_MULTI = "sjekkpris.catalogue-publication.v2"
DESCRIPTOR_VERSION_MULTI = "chillout.catalogue-files.v2"


def source_metadata(metadata):
    """Use the verified descriptor's explicit source contract, never payload guesses."""
    version = metadata.get("version", "chillout.catalogue-files.v1")
    if version in (DESCRIPTOR_VERSION_MULTI, "chillout.catalogue-files.v3"):
        runs = metadata.get("source_runs")
        if (
            "source_run" in metadata
            or not isinstance(runs, dict)
            or not runs
            or any(not isinstance(k, str) or not k
                   or not isinstance(v, str) or not v for k, v in runs.items())
        ):
            raise ValueError("catalogue_job_source_metadata_invalid")
        return {"source_runs": dict(runs)}
    if (
        version != "chillout.catalogue-files.v1"
        or "source_runs" in metadata
        or not isinstance(metadata.get("source_run"), str)
        or not metadata["source_run"]
    ):
        raise ValueError("catalogue_job_source_metadata_invalid")
    return {"source_run": metadata["source_run"]}


def version_key(metadata):
    value = {
        key: metadata[key]
        for key in (
            "export_id",
            "revision",
            "delivery_revision",
            "payload_sha256",
        )
    }
    value.update(source_metadata(metadata))
    if "source_runs" in value:
        value["version"] = metadata.get("version", DESCRIPTOR_VERSION_MULTI)
    if metadata.get("version") == "chillout.catalogue-files.v3":
        value["selection_sha256"] = metadata["selection_sha256"]
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def publication_receipt(metadata):
    source = source_metadata(metadata)
    multiple = "source_runs" in source
    source_bytes = (
        json.dumps(source["source_runs"], sort_keys=True, separators=(",", ":")).encode()
        if multiple else source["source_run"].encode()
    )
    return {
        "version": RECEIPT_VERSION_MULTI if multiple else RECEIPT_VERSION,
        "catalogue_version_sha256": version_key(metadata),
        "payload_sha256": metadata["payload_sha256"],
        "source_sha256": hashlib.sha256(source_bytes).hexdigest(),
        "evaluated_at": metadata["evaluated_at"],
        "delivery_revision": metadata["delivery_revision"],
    }


def read_served_receipt(*, opener=None):
    """No auth, redirects, environment proxies, arbitrary URLs or retries."""
    import re
    from urllib.error import HTTPError
    from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    opener = opener or build_opener(ProxyHandler({}), NoRedirect())
    try:
        with opener.open(
            Request(
                "https://sjekkpris.no/" + RECEIPT_NAME,
                headers={
                    "Cache-Control": "no-cache",
                    "User-Agent": "SjekkPris-Catalogue-Receipt/1.0 (+https://sjekkpris.no/)",
                },
            ),
            timeout=30,
        ) as response:
            if response.status != 200:
                raise ValueError("catalogue_publication_receipt_unavailable")
            raw = response.read(4097)
    except HTTPError as error:
        if error.code == 404:
            return None
        raise ValueError("catalogue_publication_receipt_unavailable") from None
    if len(raw) > 4096:
        raise ValueError("catalogue_publication_receipt_invalid")
    value = json.loads(raw)
    if (
        not isinstance(value, dict)
        or set(value)
        != {
            "version",
            "catalogue_version_sha256",
            "payload_sha256",
            "source_sha256",
            "evaluated_at",
            "delivery_revision",
        }
        or value["version"] not in (RECEIPT_VERSION, RECEIPT_VERSION_MULTI)
        or any(
            not isinstance(value[k], str) or not re.fullmatch("[a-f0-9]{64}", value[k])
            for k in ("catalogue_version_sha256", "payload_sha256", "source_sha256")
        )
        or type(value["delivery_revision"]) is not int
        or value["delivery_revision"] < 1
        or datetime.fromisoformat(value["evaluated_at"]).utcoffset() is None
    ):
        raise ValueError("catalogue_publication_receipt_invalid")
    return value


def run_once(*, root, receiver, receive_catalogue, published_receipt=lambda: None, expected_product_routes=None,
             semantic_baseline=None, presentation_root=None, renderer_fingerprint=None):
    """Receiver writes complete website into a new path; failure preserves prior candidate.

    Only the final verified catalogue path crosses this boundary. No raw catalogue
    or private metadata belongs in a public Actions artifact or site directory.
    """
    from tools.delivery_candidate import inspect

    start = time.monotonic()
    root = Path(root)
    with exclusive(root):
        path, metadata = receive_catalogue()
        key = version_key(metadata)
        receipt = published_receipt()
        if receipt is not None and (
            metadata["delivery_revision"] < receipt["delivery_revision"]
            or datetime.fromisoformat(metadata["evaluated_at"])
            < datetime.fromisoformat(receipt["evaluated_at"])
        ):
            raise ValueError("catalogue_job_older_than_publication")
        semantic = semantic_baseline is not None
        if semantic != (presentation_root is not None):
            raise ValueError("catalogue_job_semantic_context_incomplete")
        if receipt is not None and receipt == publication_receipt(metadata) and not semantic:
            result = {
                "status": "already_published",
                "seconds": time.monotonic() - start,
                **source_metadata(metadata),
                "catalogue_version_sha256": key,
                "published": False,
                "existing_publication_verified": True,
            }
            checkpoint(root / "observed-publication.json", result)
            return result
        renderer_sha = renderer_fingerprint() if renderer_fingerprint is not None else None
        if semantic and renderer_sha is not None:
            from tools.catalogue_content import content_proof, unchanged_content

            # The baseline was downloaded and bound to the actual served receipt.
            # Its full tree is verified again before trusting its content proof.
            proposed = content_proof(path, metadata, presentation_root, semantic_baseline, renderer_sha)
            if unchanged_content(semantic_baseline, receipt, proposed):
                payload = json.loads(path.read_bytes())
                _, actual_routes, _ = inspect(semantic_baseline)
                if expected_product_routes is None or actual_routes != expected_product_routes(payload):
                    raise ValueError("catalogue_job_product_routes_changed")
                # This is an authorization/currentness read, never a cached grant.
                # Expiry/revocation failures propagate; no rendering or retry.
                _, after = receive_catalogue()
                if after != metadata:
                    raise ValueError("catalogue_job_source_changed_during_build")
                checked = content_proof(path, after, presentation_root, semantic_baseline,
                                        renderer_fingerprint())
                if checked != proposed:
                    raise ValueError("catalogue_job_inputs_changed")
                if published_receipt() != receipt:
                    raise ValueError("public_baseline_changed")
                result = {
                    "status": "content_unchanged", "published": False,
                    "existing_publication_verified": True,
                    "catalogue_version_sha256": key,
                    "published_catalogue_version_sha256": receipt["catalogue_version_sha256"],
                    "seconds": time.monotonic() - start,
                }
                checkpoint(root / "observed-publication.json", result)
                return result
        current = root / "candidate.json"
        prior = json.loads(current.read_text()) if current.exists() else None
        version = metadata["payload_sha256"]
        if prior and prior.get("catalogue_version_sha256") == key and not semantic:
            site = root / prior["site"]
            if inventory(site) != prior["site_tree_sha256"]:
                raise ValueError("catalogue_job_candidate_changed")
            observed = prior | {
                "status": "unchanged",
                "seconds": time.monotonic() - start,
                **source_metadata(metadata),
                "evaluated_at": metadata["evaluated_at"],
                "catalogue_delivery_revision": metadata["delivery_revision"],
                "last_checked_at": datetime.now(UTC).isoformat(),
            }
            checkpoint(current, observed)
            return observed
        output = root / ("site-" + metadata["export_id"])
        if output.exists():
            raise ValueError("catalogue_job_unknown_previous_attempt")
        staging = Path(tempfile.mkdtemp(prefix=".candidate-", dir=root))
        site = staging / "site"
        # The existing website receiver owns templates, category URLs and rendering.
        receiver(path, site)
        # A separate current-read boundary after the renderer, not a retry.
        _, after = receive_catalogue()
        if version_key(after) != key or (semantic and after != metadata):
            raise ValueError("catalogue_job_source_changed_during_build")
        checkpoint(site / RECEIPT_NAME, publication_receipt(metadata))
        _, actual_routes, _ = inspect(site)
        payload = json.loads(path.read_text(encoding="utf-8"))
        expected_routes = {
            "/p/"
            + item["identity"]["namespace"]
            + "/"
            + item["identity"]["local_slug"]
            + "/"
            for locale in payload["locales"].values()
            for item in locale["products"]
        }
        if expected_product_routes is not None:
            expected_routes = expected_product_routes(payload)
        if actual_routes != expected_routes:
            raise ValueError("catalogue_job_product_routes_changed")
        if semantic:
            from tools.catalogue_content import content_proof, unchanged_content, CONTENT_NAME

            if renderer_fingerprint is not None and renderer_fingerprint() != renderer_sha:
                raise ValueError("catalogue_job_inputs_changed")
            proof = content_proof(path, metadata, presentation_root, site, renderer_sha)
            if renderer_sha is not None and proof['input_sha256'] != proposed['input_sha256']:
                raise ValueError("catalogue_job_inputs_changed")
            if unchanged_content(semantic_baseline, receipt, proof):
                # Recheck the actual served version even though no deploy follows.
                if published_receipt() != receipt:
                    raise ValueError("public_baseline_changed")
                import shutil

                shutil.rmtree(staging)
                result = {
                    "status": "content_unchanged", "published": False,
                    "existing_publication_verified": True,
                    "catalogue_version_sha256": key,
                    "published_catalogue_version_sha256": receipt["catalogue_version_sha256"],
                    "seconds": time.monotonic() - start,
                }
                checkpoint(root / "observed-publication.json", result)
                return result
            checkpoint(site / CONTENT_NAME, proof)
        tree = inventory(site)
        os.rename(site, output)
        staging.rmdir()
        result = {
            "version": 1,
            "payload_sha256": version,
            "catalogue_version_sha256": key,
            "export_id": metadata["export_id"],
            **source_metadata(metadata),
            "evaluated_at": metadata["evaluated_at"],
            "catalogue_delivery_revision": metadata["delivery_revision"],
            "site": output.name,
            "site_tree_sha256": tree,
            "received_at": datetime.now(UTC).isoformat(),
            "seconds": time.monotonic() - start,
            "status": "candidate_ready",
            "published": False,
        }
        if semantic:
            from tools.catalogue_content import digest

            result["received_metadata_sha256"] = digest(metadata)
        checkpoint(current, result)
        return result


def main():
    import argparse
    import importlib.util
    import re

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", required=True, type=Path)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--http-url", required=True)
    parser.add_argument("--receiver-file", required=True, type=Path)
    parser.add_argument("--receiver-sha256", required=True)
    args = parser.parse_args()
    try:
        from chillout.taxonomy.model import Refused
    except ImportError:
        parser.exit(1, "catalogue_receiver_not_installed; no request sent\n")
    try:
        if args.root.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
            raise ValueError("catalogue_job_private_root_required")
        if (
            not args.receiver_file.is_file()
            or args.receiver_file.is_symlink()
            or not re.fullmatch("[a-f0-9]{64}", args.receiver_sha256)
            or hashlib.sha256(args.receiver_file.read_bytes()).hexdigest()
            != args.receiver_sha256
        ):
            raise ValueError("website_receiver_entry_missing_or_changed")
        spec = importlib.util.spec_from_file_location(
            "existing_website_receiver", args.receiver_file
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        receiver = getattr(module, "render_catalogue", None)
        if not callable(receiver):
            raise TypeError("website_receiver_entry_missing_or_changed")
        from chillout.catalogue_files import Scope, receive
        from chillout.http_catalogue import HttpCatalogue
        from chillout.product_plan import private_read
        from chillout.taxonomy.model import Refused

        config = json.loads(private_read(args.scope, 1024 * 1024))
        limit = config.pop("max_payload_bytes")
        config["product_ids"] = tuple(config["product_ids"])
        scope = Scope(**config)

        def receive_catalogue():
            channel = HttpCatalogue(
                args.http_url, os.environ.get("CHILLOUT_READ_KEY", ""), limit=limit
            )
            try:
                channel.preflight()
                return receive(
                    channel,
                    scope=scope,
                    destination=args.root / "catalogues",
                    limit=limit,
                )
            finally:
                channel.close()

        result = run_once(
            root=args.root,
            receiver=receiver,
            receive_catalogue=receive_catalogue,
            published_receipt=read_served_receipt,
            expected_product_routes=getattr(module, "expected_product_routes", None),
        )
        # Private manifest contains actual source/date and checked candidate. Public console only fixed stats.
        print(
            json.dumps(
                {
                    "status": result["status"],
                    "seconds": result["seconds"],
                    "published": False,
                }
            )
        )
    except (ValueError, OSError, ImportError, KeyError, TypeError) as error:
        code = (
            "website_receiver_entry_missing_or_changed"
            if str(error) == "website_receiver_entry_missing_or_changed"
            else "daily_catalogue_job_stopped"
        )
        parser.exit(1, code + "; previous website preserved\n")
    except Refused as error:
        parser.exit(1, error.code + "; previous website preserved\n")
    except Exception:  # noqa: BLE001 -- never expose private receiver inputs in public logs
        parser.exit(1, "daily_catalogue_job_stopped; previous website preserved\n")


if __name__ == "__main__":
    main()
