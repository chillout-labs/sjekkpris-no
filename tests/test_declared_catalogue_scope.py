"""Synthetic declared-scope extension; no credentials or external requests."""
import base64
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zlib

from tools.daily_pages import unpack_presentation
from tools.daily_catalogue_receiver import expected_product_routes


def presentation(count):
    scope = dict(property_id='sjekkpris-no', environment='test', locale='nb')
    rows = [dict(product_id=f'synthetic-{i}', namespace='catalogue',
                 local_slug=f'fixture-{i}', registered_url=f'/p/fixture-{i}/',
                 approved_display_name=f'Fixture {i}') for i in range(count)]
    return {'scope.json': scope | {'product_ids': [r['product_id'] for r in rows]},
            'products.json': scope | {'products': rows},
            'categories.json': scope | {'categories': [dict(category_id='fixture-cat',
                registered_url='/k/fixture/', approved_display_name='Fixture',
                parent_id=None, path_ids=['fixture-cat'])]}}


def unpack(doc, dest):
    raw = zlib.compress(json.dumps(doc).encode())
    unpack_presentation(base64.b64encode(raw), hashlib.sha256(raw).hexdigest(), dest)


def payload(doc):
    from test_build import INDEX, COMPARISONS
    cards, details = [], []
    category = dict(id='fixture-cat', display_name='Fixture',
                    path=[dict(id='fixture-cat', display_name='Fixture')])
    for i, row in enumerate(doc['products.json']['products']):
        # Keep one existing page without offers, also after extension.
        empty = i == 0
        card = copy.deepcopy(INDEX['products'][1 if empty else 0])
        detail = copy.deepcopy(COMPARISONS['fixture-empty' if empty else 'fixture-lamp'])
        identity = dict(namespace=row['namespace'], local_slug=row['local_slug'],
                        local_name=row['approved_display_name'],
                        image={'url': 'https://chillout.example.invalid/images/'+'x'*43})
        card.update(identity, categories={'primary': category})
        detail.update(identity=identity, product_id=row['product_id'])
        if empty:
            detail['offers'] = []
        cards.append(card); details.append(detail)
    return dict(property_id='sjekkpris-no', environment='test', domain='sjekkpris.no',
                locales={'nb': {'catalogue': {'property_id':'sjekkpris-no', 'products':cards},
                                'products':details}})


class DeclaredScopeTests(unittest.TestCase):
    def test_existing_and_extended_private_packages_and_exact_routes(self):
        for count in (157, 179):
            with self.subTest(count=count), tempfile.TemporaryDirectory() as tmp:
                doc=presentation(count); dest=Path(tmp)/'maps'; unpack(doc,dest)
                with patch.dict(os.environ, {'CATALOGUE_PRESENTATION_ROOT':str(dest)}):
                    self.assertEqual(expected_product_routes(payload(doc)),
                                     {r['registered_url'] for r in doc['products.json']['products']})
                self.assertEqual((dest/'scope.json').stat().st_mode & 0o777, 0o600)

    def test_empty_duplicate_missing_extra_and_substituted_ids_refused_before_write(self):
        good=presentation(179)
        variants=[]
        for change in ('duplicate_scope','duplicate_map','missing','extra','substitute','empty'):
            doc=copy.deepcopy(good); ids=doc['scope.json']['product_ids']; rows=doc['products.json']['products']
            if change=='duplicate_scope': ids.append(ids[0])
            elif change=='duplicate_map': rows.append(copy.deepcopy(rows[0]))
            elif change=='missing': rows.pop()
            elif change=='extra': ids.append('unexpected')
            elif change=='substitute': rows[-1]['product_id']='unexpected'
            else: ids.clear(); rows.clear()
            variants.append((change,doc))
        for name,doc in variants:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                dest=Path(tmp)/'maps'
                with self.assertRaisesRegex(ValueError,'presentation_product_scope'): unpack(doc,dest)
                self.assertFalse(dest.exists())

    def test_payload_and_map_identity_or_route_mismatch_refused(self):
        for change in ('missing','extra','duplicate','substitute','map_identity','map_route'):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as tmp:
                doc=presentation(179); data=payload(doc); items=data['locales']['nb']['products']
                if change=='missing': items.pop()
                elif change=='extra': items.append(copy.deepcopy(items[0]))
                elif change=='duplicate': items[-1]=copy.deepcopy(items[0])
                elif change=='substitute': items[-1]['identity']['local_slug']='unexpected'
                elif change=='map_identity': doc['products.json']['products'][-1]['local_slug']='fixture-0'
                else: doc['products.json']['products'][-1]['registered_url']='/p/fixture-0/'
                dest=Path(tmp)/'maps'; unpack(doc,dest)
                with patch.dict(os.environ, {'CATALOGUE_PRESENTATION_ROOT':str(dest)}):
                    with self.assertRaisesRegex(ValueError,'registered_product_'): expected_product_routes(data)

    def test_real_renderer_extends_157_to_179_and_preserves_pages_and_aliases(self):
        repo=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); baseline=root/'baseline'; baseline.mkdir()
            (baseline/'404.html').write_text('<html><head><meta name="robots" content="noindex"></head><body>Not found</body></html>')
            preserved=b'<html><head><meta name="robots" content="noindex"></head><body>Preserved information</body></html>'
            (baseline/'about').mkdir(); (baseline/'about/index.html').write_bytes(preserved)
            (baseline/'search').mkdir(); (baseline/'search/index.html').write_text('Old search')
            (baseline/'kategori').mkdir(); (baseline/'kategori/index.html').write_text('Old categories')
            old_routes=set()
            for count in (157,179):
                doc=presentation(count); maps=root/f'maps-{count}'; unpack(doc,maps)
                source=root/f'catalogue-{count}.json'; source.write_text(json.dumps(payload(doc)))
                out=root/f'site-{count}'
                result=subprocess.run([sys.executable,str(repo/'tools/render_daily_catalogue.py'),
                    '--catalogue',str(source),'--site',str(out),'--maps',str(maps),
                    '--baseline',str(baseline)],capture_output=True,text=True,
                    env=os.environ | {'CHILLOUT_ORIGIN':'https://chillout.example.invalid'},timeout=60)
                self.assertEqual(result.returncode,0,result.stderr)
                search=json.loads((out/'search-index.json').read_text())
                routes={x['url'] for x in search}
                self.assertEqual(len(search),count); self.assertTrue(old_routes <= routes)
                self.assertEqual(sum(x['price'] is None for x in search),1)
                self.assertEqual((out/'about/index.html').read_bytes(),preserved)
                self.assertEqual((out/'search/index.html').read_bytes(),(out/'sok/index.html').read_bytes())
                self.assertEqual((out/'kategori/index.html').read_bytes(),(out/'k/index.html').read_bytes())
                sitemap=(out/'sitemap.xml').read_text()
                self.assertEqual(sitemap.count('<loc>'),count+1)
                for route in routes:
                    self.assertIn('https://sjekkpris.no'+route,sitemap)
                empty=(out/'p/fixture-0/index.html').read_text()
                self.assertNotIn('/go/',empty); self.assertNotIn('"offers":',empty)
                baseline=out; old_routes=routes
