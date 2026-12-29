"""Offline stop-boundary regression; no private payload or live HTTP/Actions."""
from contextlib import redirect_stdout
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import tarfile
import tempfile
import types
import unittest
from unittest.mock import patch
import zipfile

from test_declared_catalogue_scope import presentation, payload
from test_catalogue_selection_boundary import Scope
from tools import daily_pages
from tools.daily_catalogue_receiver import select_presentation


class BaselineStopTests(unittest.TestCase):
    def archive(self, receipt):
        tar_bytes = io.BytesIO()
        with tarfile.open(fileobj=tar_bytes, mode='w') as tar:
            for name, data in {'index.html': b'<html>Fixture</html>',
                               'catalogue-version.json': json.dumps(receipt).encode()}.items():
                info = tarfile.TarInfo(name); info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
        zip_bytes = io.BytesIO()
        with zipfile.ZipFile(zip_bytes, 'w') as archive:
            archive.writestr('artifact.tar', tar_bytes.getvalue())
        return zip_bytes.getvalue()

    def test_receipt_identity_and_inventory_are_distinct_stop_boundaries(self):
        receipt = {'fixture': 'receipt'}
        raw = self.archive(receipt)
        for failure in ('receipt', 'identity', 'none'):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                def download(*args, **kwargs):
                    kwargs['stdout'].write(raw)
                    return types.SimpleNamespace(returncode=0)
                output = io.StringIO()
                with (patch.object(daily_pages, 'deployment_binding', return_value=(2, 3, 'a'*40)),
                      patch.object(daily_pages, 'api', side_effect=[
                          dict(status='completed', conclusion='success', head_sha='a'*40, head_branch='main'),
                          {'artifacts': [dict(id=4, name='github-pages', expired=False,
                                             size_in_bytes=len(raw), digest='sha256:'+hashlib.sha256(raw).hexdigest())]}]),
                      patch.object(daily_pages.subprocess, 'run', side_effect=download),
                      patch.object(daily_pages, 'read_served_receipt',
                                   return_value={} if failure == 'receipt' else receipt),
                      patch.object(daily_pages, 'baseline',
                                   side_effect=ValueError('public_baseline_changed') if failure == 'identity' else None) as baseline,
                      patch.object(daily_pages, 'inventory', return_value='fixture-tree') as inventory,
                      redirect_stdout(output)):
                    if failure == 'none':
                        result = daily_pages.download_baseline(root)
                        self.assertEqual(result['served_receipt'], receipt)
                        self.assertEqual(result['tree'], 'fixture-tree')
                    else:
                        reason = 'baseline_served_receipt_mismatch' if failure == 'receipt' else 'public_baseline_changed'
                        with self.assertRaisesRegex(ValueError, '^'+reason+'$'):
                            daily_pages.download_baseline(root)
                expected = ['daily_pages_phase=baseline_receipt']
                if failure != 'receipt':
                    expected.append('daily_pages_phase=baseline_identity')
                    baseline.assert_called_once_with(daily_pages.REPO, 2)
                else:
                    baseline.assert_not_called()
                if failure == 'none':
                    expected.append('daily_pages_phase=baseline_inventory')
                    inventory.assert_called_once_with(root/'baseline')
                else:
                    inventory.assert_not_called()
                self.assertEqual(output.getvalue().splitlines(), expected)

    def test_cli_reveals_only_exact_allowlisted_site_codes(self):
        class Subclass(ValueError):
            pass
        cases = [(ValueError(code), code) for code in daily_pages.PUBLIC_STOP_REASONS]
        cases += [(error, 'unclassified') for error in (
            ValueError('private synthetic token /path?secret=fixture'),
            ValueError('public_baseline_changed\nprivate data'),
            ValueError('public_baseline_changed', 'private data'),
            ValueError({'private': 'data'}),
            RuntimeError('public_baseline_changed'),
            Subclass('public_baseline_changed'),
        )]
        for error, reason in cases:
            with self.subTest(reason=reason, kind=type(error).__name__):
                output = io.StringIO()
                with patch.object(daily_pages, 'main', side_effect=error), redirect_stdout(output):
                    with self.assertRaises(SystemExit) as stopped:
                        daily_pages.cli()
                self.assertEqual(output.getvalue(), 'daily_pages_stop_reason='+reason+'\n')
                self.assertEqual(stopped.exception.code,
                                 'daily_pages_stopped; reconcile publication outcome before retry')

    def test_215_public_pages_214_delivery_stops_before_render_without_writes(self):
        upper = presentation(215)
        exact = presentation(214)
        data = payload(exact)
        for detail in data['locales']['nb']['products']:
            detail.pop('product_id')
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)/'sjekkpris-daily'; root.mkdir()
            maps = root/'presentation'; maps.mkdir()
            for name, value in upper.items():
                (maps/name).write_text(json.dumps(value))
            source = root/'verified.json'; source.write_text(json.dumps(data))
            baseline = root/'baseline'; baseline.mkdir()
            (baseline/'catalogue-version.json').write_text('{"fixture":"previous-receipt"}')
            current = root/'catalogues/current.json'; current.parent.mkdir()
            current.write_text('{"fixture":"verified-current"}')
            before = {p.relative_to(root): p.read_bytes() for p in root.rglob('*') if p.is_file()}
            modules = {'chillout': types.ModuleType('chillout'),
                       'chillout.catalogue_files': types.SimpleNamespace(Scope=Scope)}
            env = dict(RUNNER_TEMP=directory, GITHUB_REPOSITORY=daily_pages.REPO,
                       GITHUB_REF='refs/heads/main', GITHUB_RUN_ATTEMPT='1',
                       GITHUB_RUN_ID='30', CATALOGUE_DAILY_ENABLED='true')
            output = io.StringIO()
            # Scope here represents the preceding successful descriptor verifier;
            # the actual site projection and retention guard execute unmodified.
            with (patch.dict('sys.modules', modules), patch.dict(os.environ, env),
                  patch('sys.argv', ['daily_pages']),
                  patch.object(daily_pages, 'api', return_value={'workflow_runs': []}),
                  patch.object(daily_pages, 'received_catalogue', return_value=(source, {})),
                  patch.object(daily_pages, 'download_baseline', return_value={}),
                  patch.object(daily_pages, 'receiver_scope', return_value=(Scope(**exact['scope.json']), 1024*1024, {'profile_sha256': 'a'*64})),
                  patch('tools.delivery_candidate.inspect', return_value=({},
                        {r['registered_url'] for r in upper['products.json']['products']}, {'/k/fixture/'})),
                  patch.object(daily_pages, 'run_once') as render_or_noop,
                  patch.object(daily_pages, 'channel_receiver') as http,
                  redirect_stdout(output)):
                with self.assertRaises(SystemExit):
                    daily_pages.cli()
            self.assertEqual(output.getvalue().splitlines(), [
                'daily_pages_phase=reconcile', 'daily_pages_phase=baseline',
                'daily_pages_phase=selection',
                'daily_pages_stop_reason=selection_public_product_retention_required'])
            render_or_noop.assert_not_called(); http.assert_not_called()
            self.assertEqual(before, {p.relative_to(root): p.read_bytes() for p in root.rglob('*') if p.is_file()})
            self.assertFalse((root/'release.json').exists())
            self.assertFalse((root/'selected-presentation').exists())

    def test_215_delivered_with_qualified_no_offer_member_preserves_all_rows(self):
        upper = presentation(215)
        upper['categories.json']['categories'] = [dict(category_id=f'fixture-cat-{i}',
            registered_url=f'/k/fixture-{i}/', approved_display_name=f'Fixture {i}',
            parent_id=None, path_ids=[f'fixture-cat-{i}']) for i in range(65)]
        before = copy.deepcopy(upper)
        data = payload(upper)  # Synthetic first member deliberately has no offers.
        for i, card in enumerate(data['locales']['nb']['catalogue']['products']):
            node = dict(id=f'fixture-cat-{i % 65}', display_name=f'Fixture {i % 65}')
            card['categories']['primary'] = node | {'path': [node]}
        for detail in data['locales']['nb']['products']:
            detail.pop('product_id')
        result = select_presentation(upper, upper['scope.json'], data,
            published_product_routes={r['registered_url'] for r in upper['products.json']['products']},
            published_category_routes={r['registered_url'] for r in upper['categories.json']['categories']})
        self.assertEqual(result, before)
        self.assertEqual(upper, before)
        self.assertEqual(data['locales']['nb']['products'][0]['offers'], [])


if __name__ == '__main__':
    unittest.main()
