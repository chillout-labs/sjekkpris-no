"""Synthetic workflow guards: no network, receiver, renderer or site build."""
import itertools
import re
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

WORKFLOW = (Path(__file__).resolve().parents[1] / '.github/workflows/pages.yml').read_text()
JOBS = dict(re.findall(r'^  ([\w-]+):\n(.*?)(?=^  [\w-]+:\n|\Z)', WORKFLOW.split('jobs:\n', 1)[1], re.M | re.S))

def enabled(name, *, receive=False, daily=False, source=False, owner='', delivery='', event='workflow_dispatch', ref='refs/heads/main', attempt=1, active='true'):
    condition = re.search(r'^    if: (.+)$', JOBS[name], re.M).group(1)
    condition = condition.removeprefix('${{ ').removesuffix(' }}')
    condition = condition.replace('&&', ' and ').replace('||', ' or ')
    condition = re.sub(r'!(?!=)', 'not ', condition)
    return eval(condition, {'__builtins__': {}}, {
        'github': NS(event_name=event, ref=ref, run_attempt=attempt),
        'vars': NS(CATALOGUE_DAILY_ENABLED=active, SOURCE_FEED_PROBE_ENABLED='true'),
        'inputs': NS(catalogue_receive_only=receive, daily_catalogue=daily, source_feed_probe=source, owner_release_plan=owner, delivery_run_id=delivery),
    })

class ReceiveOnlyBoundary(unittest.TestCase):
    def test_explicit_mode_cannot_select_any_other_job_even_with_conflicting_inputs(self):
        for daily, source, owner, delivery in itertools.product((False, True), (False, True), ('', 'synthetic'), ('', '123')):
            args=dict(receive=True, daily=daily, source=source, owner=owner, delivery=delivery)
            for name in JOBS:
                self.assertEqual(bool(enabled(name, **args)), name == 'catalogue-receive-only' and not any((daily, source, owner, delivery)), (name,args))

    def test_main_attempt_activation_and_event_gates(self):
        self.assertTrue(enabled('catalogue-receive-only', receive=True))
        for overrides in ({'receive':False},{'event':'schedule'},{'event':'push'},{'ref':'refs/heads/example'},{'attempt':2},{'active':'false'}):
            self.assertFalse(enabled('catalogue-receive-only', **({'receive':True}|overrides)))

    def test_default_and_schedule_preserved(self):
        self.assertIn('cron: "30 7,11,15,19 * * 0-6"', WORKFLOW)
        self.assertIn("cancel-in-progress: false", WORKFLOW)
        self.assertRegex(WORKFLOW, r'catalogue_receive_only:\n.*\n        type: boolean\n        default: false')
        self.assertTrue(enabled('test', event='schedule'))
        self.assertTrue(enabled('daily-catalogue', event='schedule'))
        self.assertTrue(enabled('daily-catalogue', daily=True))
        self.assertFalse(enabled('daily-catalogue'))
        self.assertTrue(enabled('source-feed-probe', source=True))
        self.assertTrue(enabled('publish-approved', owner='synthetic'))

    def test_private_receive_only_permissions_scope_and_cleanup(self):
        body=JOBS['catalogue-receive-only']
        for expected in ('name: github-pages-routine','deployment: false','contents: read','persist-credentials: false','58a549b75113efe4e9494fee0f576cff1dc7482e',"python-version: '3.12'", "'pydantic>=2.9,<3' 'httpx>=0.28,<0.29'",'secrets.CHILLOUT_READ_KEY','secrets.CATALOGUE_PRESENTATION_B64','secrets.CORE_REPOSITORY_READ_TOKEN','python -m tools.daily_pages receive','if: always()', 'rm -rf -- "$RUNNER_TEMP/sjekkpris-daily"'):
            self.assertIn(expected,body)
        for forbidden in ('needs:', 'pages: write', 'id-token:', 'GH_TOKEN:', 'upload-', 'actions/cache', 'configure-pages', 'deploy-pages', 'render', 'compose', 'package_beta', 'preview_design', '_site', 'daily_pages recheck'):
            self.assertNotIn(forbidden,body)
        self.assertEqual(body.count('run: python -m tools.daily_pages'),1)

if __name__ == '__main__': unittest.main()
