"""Explicit offline pair test against the separately checked-out pinned Core.

Run with PYTHONPATH=.:tests:<private-core>/src python -m unittest discover
-s tests/integration -v. No private code, credentials or real product data here.
The HTTP transport alone is replaced; producer verifier/checkpoint are real.
"""
import base64
import copy
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import Mock, patch

import httpx
from chillout import catalogue_files as core
from chillout.http_catalogue import HttpCatalogue
from chillout.taxonomy.model import Refused
from tools import daily_pages
from tools.catalogue_content import renderer_inputs
from tools.daily_catalogue_job import run_once, publication_receipt, inventory
from tools.daily_catalogue_receiver import render_catalogue, expected_product_routes
from test_declared_catalogue_scope import presentation, payload, unpack

FIXTURE = Path(__file__).resolve().parents[1] / 'fixtures/catalogue-selection-v3.json'


class ProducerPairTests(unittest.TestCase):
    def setUp(self):
        self.fixture = json.loads(FIXTURE.read_bytes())
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.now = datetime.fromisoformat(self.fixture['now'])
        now = self.now
        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return now
        self.clock = patch.object(core, 'datetime', Clock)
        self.clock.start(); self.addCleanup(self.clock.stop)
        self.descriptor = copy.deepcopy(self.fixture['descriptor'])
        self.raw = self.fixture['payload_utf8'].encode()
        self.requests = []
        self.status = 200

    def install_maps(self, documents):
        maps = self.root / 'presentation'
        maps.mkdir(mode=0o700)
        for name, value in documents.items():
            core.checkpoint(maps/name, value)
        config = json.loads((maps/'scope.json').read_text())
        config['max_payload_bytes'] = 10*1024*1024
        config['selection'] = {'version': core.SELECTION_VERSION,
                               'profile_sha256': self.fixture['profile_sha256']}
        (maps/'scope.json').write_text(json.dumps(config))
        return maps

    def wire_maps(self):
        scope = self.fixture['authorized_scope']
        context = {k:scope[k] for k in ('property_id','environment','locale')}
        rows = [r | {'registered_url': '/p/'+r['local_slug']+'/',
                      'approved_display_name': r['local_slug']}
                for r in self.fixture['product_aliases']]
        return self.install_maps({'scope.json':scope,
            'products.json':context | {'products':rows},
            'categories.json':context | {'categories':[]}})

    def read(self, maps):
        def respond(request):
            self.requests.append(request)
            if self.status != 200:
                return httpx.Response(self.status, json={'code':'catalogue_not_current'})
            return httpx.Response(200, headers={'X-Catalogue-Descriptor':
                base64.b64encode(core.encoded(self.descriptor)).decode()}, content=self.raw)
        def channel(*args, **kwargs):
            return HttpCatalogue(*args, **kwargs, transport=httpx.MockTransport(respond))
        with patch('chillout.http_catalogue.HttpCatalogue', side_effect=channel), patch.dict(os.environ, {
            'CATALOGUE_HTTP_URL':'https://synthetic.invalid/api/daily-catalogue',
            'CHILLOUT_READ_KEY':'apk_SYNTHETIC_NOT_A_KEY'}):
            return daily_pages.channel_receiver(maps/'scope.json', self.root)()

    def test_exact_producer_fixture_http_alias_mapping_and_atomic_checkpoint(self):
        maps = self.wire_maps()
        self.assertEqual(len(self.raw), self.descriptor['payload_bytes'])
        self.assertEqual(hashlib.sha256(self.raw).hexdigest(), self.descriptor['payload_sha256'])
        path, metadata = self.read(maps)
        self.assertEqual(path.read_bytes(), self.raw)
        self.assertEqual(metadata, self.fixture['descriptor'])
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(daily_pages.received_catalogue(self.root), (path, metadata))
        exact, _, options = daily_pages.receiver_scope(maps/'scope.json', metadata, json.loads(self.raw))
        self.assertEqual(exact.product_ids, tuple(self.fixture['delivered_product_ids']))
        self.assertEqual(options['authorized_scope'].product_ids,
                         tuple(self.fixture['authorized_scope']['product_ids']))
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        for p in json.loads(self.raw)['locales']['nb']['products']:
            self.assertNotIn('product_id', p)

    def test_bad_checksum_expiry_and_http_refusal_preserve_checkpoint_without_retry(self):
        maps = self.wire_maps(); self.read(maps)
        pointer = self.root/'catalogues/current.json'; before = pointer.read_bytes()
        raw, descriptor = self.raw, copy.deepcopy(self.descriptor)
        for failure in ('checksum', 'expiry', 'revoked'):
            self.raw, self.descriptor, self.status = raw, copy.deepcopy(descriptor), 200
            if failure == 'checksum': self.raw += b' '
            elif failure == 'expiry': self.descriptor['expires_at'] = self.fixture['now']
            else: self.status = 403
            count = len(self.requests)
            with self.subTest(failure=failure), self.assertRaises(Refused): self.read(maps)
            self.assertEqual(len(self.requests), count+1)
            self.assertEqual(pointer.read_bytes(), before)

    def test_wrong_profile_or_exact_membership_stops_before_checkpoint(self):
        maps = self.wire_maps()
        config = json.loads((maps/'scope.json').read_text())
        config['selection']['profile_sha256'] = 'b'*64
        (maps/'scope.json').write_text(json.dumps(config))
        with self.assertRaisesRegex(ValueError, 'selection_binding_mismatch'): self.read(maps)
        self.assertFalse((self.root/'catalogues/current.json').exists())

    def test_real_legacy_v1_v2_keep_exact_scope_without_selection_arguments(self):
        maps = self.wire_maps()
        config = json.loads((maps/'scope.json').read_text())
        config.pop('selection'); config['product_ids'] = self.fixture['delivered_product_ids']
        (maps/'scope.json').write_text(json.dumps(config))
        self.descriptor.pop('selection'); self.descriptor.pop('selection_sha256')
        for version in (core.VERSION, core.MULTI_VERSION):
            self.descriptor['version'] = version
            if version == core.VERSION:
                self.descriptor['source_run'] = self.descriptor.pop('source_runs')['synthetic-feed']
            else:
                self.descriptor['source_runs'] = {'synthetic-feed':self.descriptor.pop('source_run')}
                self.descriptor.update(export_id='exp_'+'2'*32, delivery_revision=2)
            path, metadata = self.read(maps)
            self.assertEqual(path.read_bytes(), self.raw)
            self.assertEqual(metadata['version'], version)
            self.assertEqual(daily_pages.receiver_scope(maps/'scope.json')[2], {})

    def test_real_receiver_215_renderer_four_transport_changes_no_render_and_retention(self):
        upper = presentation(216); exact = presentation(215)
        maps = self.install_maps(upper)
        data = payload(exact)
        for detail in data['locales']['nb']['products']: detail.pop('product_id')
        self.raw = core.encoded(data)
        delivered = core.Scope(**(exact['scope.json'] | {'product_ids':tuple(exact['scope.json']['product_ids'])}))
        authorized = core.Scope(**(upper['scope.json'] | {'product_ids':tuple(upper['scope.json']['product_ids'])}))
        self.descriptor.update(scope=delivered.document(), product_count=215, payload_product_count=215,
            payload_bytes=len(self.raw), payload_sha256=core.sha(self.raw))
        def rebind():
            self.descriptor.update(core.selection_fields(delivered, authorized, self.fixture['profile_sha256'],
                payload_sha256=self.descriptor['payload_sha256'], manifest_sha256=self.descriptor['manifest_sha256']))
        rebind()
        path, metadata = self.read(maps)
        baseline = self.root/'baseline'; baseline.mkdir()
        (baseline/'404.html').write_text('<html><head><meta name="robots" content="noindex"></head><body>Absent</body></html>')
        # Synthetic bootstrap has no prior product tree. Retention is checked
        # below against the actual first generated 215-page baseline.
        selected = daily_pages.selected_documents(maps/'scope.json', metadata, data)
        selected_root = self.root/'selected'; unpack(selected, selected_root)
        receipt = None
        with patch.dict(os.environ, {'CATALOGUE_PRESENTATION_ROOT':str(selected_root),
            'CATALOGUE_AUTHORIZED_PRESENTATION_ROOT':str(maps), 'CATALOGUE_BASELINE_ROOT':str(baseline),
            'CHILLOUT_ORIGIN':'https://chillout.example.invalid'}):
            renderer = Mock(wraps=render_catalogue)
            args = dict(receiver=renderer, receive_catalogue=lambda:self.read(maps),
                published_receipt=lambda:receipt, expected_product_routes=expected_product_routes,
                semantic_baseline=baseline, presentation_root=selected_root, renderer_fingerprint=renderer_inputs)
            first = run_once(root=self.root/'job-1', **args)
            shutil.rmtree(baseline); shutil.copytree(self.root/'job-1'/first['site'], baseline)
            receipt = publication_receipt(self.descriptor); before = inventory(baseline)
            renderer.assert_called_once(); renderer.reset_mock()
            for index in range(2,6):
                self.descriptor.update(export_id='exp_'+str(index)*32, delivery_revision=index,
                    manifest_sha256=str(index)*64, revision=index)
                rebind()
                result = run_once(root=self.root/f'job-{index}', **args)
                self.assertEqual(result['status'], 'content_unchanged')
                self.assertFalse(result['published']); self.assertEqual(inventory(baseline), before)
            renderer.assert_not_called()
            self.status = 403
            with self.assertRaises(Refused): run_once(root=self.root/'revoked', **args)
            self.status = 200
            expiry = self.descriptor['expires_at']
            self.descriptor['expires_at'] = self.fixture['now']
            with self.assertRaises(Refused): run_once(root=self.root/'expired', **args)
            self.descriptor['expires_at'] = expiry
            renderer.assert_not_called(); self.assertEqual(inventory(baseline), before)
            held = (baseline/'p/fixture-0/index.html').read_text()
            self.assertNotIn('/go/', held); self.assertNotIn('"offers":', held)
            # A separately valid subset still cannot delete an existing public page.
            reduced = presentation(214); smaller = payload(reduced)
            delivered = core.Scope(**(reduced['scope.json'] | {'product_ids':tuple(reduced['scope.json']['product_ids'])}))
            self.raw = core.encoded(smaller)
            self.descriptor.update(scope=delivered.document(), product_count=214, payload_product_count=214,
                payload_bytes=len(self.raw), payload_sha256=core.sha(self.raw), export_id='exp_'+'6'*32,
                delivery_revision=6)
            rebind(); _, metadata = self.read(maps)
            with self.assertRaisesRegex(ValueError, 'public_product_retention_required'):
                daily_pages.selected_documents(maps/'scope.json', metadata, smaller, baseline_path=baseline)
