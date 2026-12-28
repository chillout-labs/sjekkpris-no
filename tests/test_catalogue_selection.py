"""Explicit subset projection; synthetic data only. No changed HTTP Scope."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from test_declared_catalogue_scope import presentation, payload, unpack
from tools.daily_catalogue_receiver import select_presentation, selection_scope, expected_product_routes


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.upper = presentation(4)
        self.exact = presentation(3)
        self.data = payload(self.exact)
        for detail in self.data['locales']['nb']['products']:
            detail.pop('product_id', None)

    def select(self, **overrides):
        args = dict(authorized=self.upper, delivered_scope=self.exact['scope.json'], payload=self.data,
                    published_product_routes={'/p/fixture-0/', '/p/fixture-1/'},
                    published_category_routes={'/k/fixture/'})
        return select_presentation(**(args | overrides))

    def metadata(self):
        from tools.catalogue_content import digest
        def scope(doc):
            s = doc['scope.json']
            return {k: s[k] for k in ('property_id', 'environment', 'locale')} | {
                'product_ids_sha256': digest(sorted(s['product_ids']))}
        d = dict(version='chillout.catalogue-files.v3', scope=scope(self.exact),
                 product_count=3, payload_product_count=3, payload_sha256='b'*64,
                 manifest_sha256='c'*64, selection=dict(version='chillout.catalogue-selection.v1',
                 profile_sha256='a'*64, authorized_scope=scope(self.upper)))
        d['selection_sha256'] = digest({k: d[k] for k in
            ('selection', 'scope', 'payload_sha256', 'manifest_sha256')})
        return d

    def test_v3_maps_pid_free_payload_and_binds_exact_and_upper_hashes(self):
        d = self.metadata()
        scope = selection_scope(self.upper, d, self.data, profile_sha256='a'*64)
        self.assertEqual(scope, self.exact['scope.json'])
        result = self.select(delivered_scope=scope)
        self.assertEqual(result, self.exact)
        for field in ('scope', 'selection', 'payload_sha256', 'manifest_sha256'):
            bad = copy.deepcopy(d)
            bad[field] = {} if isinstance(bad[field], dict) else 'd'*64
            with self.subTest(field=field), self.assertRaises(ValueError):
                selection_scope(self.upper, bad, self.data, profile_sha256='a'*64)
        for profile in ('', 'b'*64):
            with self.assertRaises(ValueError):
                selection_scope(self.upper, d, self.data, profile_sha256=profile)
        for version in ('chillout.catalogue-files.v1', 'chillout.catalogue-files.v2'):
            with self.assertRaises(ValueError):
                selection_scope(self.upper, d | {'version': version}, self.data, profile_sha256='a'*64)
        bad = copy.deepcopy(self.data)
        bad['locales']['nb']['products'][0]['identity']['local_slug'] = 'fixture-3'
        with self.assertRaisesRegex(ValueError, 'exact_scope_mismatch'):
            selection_scope(self.upper, d, bad, profile_sha256='a'*64)

    def test_separate_sets_preserve_rows_and_empty_offer_page_without_mutating_inputs(self):
        before = copy.deepcopy(self.upper)
        result = self.select()
        self.assertEqual(result, self.exact)
        self.assertEqual(self.upper, before)
        self.assertEqual(self.data['locales']['nb']['products'][0]['offers'], [])
        self.assertNotIn('synthetic-3', result['scope.json']['product_ids'])

    def test_payload_is_not_authorization_and_exact_scope_cannot_be_inferred(self):
        with self.assertRaisesRegex(ValueError, 'delivered_identity_mismatch'):
            self.select(delivered_scope=self.upper['scope.json'])
        for ids in ([], ['synthetic-0', 'synthetic-0'], ['synthetic-unapproved']):
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                self.select(delivered_scope=self.exact['scope.json'] | {'product_ids': ids})
        changed = copy.deepcopy(self.data)
        changed['locales']['nb']['products'][0]['identity']['local_slug'] = 'fixture-1'
        with self.assertRaisesRegex(ValueError, 'delivered_identity_mismatch'):
            self.select(payload=changed)
        with self.assertRaisesRegex(ValueError, 'scope_mismatch'):
            self.select(delivered_scope=self.exact['scope.json'] | {'environment': 'production'})

    def test_public_product_or_category_cannot_disappear(self):
        with self.assertRaisesRegex(ValueError, 'public_product_retention_required'):
            self.select(published_product_routes={'/p/fixture-3/'})
        with self.assertRaisesRegex(ValueError, 'public_category_retention_required'):
            self.select(published_category_routes={'/k/previous/'})

    def test_duplicate_pending_or_changed_identity_routes_are_rejected(self):
        for field, value in [('registered_url', None), ('registered_url', '/p/fixture-0/'),
                             ('local_slug', 'fixture-0')]:
            with self.subTest(field=field, value=value):
                doc = copy.deepcopy(self.upper)
                doc['products.json']['products'][-1][field] = value
                with self.assertRaises(ValueError):
                    self.select(authorized=doc)
        changed = copy.deepcopy(self.data)
        changed['locales']['nb']['products'][0]['identity']['local_slug'] = 'substitution'
        with self.assertRaisesRegex(ValueError, 'delivered_identity_mismatch'):
            self.select(payload=changed)

    def test_category_map_is_validated_not_invented(self):
        changed = copy.deepcopy(self.upper)
        changed['categories.json']['categories'][0]['path_ids'] = ['different']
        with self.assertRaisesRegex(ValueError, 'category_path_mismatch'):
            self.select(authorized=changed)
        changed['categories.json']['categories'] = []
        with self.assertRaisesRegex(ValueError, 'category_outside_map'):
            self.select(authorized=changed)

    def test_existing_exact_receiver_still_rejects_subset_without_explicit_projection(self):
        with tempfile.TemporaryDirectory() as tmp:
            maps = Path(tmp) / 'maps'; unpack(self.upper, maps)
            with patch.dict(os.environ, CATALOGUE_PRESENTATION_ROOT=str(maps)):
                with self.assertRaisesRegex(ValueError, 'registered_product_scope_changed'):
                    expected_product_routes(self.data)

    def test_existing_renderer_215_then_216_with_authorized_220_preserves_all_public_routes(self):
        repo = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); base = root / 'baseline'; base.mkdir()
            (base / '404.html').write_text('<html><head><meta name="robots" content="noindex"></head><body>Absent</body></html>')
            public = set()
            for count in (215, 216):
                exact = presentation(count); data = payload(exact)
                for detail in data['locales']['nb']['products']:
                    detail.pop('product_id', None)
                doc = select_presentation(presentation(220), exact['scope.json'], data,
                                          published_product_routes=public,
                                          published_category_routes=set() if not public else {'/k/fixture/'})
                self.assertEqual(doc['products.json']['products'][:215], presentation(215)['products.json']['products'])
                maps = root / f'maps-{count}'; unpack(doc, maps)
                source = root / f'input-{count}.json'; source.write_text(json.dumps(data))
                out = root / f'site-{count}'
                run = subprocess.run([sys.executable, str(repo / 'tools/render_daily_catalogue.py'),
                    '--catalogue', str(source), '--site', str(out), '--maps', str(maps), '--baseline', str(base)],
                    capture_output=True, text=True, timeout=60,
                    env=os.environ | {'CHILLOUT_ORIGIN': 'https://chillout.example.invalid'})
                self.assertEqual(run.returncode, 0, run.stderr)
                search = json.loads((out / 'search-index.json').read_bytes())
                routes = {r['url'] for r in search}
                self.assertEqual(len(routes), count); self.assertTrue(public <= routes)
                self.assertEqual((out / 'sitemap.xml').read_text().count('<loc>'), count + 1)
                held = (out / 'p/fixture-0/index.html').read_text()
                self.assertNotIn('/go/', held); self.assertNotIn('"offers":', held)
                base, public = out, routes
