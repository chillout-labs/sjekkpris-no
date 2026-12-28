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


def select_presentation(authorized, delivered_scope, payload, *,
                        published_product_routes, published_category_routes):
    """Project a separately verified exact delivery onto authorized presentation.

    The caller supplies a separately verified EXACT delivered Scope. Never derive
    authorization from payload membership or reinterpret the existing Scope as
    an upper bound. Missing public pages require retained, qualified input; old
    HTML/offers are not a fallback. Returns the existing three-file map format.
    """
    import copy
    import re
    from category_catalog import category_index

    upper = authorized['scope.json']
    rows = authorized['products.json']['products']
    product_scope_count(rows, upper['product_ids'])
    scope_keys = ('property_id', 'environment', 'locale')
    if (any(delivered_scope.get(k) != upper[k] for k in scope_keys)
            or any(any(doc.get(k) != upper[k] for k in scope_keys)
                   for doc in authorized.values())
            or payload.get('property_id') != upper['property_id']
            or payload.get('environment') != upper['environment']
            or set(payload['locales']) != {upper['locale']}):
        raise ValueError('selection_scope_mismatch')
    ids = delivered_scope['product_ids']
    product_scope_count([{'product_id': i} for i in ids], ids)
    if not set(ids) <= set(upper['product_ids']):
        raise ValueError('selection_outside_authorized_scope')
    selected = [r for r in rows if r['product_id'] in set(ids)]
    identities = {(r['namespace'], r['local_slug']): r['product_id'] for r in rows}
    routes = [r['registered_url'] for r in rows]
    if (len(identities) != len(rows) or len(set(routes)) != len(rows)
            or any(not isinstance(r, str) or not re.fullmatch(r'/p/[a-z0-9-]+/', r) for r in routes)):
        raise ValueError('selection_map_collision_or_pending_route')
    locale = payload['locales'][upper['locale']]
    details = locale['products']
    actual_ids = [identities.get((p['identity']['namespace'], p['identity']['local_slug']))
                  for p in details]
    if len(details) != len(ids) or set(actual_ids) != set(ids):
        raise ValueError('selection_delivered_identity_mismatch')
    cards = locale['catalogue']['products']
    if (len(cards) != len(ids) or
            {(p['namespace'], p['local_slug']) for p in cards} !=
            {(r['namespace'], r['local_slug']) for r in selected}):
        raise ValueError('selection_catalogue_identity_mismatch')
    selected_routes = {r['registered_url'] for r in selected}
    if not set(published_product_routes) <= selected_routes:
        raise ValueError('selection_public_product_retention_required')
    categories = authorized['categories.json']['categories']
    cm = {r['category_id']: r for r in categories}
    croutes = [r['registered_url'] for r in categories]
    if (len(cm) != len(categories) or len(set(croutes)) != len(categories)
            or any(not isinstance(r, str) or not re.fullmatch(r'/k/[a-z0-9-]+/', r) for r in croutes)):
        raise ValueError('selection_category_collision_or_pending_route')
    nodes = category_index(cards)
    if not set(nodes) <= set(cm):
        raise ValueError('selection_category_outside_map')
    for key, node in nodes.items():
        if cm[key]['parent_id'] != node['parent'] or cm[key]['path_ids'] != node['ancestors'] + [key]:
            raise ValueError('selection_category_path_mismatch')
    if not set(published_category_routes) <= {cm[k]['registered_url'] for k in nodes}:
        raise ValueError('selection_public_category_retention_required')
    result = copy.deepcopy(authorized)
    result['products.json']['products'] = copy.deepcopy(selected)
    result['categories.json']['categories'] = copy.deepcopy([r for r in categories if r['category_id'] in nodes])
    # Keep scope/property/budget fields exactly; change ONLY explicit membership.
    result['scope.json']['product_ids'] = list(ids)
    return result


def selection_scope(authorized, metadata, payload, *, profile_sha256):
    """Site mapping boundary AFTER existing producer descriptor/payload verifier.

    Opt-in v3 binds the separately configured upper map and profile. This helper
    does not fetch data, authorize products or replace expiry/revoke validation.
    """
    import re
    from tools.catalogue_content import digest
    upper = authorized['scope.json']
    rows = authorized['products.json']['products']
    product_scope_count(rows, upper['product_ids'])
    def document(ids):
        return {k: upper[k] for k in ('property_id', 'environment', 'locale')} | {
            'product_ids_sha256': digest(sorted(ids))}
    expected = {'version': 'chillout.catalogue-selection.v1',
                'profile_sha256': profile_sha256,
                'authorized_scope': document(upper['product_ids'])}
    if (metadata.get('version') != 'chillout.catalogue-files.v3'
            or not isinstance(profile_sha256, str)
            or not re.fullmatch('[a-f0-9]{64}', profile_sha256)
            or metadata.get('selection') != expected
            or metadata.get('selection_sha256') != digest({k: metadata[k] for k in
                ('selection', 'scope', 'payload_sha256', 'manifest_sha256')})):
        raise ValueError('selection_binding_mismatch')
    identities = {(r['namespace'], r['local_slug']): r['product_id'] for r in rows}
    if len(identities) != len(rows):
        raise ValueError('selection_map_identity_collision')
    details = payload['locales'][upper['locale']]['products']
    ids = [identities.get((p['identity']['namespace'], p['identity']['local_slug'])) for p in details]
    product_scope_count([{'product_id': i} for i in ids], ids)
    if (metadata['scope'] != document(ids) or metadata['product_count'] != len(ids)
            or metadata['payload_product_count'] != len(ids)):
        raise ValueError('selection_exact_scope_mismatch')
    return {k: upper[k] for k in ('property_id', 'environment', 'locale')} | {'product_ids': ids}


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
