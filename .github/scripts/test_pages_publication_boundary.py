"""Regression boundary: repository events may verify but cannot publish Pages.

Inspect the checked-in workflow surface, not a mocked event classifier. A future
publisher must replace this closed boundary through an explicitly reviewed change.
"""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]


class PagesPublicationBoundary(unittest.TestCase):
    def setUp(self):
        self.workflow = (ROOT / '.github/workflows/pages.yml').read_text('utf-8')
        self.active = '\n'.join(line for line in self.workflow.splitlines()
                                if not line.lstrip().startswith('#'))
        self.active, self.routine = self.active.split('\n  daily-catalogue:', 1)

    def test_only_explicit_owner_job_has_deploy_capability(self):
        jobs = self.active.split('\njobs:\n', 1)[1]
        self.assertEqual(re.findall(r'^  ([\w-]+):$', jobs, re.M),
                         ['test', 'delivery-candidate', 'owner-release-check', 'publish-approved'])
        before, publisher = jobs.split('\n  publish-approved:', 1)
        self.assertNotRegex(before, r'(?m)^\s*(?:pages|id-token|contents|actions):\s*write\b')
        self.assertNotIn('upload-pages-artifact@', before)
        self.assertNotIn('deploy-pages@', before)
        self.assertIn("github.event_name == 'workflow_dispatch'", publisher)
        self.assertIn("github.ref == 'refs/heads/main'", publisher)
        self.assertIn("inputs.owner_release_plan != ''", publisher)
        self.assertIn("inputs.delivery_run_id == ''", publisher)
        self.assertIn('github.run_attempt == 1', publisher)
        self.assertIn('needs: owner-release-check', publisher)
        self.assertIn('environment:\n      name: github-pages', publisher)
        self.assertLess(publisher.index('python -m tools.owner_release'),
                        publisher.index('upload-pages-artifact@'))
        self.assertEqual(publisher.count('contents: write'), 1)
        self.assertIn('OWNER_RELEASE_STAGE: publish', publisher)
        self.assertIn('OWNER_RELEASE_STAGE: preflight', before)
        self.assertNotIn('write-all', self.active)

    def test_metadata_retry_is_only_inside_exact_owner_publisher(self):
        before, publisher = self.active.split('\n  publish-approved:', 1)
        self.assertNotIn('./.pages-deploy-action', before)
        self.assertEqual(publisher.count('uses: ./.pages-deploy-action'), 1)
        self.assertIn('repository: actions/deploy-pages', publisher)
        self.assertIn('ref: 368f82528645a54fb793d4d04e342629a3f51346', publisher)
        self.assertIn('persist-credentials: false', publisher)
        self.assertIn('id: pages_artifact', publisher)
        self.assertIn('steps.pages_artifact.outputs.artifact_id', publisher)
        self.assertIn('PAGES_EXPECTED_RUN_ID: ${{ github.run_id }}', publisher)
        self.assertLess(publisher.index('python -m tools.owner_release'), publisher.index('prepare_pages_lookup.py'))
        self.assertLess(publisher.index('prepare_pages_lookup.py'), publisher.index('upload-pages-artifact@'))
        self.assertLess(publisher.index('upload-pages-artifact@'), publisher.index('uses: ./.pages-deploy-action'))
        self.assertNotIn('gh run rerun', publisher)

    def test_other_workflows_have_no_pages_deploy(self):
        for path in (ROOT / '.github/workflows').glob('*.y*ml'):
            if path.name == 'pages.yml':
                continue
            active = '\n'.join(line for line in path.read_text('utf-8').splitlines()
                               if not line.lstrip().startswith('#'))
            self.assertNotRegex(active, r'actions/(?:configure-pages|deploy-pages)@')

    def test_legacy_api_rebuild_and_secret_are_disconnected(self):
        self.assertNotIn('CHILLOUT_READ_KEY', self.active)
        self.assertNotRegex(self.active, r'python\s+build\.py')
        self.assertNotIn('package_beta.py _site', self.active)
        self.assertNotIn('upload-artifact@', self.active)

    def test_routine_publisher_is_activation_gated_and_uses_existing_environment(self):
        for required in ("github.ref == 'refs/heads/main'", "vars.CATALOGUE_DAILY_ENABLED == 'true'",
                         "github.event_name == 'schedule'", "inputs.daily_catalogue",
                         "inputs.owner_release_plan == ''", "inputs.delivery_run_id == ''",
                         'needs: test', 'environment:\n      name: github-pages-routine',
                         'contents: read', 'actions: read', 'deployments: read',
                         'ref: 44aeea158b79bfa7b8e4d9bbb124bab8edac15ce',
                         'PAGES_EXPECTED_ARTIFACT_ID: ${{ steps.pages_artifact.outputs.artifact_id }}',
                         'PAGES_EXPECTED_RUN_ID: ${{ github.run_id }}'):
            self.assertIn(required,self.routine)
        self.assertNotIn('contents: write',self.routine)
        self.assertLess(self.routine.index('python -m tools.daily_pages recheck'),self.routine.index('upload-pages-artifact@'))
        self.assertLess(self.routine.index('uses: ./.pages-deploy-action'),self.routine.index('python -m tools.daily_pages verify'))
        self.assertNotIn('gh run rerun',self.routine)
        self.assertNotRegex(self.routine,r'python\s+build\.py')

    def test_dispatch_still_requires_verified_synthetic_candidate(self):
        self.assertIn("if: github.event_name == 'workflow_dispatch' && inputs.delivery_run_id != ''", self.active)
        self.assertIn('--synthetic-only', self.active)
        self.assertIn('--baseline-site', self.active)
        self.assertIn('--result-sha256', self.active)
        self.assertIn('--candidate-tree-sha256 "$CANDIDATE_TREE_SHA256"', self.active)
        self.assertNotRegex(self.active, r'(?m)^      (?:publish|deploy|approve|approved):')


if __name__ == '__main__':
    unittest.main()
