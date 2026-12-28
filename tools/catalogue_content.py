"""Conservative content no-op over verified input and the complete public tree.

Not a freshness or authority check. The existing receiver and post-build current
read must succeed first. Only hashes cross into the public content proof.
"""
import hashlib
import json
import re
from pathlib import Path

from tools.daily_catalogue_job import inventory, publication_receipt, RECEIPT_NAME, source_metadata

CONTENT_NAME = "catalogue-content.json"
VERSION = "sjekkpris.catalogue-content.v1"


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                    ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def content_tree(root):
    return inventory(root, exclude=(RECEIPT_NAME, CONTENT_NAME))


def content_proof(path, metadata, presentation_root, site):
    raw = Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != metadata["payload_sha256"]:
        raise ValueError("catalogue_content_input_changed")
    # No recursive field deletion: every payload field, including observation
    # dates, eligibility and future extension fields, participates unchanged.
    # Export ID, journal/delivery revision and evaluation time are transport
    # metadata. Expiry and source binding deliberately remain significant.
    basis = {key: metadata[key] for key in (
        "contract_version", "scope", "product_count", "payload_product_count",
        "expires_at", "payload_sha256",
    )}
    basis.update(source_metadata(metadata))
    basis["presentation_sha256"] = inventory(Path(presentation_root))
    return {
        "version": VERSION,
        "input_sha256": digest(basis),
        "content_tree_sha256": content_tree(site),
        "publication_sha256": digest(publication_receipt(metadata)),
    }


def unchanged_content(baseline, served_receipt, candidate):
    """Missing legacy proof forces a normal candidate, never an inferred no-op."""
    root = Path(baseline)
    path = root / CONTENT_NAME
    if not path.exists():
        return False
    if path.is_symlink() or path.stat().st_size > 1024:
        raise ValueError("catalogue_content_proof_invalid")
    proof = json.loads(path.read_bytes())
    if (not isinstance(proof, dict) or set(proof) != set(candidate)
            or proof.get("version") != VERSION
            or any(not isinstance(proof[k], str) or not re.fullmatch("[a-f0-9]{64}", proof[k])
                   for k in ("input_sha256", "content_tree_sha256", "publication_sha256"))
            or served_receipt is None
            or json.loads((root / RECEIPT_NAME).read_bytes()) != served_receipt
            or proof["publication_sha256"] != digest(served_receipt)
            or proof["content_tree_sha256"] != content_tree(root)):
        raise ValueError("catalogue_content_proof_invalid")
    return all(proof[k] == candidate[k] for k in ("input_sha256", "content_tree_sha256"))
