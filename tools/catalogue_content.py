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


def renderer_inputs():
    """Hash site-owned code/assets, runtime versions and non-secret render options.

    Deliberately over-inclusive: a changed helper must never leave stale HTML.
    No credentials, volatile cache files or private per-run data participate.
    """
    import platform
    import importlib.metadata
    import os
    root = Path(__file__).resolve().parents[1]
    files = set(root.glob('*.py')) | set((root / 'tools').rglob('*.py'))
    files |= {p for p in (root / 'assets').rglob('*') if p.is_file()}
    files |= set((root / '.github/workflows').glob('*.yml'))
    files |= set(root.glob('*requirements*.txt'))
    rows = []
    for path in sorted(files):
        if path.is_symlink():
            raise ValueError('catalogue_renderer_input_symlink')
        rows.append((path.relative_to(root).as_posix(), hashlib.sha256(path.read_bytes()).hexdigest()))
    try:
        pillow_version = importlib.metadata.version('Pillow')
    except importlib.metadata.PackageNotFoundError:
        pillow_version = None  # Optional; the daily renderer uses the standard library.
    return digest({'files': rows, 'python': platform.python_version(),
                   'authorized_presentation': inventory(Path(os.environ['CATALOGUE_AUTHORIZED_PRESENTATION_ROOT']))
                       if os.environ.get('CATALOGUE_AUTHORIZED_PRESENTATION_ROOT') else None,
                   'pillow': pillow_version,
                   'origin': os.environ.get('CHILLOUT_ORIGIN', ''),
                   'indexable': os.environ.get('CATALOGUE_INDEXABLE') == 'true'})


def content_proof(path, metadata, presentation_root, site, renderer_sha256=None):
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
    if metadata.get('selection') is not None:
        basis['selection'] = metadata['selection']
    basis['renderer_sha256'] = renderer_sha256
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
