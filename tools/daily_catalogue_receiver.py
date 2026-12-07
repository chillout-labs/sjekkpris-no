"""Site-owned callable for the handed-over daily job; uses the existing renderer."""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def maps():
    root = Path(os.environ['CATALOGUE_PRESENTATION_ROOT'])
    rows = json.loads((root / 'products.json').read_text())['products']
    return rows


def expected_product_routes(payload):
    rows = maps()
    identities = {(r['namespace'], r['local_slug']) for r in rows}
    actual = [(p['identity']['namespace'], p['identity']['local_slug'])
              for p in payload['locales']['nb']['products']]
    if (payload['property_id'] != 'sjekkpris-no' or payload['environment'] != 'test'
            or set(payload['locales']) != {'nb'} or len(actual) != 157
            or len(identities) != 157 or set(actual) != identities):
        raise ValueError('registered_product_scope_changed')
    routes = {r['registered_url'] for r in rows}
    if len(routes) != 157:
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
