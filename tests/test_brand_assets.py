import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

import brand_assets
import build
import home_release


class BrandAssetsTest(unittest.TestCase):
    def test_approved_source_unchanged(self):
        expected = {
            'sjekkpris-logo-f.svg': '689ed675574f564f7f05649853f3af510dfe597944ea0c294406b1d17f8e8828',
            'sjekkpris-logo-f.png': 'bfda8b880662f281485b5a7f36c4e0ac61bc20a2ee67a242e25c9be8a7422dc4',
            'favicon.svg': '670e84feb67ca86f92655ef077c53fae50fa03bb4e4dd8222be42315bd99abc4',
            'favicon.ico': 'fa9acb69ef336c033fd72a5959c033bfeb8ee2325db8986cd475b76a1d32ef8f',
            'favicon-16x16.png': 'f9a0727fd34a8f8a073130231e60d3b4e7314f6ae7a787220f8803ccfdbe48e4',
            'favicon-32x32.png': '34d93f611896577262540b520cd90b9148a823910ea17a8a855c5c93907a7b45',
            'apple-touch-icon.png': '9b78ad93a63e58850bbc2184a29d5606121c77094a30c1831a1ef84c18af147f',
            'android-chrome-192x192.png': 'f9a488a1222cb7b006586a5f35cb66871a6b5c29091d3abbf886082bf0dd6fb2',
            'android-chrome-512x512.png': 'c1c00c88ab9c4052f0bbc935901ef585e1a2050c59a7219755832992a85be051',
            'site.webmanifest': 'cbbc959799503d231f2643224248541f15b6151891a1247dd8242717b5f70188',
        }
        self.assertEqual({p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                          for p in brand_assets.SOURCE.iterdir()}, expected)
        ns = '{http://www.w3.org/2000/svg}'
        favicon = ET.parse(brand_assets.SOURCE / 'favicon.svg').getroot()
        logo = ET.parse(brand_assets.SOURCE / brand_assets.WORDMARK).getroot()
        self.assertEqual([r.attrib for r in favicon.iter(ns + 'rect')],
                         [r.attrib for r in logo.iter(ns + 'rect')])

    def test_both_renderers_use_shared_brand_with_base_and_accessible_home_link(self):
        for render in (build.page, home_release.page):
            for base in ('/', '/preview/'):
                html = render('Title', '<p>Body</p>', base=base, noindex=True)
                self.assertIn(brand_assets.brand_link(base), html)
                self.assertIn(brand_assets.brand_head(base), html)
                self.assertIn('alt="SjekkPris"', html)
                self.assertNotIn('<span>S</span>jekkPris', html)
                self.assertIn('name="robots" content="noindex"', html)

    def test_generated_files_exact_at_root_and_subpath_manifest_resolves(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            home_release.write_home([], out, base='/', noindex=True, day=build.day, segment=build.segment)
            for name in (*brand_assets.ROOT_ICONS, 'site.webmanifest', brand_assets.WORDMARK, 'sjekkpris-logo-f.png'):
                target = out / ('assets' if name.startswith('sjekkpris-logo') else '') / name
                self.assertEqual(target.read_bytes(), (brand_assets.SOURCE / name).read_bytes())
            original = (brand_assets.SOURCE / brand_assets.WORDMARK).read_bytes()
            negative = (out / 'assets' / brand_assets.DARK_WORDMARK).read_bytes()
            self.assertEqual(negative, original.replace(b'fill="#17263b"', b'fill="#ffffff"', 1))
            brand_assets.write_brand_assets(out, '/preview/')
            manifest = json.loads((out / 'site.webmanifest').read_text())
            self.assertEqual(manifest['name'], 'SjekkPris')
            self.assertEqual([x['src'] for x in manifest['icons']],
                             ['/preview/android-chrome-192x192.png', '/preview/android-chrome-512x512.png'])
