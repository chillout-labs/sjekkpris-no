"""Synthetic transport churn, real tree comparisons, no network or credentials."""
import copy
import hashlib
import json
import shutil
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from test_delivery_candidate import fixture
from tools.catalogue_content import CONTENT_NAME, content_proof
from tools.daily_catalogue_job import inventory, publication_receipt, run_once, version_key


class ContentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / 'verified.json'
        self.payload = {'locales': {'nb': {'products': [
            {'identity': {'namespace': 'fixture', 'local_slug': slug},
             'offers': [{'price': 100, 'stock': 'in_stock', 'shipping': None,
                         'stale': False, 'ranking_eligible': True, 'last_confirmed_at': '2026-12-01'}]}
            for slug in ('old', 'new')]}}}
        self.path.write_text(json.dumps(self.payload))
        self.metadata = dict(export_id='exp_synthetic1', revision=3, delivery_revision=1,
                             payload_sha256=hashlib.sha256(self.path.read_bytes()).hexdigest(),
                             source_run='synthetic-source', evaluated_at='2026-12-01T04:00:00Z',
                             expires_at='2026-12-02T04:00:00Z', contract_version='synthetic.v1',
                             scope={'property_id': 'synthetic'}, product_count=2, payload_product_count=2)
        self.maps = self.root / 'maps'
        self.maps.mkdir()
        (self.maps / 'products.json').write_text('{"synthetic":true}')
        self.baseline = self.root / 'baseline'
        self.baseline.mkdir()
        fixture(self.baseline)
        self.receipt = None
        self.counter = 0
        self.renderer_sha = "a" * 64

    def run_job(self, **kwargs):
        self.counter += 1
        def render(path, out):
            out.mkdir()
            fixture(out)
        return run_once(root=self.root / f'job-{self.counter}', receiver=kwargs.pop('receiver', render),
                        receive_catalogue=kwargs.pop('receive', lambda: (self.path, self.metadata)),
                        published_receipt=kwargs.pop('published_receipt', lambda: self.receipt),
                        expected_product_routes=lambda p: {'/p/old/', '/p/new/'},
                        semantic_baseline=self.baseline, presentation_root=self.maps,
                        renderer_fingerprint=lambda: self.renderer_sha, **kwargs)

    def publish_fixture(self):
        result = self.run_job()
        self.assertEqual(result['status'], 'candidate_ready')
        shutil.rmtree(self.baseline)
        shutil.copytree(self.root / f'job-{self.counter}' / result['site'], self.baseline)
        self.receipt = publication_receipt(self.metadata)
        return result

    def test_new_export_evaluation_and_revision_noop_preserves_exact_publication(self):
        self.publish_fixture()
        before = inventory(self.baseline)
        old_receipt = (self.baseline / 'catalogue-version.json').read_bytes()
        self.metadata |= dict(export_id='exp_synthetic2', delivery_revision=2, revision=4,
                              evaluated_at='2026-12-01T05:00:00Z', manifest_sha256='b'*64)
        receive = Mock(side_effect=lambda: (self.path, self.metadata))
        result = self.run_job(receive=receive)
        self.assertEqual(result['status'], 'content_unchanged')
        self.assertEqual(receive.call_count, 2)
        self.assertFalse(result['published'])
        self.assertNotEqual(result['catalogue_version_sha256'], result['published_catalogue_version_sha256'])
        self.assertEqual(inventory(self.baseline), before)
        self.assertEqual((self.baseline / 'catalogue-version.json').read_bytes(), old_receipt)
        self.assertFalse((self.root / f'job-{self.counter}' / 'candidate.json').exists())
        self.assertFalse(list((self.root / f'job-{self.counter}').glob('.candidate-*')))

    def test_payload_changes_even_unrendered_facts_force_candidate(self):
        self.publish_fixture()
        for field, value in [('price', 101), ('stock', 'out_of_stock'), ('shipping', 0),
                             ('stale', True), ('ranking_eligible', False),
                             ('last_confirmed_at', '2026-12-02'), ('future_field', 'changed')]:
            with self.subTest(field=field):
                data = copy.deepcopy(self.payload)
                data['locales']['nb']['products'][0]['offers'][0][field] = value
                self.path.write_text(json.dumps(data))
                self.metadata['payload_sha256'] = hashlib.sha256(self.path.read_bytes()).hexdigest()
                self.assertEqual(self.run_job()['status'], 'candidate_ready')

    def test_expiry_source_and_map_changes_force_candidate(self):
        self.publish_fixture()
        old = copy.deepcopy(self.metadata)
        for update in ({'expires_at': '2026-12-03T04:00:00Z'}, {'source_run': 'synthetic-next'},
                       {'scope': {'property_id': 'synthetic', 'revision': 2}}):
            with self.subTest(update=update):
                self.metadata = old | update
                self.assertEqual(self.run_job()['status'], 'candidate_ready')
        self.metadata = old
        (self.maps / 'products.json').write_text('{"synthetic":"new approved name or route"}')
        self.assertEqual(self.run_job()['status'], 'candidate_ready')

    def test_same_exact_receipt_still_detects_template_change(self):
        self.publish_fixture()
        def render(path, out):
            out.mkdir(); fixture(out)
            (out / 'new-style.css').write_text('body {color: black}')
        self.renderer_sha = 'b' * 64
        self.assertEqual(self.run_job(receiver=render)['status'], 'candidate_ready')

    def test_missing_legacy_proof_requires_candidate_and_hash_only_proof(self):
        self.receipt = publication_receipt(self.metadata)
        (self.baseline / 'catalogue-version.json').write_text(json.dumps(self.receipt))
        result = self.run_job()
        self.assertEqual(result['status'], 'candidate_ready')
        proof = json.loads((self.root / f'job-{self.counter}' / result['site'] / CONTENT_NAME).read_bytes())
        self.assertEqual(set(proof), {'version', 'input_sha256', 'content_tree_sha256', 'publication_sha256'})
        self.assertNotIn('synthetic-source', json.dumps(proof))

    def test_corrupt_or_mismatched_baseline_proof_stops(self):
        self.publish_fixture()
        original = (self.baseline / CONTENT_NAME).read_bytes()
        for mutation in ({'input_sha256': 'not-a-hash'}, {'publication_sha256': '0'*64},
                         {'content_tree_sha256': '0'*64}, {'unexpected': 'field'}):
            with self.subTest(mutation=mutation):
                (self.baseline / CONTENT_NAME).write_text(json.dumps(json.loads(original) | mutation))
                with self.assertRaisesRegex(ValueError, 'content_proof_invalid'):
                    self.run_job()
        (self.baseline / CONTENT_NAME).write_bytes(original)
        (self.baseline / 'index.html').write_text('changed after baseline verification')
        with self.assertRaisesRegex(ValueError, 'content_proof_invalid'):
            self.run_job()

    def test_source_or_expiry_change_during_render_stops_even_same_version_key(self):
        self.publish_fixture()
        changed = self.metadata | {'expires_at': '2026-12-03T04:00:00Z'}
        self.assertEqual(version_key(changed), version_key(self.metadata))
        for after in (changed, self.metadata | {'source_run': 'synthetic-next'}):
            read = Mock(side_effect=[(self.path, self.metadata), (self.path, after)])
            with self.assertRaisesRegex(ValueError, 'source_changed_during_build'):
                self.run_job(receive=read)

    def test_noop_rechecks_served_receipt_and_stops_on_current_read_failure(self):
        self.publish_fixture()
        with self.assertRaisesRegex(ValueError, 'public_baseline_changed'):
            self.run_job(published_receipt=Mock(side_effect=[self.receipt, None]))
        with self.assertRaisesRegex(ValueError, 'synthetic currentness refusal'):
            self.run_job(receive=Mock(side_effect=[(self.path, self.metadata),
                                                  ValueError('synthetic currentness refusal')]))

    def test_modified_verified_payload_is_rejected(self):
        self.path.write_text('{}')
        with self.assertRaisesRegex(ValueError, 'content_input_changed'):
            content_proof(self.path, self.metadata, self.maps, self.baseline)

    def test_actual_renderer_and_compositor_preserve_content_proof_on_noop(self):
        from test_declared_catalogue_scope import presentation, payload, unpack
        from tools.daily_catalogue_receiver import render_catalogue, expected_product_routes
        doc = presentation(215)
        shutil.rmtree(self.maps); unpack(doc, self.maps)
        self.path.write_text(json.dumps(payload(doc)))
        self.metadata |= dict(payload_sha256=hashlib.sha256(self.path.read_bytes()).hexdigest(),
                              product_count=215, payload_product_count=215)
        shutil.rmtree(self.baseline); self.baseline.mkdir()
        (self.baseline / '404.html').write_text('<html><head><meta name="robots" content="noindex"></head><body>Absent</body></html>')
        with patch.dict(os.environ, {'CATALOGUE_PRESENTATION_ROOT': str(self.maps),
                                     'CATALOGUE_BASELINE_ROOT': str(self.baseline),
                                     'CHILLOUT_ORIGIN': 'https://chillout.example.invalid'}):
            renderer = Mock(wraps=render_catalogue)
            from tools.catalogue_content import renderer_inputs
            args = dict(receiver=renderer, receive_catalogue=lambda: (self.path, self.metadata),
                        published_receipt=lambda: self.receipt, expected_product_routes=expected_product_routes,
                        semantic_baseline=self.baseline, presentation_root=self.maps, renderer_fingerprint=renderer_inputs)
            first = run_once(root=self.root / 'real-1', **args)
            shutil.rmtree(self.baseline)
            shutil.copytree(self.root / 'real-1' / first['site'], self.baseline)
            self.receipt = publication_receipt(self.metadata)
            before = inventory(self.baseline)
            renderer.reset_mock()
            for index in range(2, 6):
                self.metadata |= dict(export_id=f'exp_synthetic{index}', delivery_revision=index,
                                      revision=index, manifest_sha256=str(index)*64,
                                      evaluated_at=f'2026-12-01T0{index+4}:00:00Z')
                second = run_once(root=self.root / f'real-{index}', **args)
                self.assertEqual(second['status'], 'content_unchanged')
                self.assertEqual(inventory(self.baseline), before)
            renderer.assert_not_called()

    def test_renderer_fingerprint_binds_code_assets_runtime_and_options(self):
        from tools.catalogue_content import renderer_inputs
        a = renderer_inputs()
        with patch.dict(os.environ, {'CATALOGUE_INDEXABLE': 'true',
                                     'CHILLOUT_ORIGIN': 'https://synthetic.invalid'}):
            self.assertNotEqual(a, renderer_inputs())
        with patch('platform.python_version', return_value='synthetic-runtime'):
            self.assertNotEqual(a, renderer_inputs())
        with patch('importlib.metadata.version', return_value='synthetic-pillow'):
            self.assertNotEqual(a, renderer_inputs())
        with patch.object(Path, 'read_bytes', return_value=b'synthetic changed source or asset'):
            self.assertNotEqual(a, renderer_inputs())

    def test_noop_checks_current_authority_before_skipping_renderer(self):
        self.publish_fixture()
        for failure in ('catalogue_file_expired_or_future', 'catalogue_read_revoked',
                        'catalogue_not_current'):
            renderer = Mock(side_effect=AssertionError('must not render'))
            read = Mock(side_effect=[(self.path, self.metadata), ValueError(failure)])
            with self.subTest(failure=failure), self.assertRaisesRegex(ValueError, failure):
                self.run_job(receive=read, receiver=renderer)
            renderer.assert_not_called()
        renderer = Mock(side_effect=AssertionError('must not render'))
        result = self.run_job(receiver=renderer)
        self.assertEqual(result['status'], 'content_unchanged')
        renderer.assert_not_called()

    def test_daily_noop_stages_exact_baseline_and_outputs_not_ready(self):
        from contextlib import redirect_stdout
        import io
        from tools import daily_pages
        root = self.root / 'sjekkpris-daily'; root.mkdir()
        shutil.copytree(self.baseline, root / 'baseline')
        # This test covers an ordinary manual run without a ready signal.
        # The scheduled outcome path has its own complete baseline fixture.
        event = self.root / 'event.json'
        event.write_text(json.dumps({'inputs': {'daily_catalogue': True}}), encoding='utf-8')
        env = dict(RUNNER_TEMP=str(self.root), GITHUB_REPOSITORY=daily_pages.REPO,
                   GITHUB_EVENT_NAME='workflow_dispatch', GITHUB_EVENT_PATH=str(event),
                   GITHUB_REF='refs/heads/main', GITHUB_RUN_ATTEMPT='1',
                   GITHUB_RUN_ID='20', CATALOGUE_DAILY_ENABLED='true',
                   GITHUB_OUTPUT=str(self.root / 'output'))
        cwd = Path.cwd()
        try:
            os.chdir(self.root)
            with (patch.dict(os.environ, env, clear=True), patch.object(sys, 'argv', ['daily_pages']),
                  patch.object(daily_pages, 'api', return_value={'workflow_runs': []}),
                  patch.object(daily_pages, 'received_catalogue', return_value=(self.path, self.metadata)),
                  patch.object(daily_pages, 'download_baseline', return_value={}),
                  patch.object(daily_pages, 'selected_documents', return_value=None),
                  patch.object(daily_pages, 'channel_receiver'),
                  patch.object(daily_pages, 'run_once', return_value={'status': 'content_unchanged', 'seconds': 1}) as run,
                  redirect_stdout(io.StringIO())):
                daily_pages.main()
            self.assertEqual(run.call_args.kwargs['semantic_baseline'], root / 'baseline')
            self.assertEqual(inventory(self.root / '_site'), inventory(root / 'baseline'))
            self.assertEqual((self.root / 'output').read_text(), 'ready=false\n')
            self.assertFalse((root / 'release.json').exists())
            self.assertFalse((self.root / 'catalogue-outcome.json').exists())
        finally:
            os.chdir(cwd)
