import copy
import tempfile
import unittest
from pathlib import Path
from category_catalog import category_index, category_links, category_navigation, discovery_categories
from home_release import write_home

class Categories(unittest.TestCase):
    def product(self):
        return {'namespace':'catalogue','local_slug':'one','local_name':'Produkt','categories':{'primary':{'id':'leaf','display_name':'Kjøkken','path':[{'id':'root','display_name':'Hjem'},{'id':'leaf','display_name':'Kjøkken'}]}}}

    def test_supplied_ancestors_and_duplicate_memberships(self):
        p=self.product();p['categories']['additional']=[copy.deepcopy(p['categories']['primary'])]
        nodes=category_index([p])
        self.assertEqual(list(nodes),['root','leaf'])
        self.assertEqual(len(nodes['root']['products']),1)
        self.assertEqual(nodes['root']['children'],['leaf'])
        self.assertEqual(category_links(p,nodes,'/beta/'),[('Hjem','/beta/kategori/hjem/'),('Kjøkken','/beta/kategori/kjokken/')])

    def test_missing_and_inactive_are_not_classified(self):
        p=self.product();p['categories']['primary']['active']=False
        self.assertEqual(category_index([p,{'local_category':'Invented'}]),{})

    def test_collisions_fail_instead_of_merging_categories(self):
        a=self.product();b=copy.deepcopy(a);b['categories']['primary']['id']='other';b['categories']['primary']['path']=[]
        with self.assertRaisesRegex(ValueError,'collision'):category_index([a,b])

    def test_builds_linked_preview_pages(self):
        p=self.product();nodes=category_index([p])
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)
            write_home([p],out,base='/beta/',noindex=True,day=lambda x:None,segment=str,categories=nodes)
            html=(out/'kategori/kjokken/index.html').read_text()
            self.assertIn('/beta/p/catalogue/one/',html)
            self.assertIn('/beta/kategori/hjem/',html)
            self.assertIn('content="noindex"',html)
            self.assertNotIn('data-category-id',html)
            self.assertTrue((out/'kategori/index.html').exists())
            self.assertIn('Alle kategorier',category_navigation(nodes,'/beta/'))

    def test_search_facets_use_deduplicated_public_memberships(self):
        p=self.product()
        p['categories']['additional']=[copy.deepcopy(p['categories']['primary'])]
        p['lowest_item_price']={'minor':499000,'currency':'NOK'}
        p['local_brand']='Nord <Test>'
        nodes=category_index([p])
        choices, memberships=discovery_categories(nodes)
        self.assertEqual(choices,[('hjem','Hjem',1),('kjokken','Hjem › Kjøkken',1)])
        self.assertEqual(memberships[('catalogue','one')],[('hjem','Hjem'),('kjokken','Kjøkken')])
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)
            write_home([p],out,base='/',noindex=True,day=lambda x:None,segment=str,categories=nodes)
            import json
            index=json.loads((out/'search-index.json').read_text(encoding='utf-8'))
            self.assertEqual(index[0]['category_terms'],'Hjem Kjøkken')
            self.assertEqual(index[0]['price_minor'],499000)
            self.assertEqual(index[0]['currency'],'NOK')
            h=(out/'search/index.html').read_text(encoding='utf-8')
            self.assertIn('data-category-slugs="hjem kjokken"',h)
            self.assertIn('data-category-terms="Hjem Kjøkken"',h)
            self.assertIn('id="listing-category"',h)
            self.assertIn('Nord &lt;Test&gt; (1)',h)
            self.assertIn('Alle kategorier (1)', h)
            self.assertIn('Alle merker (1)', h)
            self.assertNotIn('data-category-id',h)
            self.assertNotIn('value="leaf"',h)

    def test_parent_and_sibling_navigation_only_from_taxonomy(self):
        p=self.product()
        q=copy.deepcopy(p)
        q.update(local_slug='two',local_name='Annet produkt')
        q['categories']['primary']={'id':'sibling','display_name':'Hage','path':[{'id':'root','display_name':'Hjem'},{'id':'sibling','display_name':'Hage'}]}
        nodes=category_index([p,q])
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)
            write_home([p,q],out,base='/',noindex=True,day=lambda x:None,segment=str,categories=nodes)
            parent=(out/'kategori/hjem/index.html').read_text(encoding='utf-8')
            leaf=(out/'kategori/kjokken/index.html').read_text(encoding='utf-8')
            self.assertIn('href="/kategori/hjem/" aria-current="page"', parent)
            self.assertIn('href="/kategori/hjem/" aria-current="location"', leaf)
            overview = (out/'kategori/index.html').read_text(encoding='utf-8')
            self.assertIn('href="/kategori/" aria-current="page"', overview)
            self.assertNotIn('aria-current=', category_navigation(nodes, '/'))
            self.assertIn('aria-label="Underkategorier"',parent)
            self.assertIn('href="/kategori/kjokken/"',parent)
            self.assertIn('href="/kategori/hage/"',parent)
            self.assertIn('aria-label="Se også i Hjem"',leaf)
            self.assertIn('href="/kategori/hage/"',leaf)
            self.assertNotIn('href="/p/catalogue/two/"',leaf)
