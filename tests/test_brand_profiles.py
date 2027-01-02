import tempfile
import unittest
from pathlib import Path

import build
from brand_profiles import prepare
from home_release import write_home


class BrandProfilesTest(unittest.TestCase):
    def setUp(self):
        self.products = [dict(namespace='catalogue',local_slug='first',local_name='First',local_brand='A & B'),
                         dict(namespace='catalogue',local_slug='second',local_name='Second',local_brand='Other'),
                         dict(namespace='catalogue',local_slug='unknown',local_name='Unknown')]

    def test_explicit_noindex_and_exact_membership(self):
        self.assertEqual(prepare(None,self.products,noindex=False),[])
        for routes in ({'../oops':'A & B'}, {'a':'Unknown'}, {'a':'a & b'}, {'a':'Other','b':'Other'}):
            with self.assertRaises(ValueError):
                prepare(routes,self.products,noindex=True)
        with self.assertRaises(ValueError):
            prepare({'a':'A & B'},self.products,noindex=False)
        self.assertEqual(prepare({'a':'A & B'},self.products,noindex=True)[0][2],self.products[:1])

    def test_private_render_scope_and_existing_routes(self):
        with tempfile.TemporaryDirectory() as temp:
            out=Path(temp)
            kwargs=dict(base='/preview/',noindex=True,day=build.day,segment=build.segment)
            write_home(self.products,out,**kwargs)
            self.assertFalse((out/'merke').exists())
            self.assertNotIn('Utforsk merker',(out/'index.html').read_text(encoding='utf-8'))
            write_home(self.products,out,brand_profiles={'a':'A & B'},**kwargs)
            home=(out/'index.html').read_text(encoding='utf-8')
            profile=(out/'merke'/'a'/'index.html').read_text(encoding='utf-8')
            self.assertIn('/preview/merke/a/',home)
            self.assertIn('A &amp; B',profile)
            self.assertIn('/preview/p/catalogue/first/',profile)
            self.assertNotIn('/preview/p/catalogue/second/',profile)
            self.assertNotIn('/preview/p/catalogue/unknown/',profile)
            self.assertIn('name="robots" content="noindex"',profile)
            self.assertTrue((out/'search'/'index.html').exists())
