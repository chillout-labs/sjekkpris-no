"""Site-owned callable for the handed-over daily job; uses the existing renderer."""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def product_scope_count(rows, product_ids):
    """Bind map cardinality to the explicit private scope, never the payload."""
    mapped_ids = [r['product_id'] for r in rows]
    if (not product_ids or not all(isinstance(i, str) and i for i in product_ids)
            or not all(isinstance(i, str) and i for i in mapped_ids)
            or len(set(product_ids)) != len(product_ids)
            or len(set(mapped_ids)) != len(mapped_ids)
            or set(product_ids) != set(mapped_ids)):
        raise ValueError('presentation_product_scope')
    return len(product_ids)


def maps():
    root = Path(os.environ['CATALOGUE_PRESENTATION_ROOT'])
    rows = json.loads((root / 'products.json').read_text())['products']
    product_scope_count(rows, json.loads((root / 'scope.json').read_text())['product_ids'])
    return rows


def expected_product_routes(payload):
    rows = maps()
    count = len(rows)
    identities = {(r['namespace'], r['local_slug']) for r in rows}
    actual = [(p['identity']['namespace'], p['identity']['local_slug'])
              for p in payload['locales']['nb']['products']]
    if (payload['property_id'] != 'sjekkpris-no' or payload['environment'] != 'test'
            or set(payload['locales']) != {'nb'} or len(actual) != count
            or len(identities) != count or set(actual) != identities):
        raise ValueError('registered_product_scope_changed')
    routes = {r['registered_url'] for r in rows}
    if len(routes) != count:
        raise ValueError('registered_product_routes_duplicate')
    return routes


def render_catalogue(verified_catalogue_path, new_site_path):
    expected_product_routes(json.loads(Path(verified_catalogue_path).read_text()))
    command = [sys.executable, str(ROOT / 'tools/render_daily_catalogue.py'),
               '--catalogue', str(verified_catalogue_path), '--site', str(new_site_path),
               '--maps', os.environ['CATALOGUE_PRESENTATION_ROOT'],
               '--baseline', os.environ['CATALOGUE_BASELINE_ROOT']]
    if os.environ.get('CATALOGUE_INDEXABLE') == 'true':
        command.append('--indexable')
    result = subprocess.run(command, capture_output=True, timeout=300)
    if result.returncode:
        # Neither source input nor subprocess exceptions belong in Actions output.
        raise ValueError('existing_catalogue_renderer_failed')
