import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tools import daily_pages as job


class ReceiveBoundaryTests(unittest.TestCase):
    def test_reuses_verified_first_read_but_preserves_post_build_remote_recheck(self):
        from unittest.mock import Mock
        remote = Mock(return_value=('new-path', {'revision': 2}))
        read = job.reuse_received_once(('old-path', {'revision': 1}), remote)
        self.assertEqual(read()[1]['revision'], 1)
        remote.assert_not_called()
        self.assertEqual(read()[1]['revision'], 2)
        remote.assert_called_once_with()

    def run_row(self, identity=10, **updates):
        return dict(id=identity, event='schedule', head_branch='main',
                    status='completed', conclusion='failure', run_attempt=1) | updates

    def jobs(self, conclusion='skipped'):
        return dict(total_count=2, jobs=[
            dict(name='daily-catalogue', status='completed', conclusion='failure', steps=[
                dict(name='Publish fixed-scope catalogue through ordinary Pages',
                     status='completed', conclusion=conclusion)]),
            dict(name='publish-approved', status='completed', conclusion='skipped')])

    def test_known_prepublication_failure_is_automatically_reconciled(self):
        with patch.object(job, 'api', return_value=self.jobs()):
            job.reconcile_runs([self.run_row()], 20)

    def test_partial_unknown_active_and_rerun_remain_blocked(self):
        for conclusion in ('success', 'failure', 'cancelled', None):
            with self.subTest(conclusion=conclusion), patch.object(job, 'api', return_value=self.jobs(conclusion)):
                with self.assertRaises(ValueError):
                    job.reconcile_runs([self.run_row()], 20)
        for row in (self.run_row(status='in_progress'), self.run_row(run_attempt=2)):
            with patch.object(job, 'api', return_value=self.jobs()):
                with self.assertRaises(ValueError):
                    job.reconcile_runs([row], 20)
        for result in ({'jobs': [], 'total_count': 0}, self.jobs() | {'total_count': 101}):
            with patch.object(job, 'api', return_value=result):
                with self.assertRaises(ValueError):
                    job.reconcile_runs([self.run_row()], 20)

    def test_safe_new_failure_does_not_hide_older_unknown_publication(self):
        with patch.object(job, 'api', side_effect=[self.jobs(), self.jobs('failure')]):
            with self.assertRaisesRegex(ValueError, 'needs_reconciliation'):
                job.reconcile_runs([self.run_row(10), self.run_row(11)], 20)

    def test_full_history_page_without_anchor_stops(self):
        with patch.object(job, 'api', return_value=self.jobs()):
            with self.assertRaisesRegex(ValueError, 'history_incomplete'):
                job.reconcile_runs([self.run_row(i) for i in range(100)], 200)

    def test_receive_step_has_no_publication_dependency_or_raw_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)/'sjekkpris-daily'
            catalogue = Path(directory)/'private.json'
            catalogue.write_text(json.dumps({'locales': {'nb': {'products': [
                {'offers': [{'item_price': {'minor': 12345, 'currency': 'NOK'},
                             'availability': {'status': 'unknown'},
                             'last_confirmed_at': '2026-12-26T04:00:00Z', 'stale': False}]}]}}}))
            metadata = dict(source_run='synthetic-source', payload_sha256='a'*64,
                            export_id='synthetic-export', evaluated_at='2026-12-26T04:00:00Z',
                            delivery_revision=7, revision=3, expires_at='2026-12-27T04:00:00Z')
            output = io.StringIO()
            with (patch.dict(os.environ, dict(RUNNER_TEMP=directory, GITHUB_REPOSITORY=job.REPO,
                    GITHUB_REF='refs/heads/main', GITHUB_RUN_ATTEMPT='1', CATALOGUE_DAILY_ENABLED='true',
                    CATALOGUE_PRESENTATION_B64='synthetic', CATALOGUE_PRESENTATION_SHA256='synthetic')),
                  patch('sys.argv', ['daily_pages', 'receive']),
                  patch.object(job, 'unpack_presentation'),
                  patch.object(job, 'channel_receiver') as channel,
                  patch.object(job, 'received_catalogue', return_value=(catalogue, metadata)),
                  patch.object(job, 'api', side_effect=AssertionError('No GitHub dependency')),
                  patch.object(job, 'download_baseline', side_effect=AssertionError('No baseline dependency')),
                  patch.object(job, 'run_once', side_effect=AssertionError('No renderer')),
                  redirect_stdout(output)):
                job.main()
                channel.return_value.assert_called_once_with()
            receipt = json.loads((root/'receipt.json').read_text())
            self.assertEqual(receipt['products'], 1)
            self.assertEqual(receipt['priced_offers'], 1)
            self.assertEqual(receipt['delivery_revision'], 7)
            self.assertFalse(receipt['published'])
            self.assertNotIn('12345', output.getvalue())
            self.assertNotIn('synthetic-source', output.getvalue())

    def test_workflow_receive_precedes_reconcile_and_cleanup_is_unconditional(self):
        text = Path('.github/workflows/pages.yml').read_text().split('  daily-catalogue:')[1].split('  source-feed-probe:')[0]
        self.assertLess(text.index('python -m tools.daily_pages receive'), text.index('run: python -m tools.daily_pages\n'))
        self.assertIn('if: always()', text)
        # Only the verified, signal-bound outcome may leave the runner as a
        # separate artifact. No private receipt, descriptor or directory upload.
        self.assertEqual(text.count('upload-artifact@'), 1)
        verify = text.split('      - name: Verify served catalogue version\n', 1)[1]
        verify, upload = verify.split('      - name: Retain verified catalogue outcome\n', 1)
        self.assertIn('PAGES_EXPECTED_ARTIFACT_ID: ${{ steps.pages_artifact.outputs.artifact_id }}', verify)
        self.assertIn('run: python -m tools.daily_pages verify', verify)
        upload, cleanup = upload.split('      - name: Remove private per-run catalogue inputs\n', 1)
        self.assertEqual(upload, '''        if: >-
          success() && github.run_attempt == 1 &&
          (github.event_name == 'schedule' ||
          (github.event_name == 'workflow_dispatch' && inputs.catalogue_signal_id != '')) &&
          (steps.catalogue.outputs.ready == 'false' ||
          (steps.catalogue.outputs.ready == 'true' && steps.verify_catalogue.outcome == 'success'))
        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02
        with:
          name: catalogue-outcome-${{ steps.verify_catalogue.outputs.outcome_signal_id || steps.catalogue.outputs.outcome_signal_id }}-${{ github.run_attempt }}
          path: ${{ runner.temp }}/catalogue-outcome.json
          if-no-files-found: error
          retention-days: 30
''')
        self.assertIn('if: always()', cleanup)
        self.assertIn('rm -f -- "$RUNNER_TEMP/catalogue-outcome.json"', cleanup)
        self.assertIn('rm -rf -- "$RUNNER_TEMP/sjekkpris-daily"', cleanup)
