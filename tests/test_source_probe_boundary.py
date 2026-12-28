import tempfile
import unittest
from pathlib import Path
import check_output

ROOT = Path(__file__).resolve().parents[1]

class SourceProbeBoundary(unittest.TestCase):
    def test_probe_is_explicit_main_once_and_gated(self):
        body=(ROOT/'.github/workflows/pages.yml').read_text().split('  source-feed-probe:\n',1)[1]
        for value in ("github.event_name == 'workflow_dispatch'", "github.ref == 'refs/heads/main'", 'github.run_attempt == 1', 'inputs.source_feed_probe', '!inputs.daily_catalogue', "vars.SOURCE_FEED_PROBE_ENABLED == 'true'", 'contents: read'):
            self.assertIn(value, body)
        for value in ('upload-artifact@','upload-pages-artifact@','actions/cache@','deploy-pages','python -m tools.daily_pages','pages: write','id-token: write'):
            self.assertNotIn(value,body)
    def test_private_temp_cleanup_and_exact_cli(self):
        body=(ROOT/'.github/workflows/pages.yml').read_text().split('  source-feed-probe:\n',1)[1]
        for value in ('umask 077','mktemp -d', "trap 'rm -rf --", 'CHILLOUT_SOURCE_FEED_KEY: ${{ secrets.CHILLOUT_SOURCE_FEED_KEY }}', '--property sjekkpris-no --feed owlet','python -m tools.receive_standard_feed', 'b01c73d6691b369002e96a6a0e008189ee057939'):
            self.assertIn(value,body)
    def test_other_dispatch_paths_exclude_probe(self):
        body=(ROOT/'.github/workflows/pages.yml').read_text().split('  catalogue-receive-only:\n',1)[0]
        self.assertEqual(body.count('!inputs.source_feed_probe'),4)
        self.assertIn('cron: "30 7,11,15,19 * * 0-6"',body)
        self.assertIn('ref: 58a549b75113efe4e9494fee0f576cff1dc7482e',body)
    def test_afk_and_existing_guards_hide_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            page=Path(tmp)/'index.html'
            for value in ('afk_SYNTHETIC', 'AFK_SYNTHETIC','apk_SYNTHETIC','prd_SYNTHETIC'):
                page.write_text(value)
                problems=check_output.check(Path(tmp))
                self.assertTrue(problems)
                self.assertTrue(all(value not in p for p in problems))
            page.write_text('Ingen pris')
            self.assertEqual(check_output.check(Path(tmp)),[])

if __name__=='__main__':unittest.main()

