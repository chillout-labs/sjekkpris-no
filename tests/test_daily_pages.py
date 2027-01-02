import base64
from contextlib import redirect_stdout
import hashlib
import io
import json
import tarfile
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

from tools.daily_pages import unpack_presentation, reconcile_runs, extract_site, deployment_history


class DailyPagesTests(unittest.TestCase):
    def test_private_presentation_bound_to_exact_product_scope(self):
        scope = dict(property_id='sjekkpris-no', environment='test', locale='nb')
        ids = ['synthetic-'+str(i) for i in range(157)]
        doc = {'products.json':scope|{'products':[{'product_id':i} for i in ids]},
               'categories.json':scope, 'scope.json':scope|{'product_ids':ids}}
        data = zlib.compress(json.dumps(doc).encode())
        with tempfile.TemporaryDirectory() as t:
            dest=Path(t)/'maps'
            with self.assertRaisesRegex(ValueError,'presentation_hash'):
                unpack_presentation(base64.b64encode(data), '0'*64,dest)
            self.assertFalse(dest.exists())
            unpack_presentation(base64.b64encode(data),hashlib.sha256(data).hexdigest(),dest)
            self.assertEqual(set(p.name for p in dest.iterdir()),set(doc))
            self.assertEqual((dest/'scope.json').stat().st_mode&0o777,0o600)

    def test_failed_or_unknown_previous_run_cannot_blindly_retry(self):
        r=dict(id=10,event='schedule',head_branch='main',status='completed',conclusion='failure')
        with self.assertRaisesRegex(ValueError,'needs_reconciliation'):
            reconcile_runs([r],11)
        reconcile_runs([r],11,'10')
        with self.assertRaisesRegex(ValueError,'active_or_unknown'):
            reconcile_runs([r|{'status':'in_progress'}],11,'10')
        reconcile_runs([r|{'conclusion':'success'}],11)

    def test_pages_tar_accepts_directories_but_never_links_or_traversal(self):
        def archive(name,kind=tarfile.REGTYPE):
            out=io.BytesIO()
            with tarfile.open(fileobj=out,mode='w') as tar:
                directory=tarfile.TarInfo('./');directory.type=tarfile.DIRTYPE;tar.addfile(directory)
                entry=tarfile.TarInfo(name);entry.type=kind;entry.size=2 if kind==tarfile.REGTYPE else 0
                tar.addfile(entry,io.BytesIO(b'OK') if entry.size else None)
            return out.getvalue()
        with tempfile.TemporaryDirectory() as t:
            for i,(name,kind) in enumerate([('../escape',tarfile.REGTYPE),('index.html',tarfile.SYMTYPE)]):
                with self.assertRaisesRegex(ValueError,'archive_member'):
                    extract_site(archive(name,kind),Path(t)/str(i))
            extract_site(archive('./index.html'),Path(t)/'good')
            self.assertEqual((Path(t)/'good/index.html').read_text(),'OK')

    def test_deployment_baseline_skips_only_this_runs_pending_environment(self):
        rows=[{'id':2,'sha':'b'},{'id':1,'sha':'a','environment':'github-pages-routine'}]
        def api(path):
            if '/statuses' not in path:return rows if 'routine' in path else []
            if '/2/' in path:return [{'state':'in_progress','log_url':'https://github.com/chillout-labs/sjekkpris-no/actions/runs/20/job/1'}]
            return [{'state':'success','log_url':'https://github.com/chillout-labs/sjekkpris-no/actions/runs/10/job/1'}]
        with patch('tools.daily_pages.api',side_effect=api),patch.dict('os.environ',{'GITHUB_RUN_ID':'20'}):
            self.assertEqual(next(deployment_history()),(1,10,'a','github-pages-routine',1))
        with patch('tools.daily_pages.api',side_effect=api),patch.dict('os.environ',{'GITHUB_RUN_ID':'21'}):
            with self.assertRaisesRegex(ValueError,'deployment_active'):next(deployment_history())

    def test_manual_review_does_not_hide_failed_daily_run(self):
        failed = dict(id=10, event='schedule', head_branch='main',
                      status='completed', conclusion='failure')
        review = dict(id=20, event='workflow_dispatch', head_branch='main',
                      status='completed', conclusion='success')
        jobs = dict(total_count=2, jobs=[
            dict(name=name, status='completed', conclusion='skipped')
            for name in ('daily-catalogue', 'publish-approved')])
        with patch('tools.daily_pages.api', return_value=jobs) as read:
            with self.assertRaisesRegex(ValueError, 'needs_reconciliation'):
                reconcile_runs([failed, review], 30)
            read.assert_called_once_with(
                'repos/chillout-labs/sjekkpris-no/actions/runs/20/jobs?filter=latest&per_page=100')
            reconcile_runs([failed, review], 30, '10')
            with self.assertRaisesRegex(ValueError, 'needs_reconciliation'):
                reconcile_runs([failed, review], 30, '20')
        with patch('tools.daily_pages.api', return_value=dict(total_count=0, jobs=[])):
            with self.assertRaisesRegex(ValueError, 'active_or_unknown'):
                reconcile_runs([failed, review], 30)

    def test_baseline_failure_logs_fixed_phase_and_never_starts_catalogue(self):
        from tools.daily_pages import main

        with tempfile.TemporaryDirectory() as directory:
            env = dict(RUNNER_TEMP=directory,
                       GITHUB_REPOSITORY='chillout-labs/sjekkpris-no',
                       GITHUB_REF='refs/heads/main', GITHUB_RUN_ATTEMPT='1',
                       GITHUB_RUN_ID='30', CATALOGUE_DAILY_ENABLED='true',
                       CATALOGUE_PRESENTATION_B64='private-fixture',
                       CATALOGUE_PRESENTATION_SHA256='private-hash')
            output = io.StringIO()
            with (patch.dict('os.environ', env),
                  patch('sys.argv', ['daily_pages']),
                  patch('tools.daily_pages.api', return_value={'workflow_runs': []}),
                  patch('tools.daily_pages.unpack_presentation'),
                  patch('tools.daily_pages.download_baseline',
                        side_effect=ValueError('private-fixture-error')),
                  patch('tools.daily_pages.channel_receiver') as receiver,
                  patch('tools.daily_pages.received_catalogue', return_value=(Path(directory)/'catalogue.json', {})),
                  patch('tools.daily_pages.run_once') as render,
                  redirect_stdout(output)):
                with self.assertRaises(ValueError):
                    main()
            receiver.assert_not_called()
            render.assert_not_called()
            self.assertEqual(output.getvalue().splitlines(), [
                'daily_pages_phase=reconcile',
                'daily_pages_phase=baseline'])
            self.assertNotIn('private', output.getvalue())
            self.assertFalse((Path(directory)/'sjekkpris-daily/release.json').exists())

