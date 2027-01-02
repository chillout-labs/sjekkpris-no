"""Discovery regression: current ranking flags, readable static links, no store guessing."""
import copy
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import build
from home_release import write_home
from home_ui import render_product_card
from test_build import offer, INDEX, COMPARISONS


class DiscoveryTests(unittest.TestCase):
    def test_eligible_offer_count_ignores_excluded_and_noneligible(self):
        rows = [
            offer('a', 'Samme butikk', 100),
            offer('b', 'Samme butikk', 200),
            offer('c', 'Butikk C', 300, eligible=False),
            offer('d', 'Stale', 400, stale=True),
            offer('e', 'Missing price', None),
        ]
        result = build.discovery_facts({'offers': rows, 'excluded': [offer('f', 'Excluded', 10)]})
        self.assertEqual(result, {'_qualified_offer_count': 2, '_qualified_store_count': 0, '_in_stock': True})

    def test_distinct_stores_require_eligibility_and_clickout(self):
        def row(key, merchant, **kwargs):
            return dict(offer(key, 'Identisk navn', 100, **kwargs), merchant={'id': merchant})
        rows = [row('a', 'A', clickout_available=True),
                row('b', 'A', clickout_available=True),
                row('c', 'B', clickout_available=True, availability='unknown'),
                row('d', 'C', eligible=False, clickout_available=True),
                row('e', 'D', clickout_available=False)]
        rows[1]['provider'] = 'Annet nettverk'
        result = build.discovery_facts({'offers': rows, 'excluded': [row('f', 'E', clickout_available=True)]})
        self.assertEqual(result['_qualified_store_count'], 2)
        self.assertEqual(result['_qualified_offer_count'], 4)
        self.assertFalse(build.discovery_facts({'offers': [rows[2]]})['_in_stock'])

    def test_incomplete_store_ids_do_not_turn_into_zero_or_partial_counts(self):
        known = dict(offer('a', 'Shop', 100, clickout_available=True), merchant={'id': 'A'})
        for missing in (None, {}, {'id': ''}, {'id': ' '}, {'id': []}):
            with self.subTest(missing=missing):
                rows = [known, dict(known, merchant=missing)]
                self.assertIsNone(build.qualified_store_count(rows))
        self.assertIsNone(build.qualified_store_count(None))
        self.assertEqual(build.qualified_store_count([]), 0)
        self.assertIsNone(build.qualified_store_count([dict(known, merchant=None)]))

    def test_store_order_and_counts_reach_all_cards_with_original_taxonomy(self):
        from category_catalog import category_index
        products = []
        for i, count in enumerate((None, 0, 1, 3, 3)):
            products.append(dict(INDEX['products'][0], local_slug=f'fixture-{i}',
                                 categories={'primary': {'id': 'cat', 'display_name': 'TV'}},
                                 _qualified_store_count=count, _qualified_offer_count=4))
        nodes = category_index([{k: v for k, v in p.items() if not k.startswith('_')} for p in products])
        before = copy.deepcopy((products, nodes))
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            write_home(products, path, base='/', noindex=True, day=build.day,
                       segment=build.segment, categories=nodes)
            for page in ('index.html', 'search/index.html', 'kategori/tv/index.html'):
                html = (path / page).read_text(encoding='utf-8')
                cards = html.split('<article class="sp-product-card">')[1:]
                self.assertEqual(len(cards), 5)
                for card, i in zip(cards, (3, 4, 2, 1, 0)):
                    self.assertIn(f'/p/catalogue/fixture-{i}/', card)
                self.assertIn('3 butikker', cards[0])
                self.assertIn('1 butikk', cards[2])
                self.assertIn('Ingen kjøpbare tilbud', cards[3])
                self.assertIn('4 tilbud', cards[4])
                self.assertEqual(html.count('data-store-count="'), 4)
                if page != 'index.html':
                    self.assertIn('id="listing-compare"', html)
            self.assertEqual((products, nodes), before)

    def test_missing_merchant_id_keeps_offer_label_instead_of_a_store_count(self):
        body = {'offers': [offer('a', 'Shop', 100, clickout_available=True)]}
        p = dict(INDEX['products'][0], **build.discovery_facts(body))
        html = render_product_card(p, base='/', money=build.money, day=build.day, segment=build.segment)
        self.assertIn('1 kvalifisert tilbud', html)
        self.assertNotIn('data-store-count', html)
        self.assertNotIn('1 butikk', html)

    def test_in_stock_only_with_eligible_exact_status(self):
        for status in ('backorder', 'preorder', 'out_of_stock', 'unknown', 'in_stock'):
            with self.subTest(status=status):
                facts = build.discovery_facts({'offers': [offer('a', 'Shop', 100, availability=status)]})
                self.assertEqual(facts['_in_stock'], status == 'in_stock')
        self.assertFalse(build.discovery_facts({'offers': [offer('a', 'Shop', 100, eligible=False)]})['_in_stock'])

    def test_card_has_full_escaped_name_and_truthful_offer_label(self):
        p = copy.deepcopy(INDEX['products'][0])
        p.update(local_name='Model <X> & long name', offer_count=99, _qualified_offer_count=2, _in_stock=True)
        h = render_product_card(p, base='/', money=build.money, day=build.day, segment=build.segment)
        self.assertIn('title="Model &lt;X&gt; &amp; long name"', h)
        self.assertIn('data-in-stock="true"', h)
        self.assertIn('2 kvalifiserte tilbud', h)
        self.assertNotIn('99 tilbud', h)
        self.assertNotIn('2 butikker', h)
        self.assertIn('Laveste varepris', h)

    def test_no_qualification_is_not_reported_as_active_offers(self):
        p = copy.deepcopy(INDEX['products'][0])
        p.update(_qualified_offer_count=0, _in_stock=False)
        h = render_product_card(p, base='/', money=build.money, day=build.day, segment=build.segment)
        self.assertIn('Ingen kvalifiserte tilbud', h)
        self.assertIn('data-in-stock="false"', h)
        self.assertNotIn('aktive tilbud', h)

    def test_all_product_links_server_rendered_and_brand_search_index(self):
        import json
        products = [dict(INDEX['products'][0], local_slug=f'fixture-{i}', local_brand='Eksempel',
                         _qualified_offer_count=1, _in_stock=i % 2 == 0) for i in range(70)]
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            write_home(products, path, base='/', noindex=True, day=build.day, segment=build.segment)
            h = (path/'search/index.html').read_text(encoding='utf-8')
            self.assertEqual(h.count('<article class="sp-product-card">'), 70)
            self.assertIn('id="listing-stock"', h)
            self.assertNotIn('id="listing-compare"', h)
            self.assertIn('id="listing-more"', h)
            self.assertIn('href="/p/catalogue/fixture-69/"', h)
            self.assertTrue(all(row['brand']=='Eksempel' for row in json.loads((path/'search-index.json').read_text())))

    def test_build_reuses_single_comparison_per_product_and_keeps_input_unchanged(self):
        from unittest.mock import patch
        products = copy.deepcopy(INDEX['products'])
        details = copy.deepcopy(COMPARISONS)
        before = copy.deepcopy((products, details))
        with TemporaryDirectory() as tmp:
            out = Path(tmp)/'site'
            with patch.object(build, 'catalogue', return_value=products) as catalogue, \
                 patch.object(build, 'comparison', side_effect=lambda client, ns, slug: details[slug]) as comparisons, \
                 patch('socket.create_connection', side_effect=AssertionError('network forbidden')):
                self.assertEqual(build.build(object(), out, base='/', noindex=True), 2)
            self.assertEqual(catalogue.call_count, 1)
            self.assertEqual(comparisons.call_count, 2)
            h=(out/'search/index.html').read_text(encoding='utf-8')
            self.assertIn('3 kvalifiserte tilbud', h)
            self.assertIn('Ingen kjøpbare tilbud', h)
            self.assertIn('data-in-stock="true"', h)
            self.assertIn('data-in-stock="false"', h)
            self.assertNotIn('prd_FIXTURE', h)
            self.assertEqual((products, details), before)
