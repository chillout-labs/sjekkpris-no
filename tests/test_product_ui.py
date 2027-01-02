"""Rendering regressions with synthetic data; these are not visual approvals."""
import copy
import unittest

import build
from test_build import COMPARISONS, INDEX, TOKEN_WINNER, offer


class ProductUITest(unittest.TestCase):
    def test_known_total_shows_actual_breakdown_and_merchant(self):
        winner = offer('total', 'FIXTURE Shop <A>', 129900,
                       shipping_state='known_amount',
                       total={'minor': 134800, 'currency': 'NOK'},
                       token=TOKEN_WINNER)
        winner['shipping']['amount'] = {'minor': 4900, 'currency': 'NOK'}
        winner['ranking']['total_price']['ranking_eligible'] = True
        selected, kind = build.find_hero_offer([winner], 'total', None)
        html = build.render_price_hero(selected, kind)
        self.assertEqual(kind, 'total')
        self.assertIn('Laveste kjente totalpris', html)
        self.assertIn('1\u00a0348 kr', html)
        self.assertIn('Varepris 1\u00a0299 kr + frakt 49 kr', html)
        self.assertIn('hos FIXTURE Shop &lt;A&gt;', html)
        self.assertIn('Gå til butikken', html)
        self.assertNotIn('Gå til FIXTURE', html)

    def test_unknown_shipping_does_not_become_free_shipping(self):
        winner = offer('item', 'FIXTURE Shop', 129900, token=TOKEN_WINNER)
        selected, kind = build.find_hero_offer([winner], None, 'item')
        html = build.render_price_hero(selected, kind)
        self.assertEqual(kind, 'item')
        self.assertIn('Laveste varepris', html)
        self.assertIn('Frakt ukjent', html)
        self.assertNotIn('frakt 0 kr', html)
        self.assertNotIn('Laveste kjente totalpris', html)

    def test_no_winner_is_not_invented_from_cheapest_offer(self):
        winner = offer('cheap', 'FIXTURE Shop', 100, token=TOKEN_WINNER)
        selected, kind = build.find_hero_offer([winner], 'missing', 'missing')
        self.assertEqual((selected, kind), (None, 'none'))
        html = build.render_price_hero({}, kind)
        self.assertIn('Ingen sammenlignbar pris', html)
        self.assertNotIn('/go/', html)

    def test_long_merchant_names_preserve_text_and_escape_markup(self):
        name = 'EksempelbutikkMedLangtNavn<Butikk>&Mer'
        row = offer('a', name, 12000, token=TOKEN_WINNER)
        for html in (build.render_price_hero(row, 'item'), build.offer_row(row, lowest='a', excluded=False)):
            self.assertIn('<span class="sp-long-merchant">EksempelbutikkMedLangtNavn&lt;Butikk&gt;&amp;Mer</span>', html)
            self.assertNotIn('<Butikk>', html)
        row['advertiser'] = 'Eksempelbutikk med et langt navn'
        self.assertNotIn('sp-long-merchant', build.render_price_hero(row, 'item'))

    def test_stock_status_precedes_the_shop_link_in_both_price_modes(self):
        for status, label in [('preorder', 'Forhåndsbestilling'), ('backorder', 'Restordre')]:
            row = offer('a', 'Fixture', 12000, availability=status, token=TOKEN_WINNER,
                        shipping_state='confirmed_free', total={'minor': 12000, 'currency': 'NOK'})
            for mode in ('item', 'total'):
                html = build.render_price_hero(row, mode)
                self.assertLess(html.index(label), html.index('Gå til butikken'))
                self.assertIn(f'hero-{mode}-facts', html)

    def test_stock_observation_and_price_confirmation_are_independent(self):
        row = offer('a', 'Fixture', 12000, last_confirmed='2026-12-29T07:00:00+00:00')
        for render in (lambda: build.render_price_hero(row, 'item'),
                       lambda: build.offer_row(row, lowest='a', excluded=False)):
            html = render()
            self.assertIn('Pris bekreftet 29.12.2026', html)
            self.assertIn('På lager', html)
            self.assertIn('Lagerdato ukjent', html)
            self.assertNotIn('Lagerstatus oppgitt 29.12.2026', html)
            row['availability_observed_at'] = '2026-12-26T23:30:00+00:00'
            html = render()
            self.assertIn('Lagerstatus oppgitt 27.12.2026', html)
            self.assertNotIn('Lagerdato ukjent', html)
            del row['availability_observed_at']

    def test_missing_or_invalid_observations_do_not_create_dates(self):
        row = offer('a', 'Fixture', 12000, last_confirmed=None)
        row['availability_observed_at'] = 'invalid'
        html = build.render_price_hero(row, 'item')
        self.assertIn('Lagerdato ukjent', html)
        self.assertNotIn('Pris bekreftet', html)
        self.assertNotIn('Levering ikke oppgitt', html)
        self.assertEqual(html.count('Frakt ukjent'), 1)
        row['availability']['status'] = 'unknown'
        self.assertIn('Lagerstatus ukjent', build.render_price_hero(row, 'item'))

    def test_stale_or_inactive_rows_do_not_imply_current_stock(self):
        for flag in ('stale', 'withdrawn', 'deselected'):
            row = offer('a', 'Fixture', 12000, eligible=False)
            row[flag] = True
            html = build.offer_row(row, lowest=None, excluded=False)
            self.assertNotIn('På lager', html)
            self.assertNotIn('Pris bekreftet', html)
            self.assertIn('Lagerstatus ukjent', html)

    def test_empty_product_has_no_store_cta(self):
        html = build.product_body(INDEX['products'][0], {'offers': []}, base='/')
        self.assertIn('Ingen tilbud akkurat nå', html)
        self.assertNotIn('class="sp-offer-link"', html)
        self.assertNotIn('Gå til butikken', html)
        self.assertNotIn('/go/', html)

    def test_single_heading_precedes_image_in_document(self):
        body = copy.deepcopy(COMPARISONS['fixture-lamp'])
        body['identity']['image'] = {'url': 'https://sjekkpris.no/assets/test-product.png'}
        html = build.product_body(INDEX['products'][0], body, base='/beta/')
        self.assertEqual(html.count('<h1'), 1)
        self.assertLess(html.index('<h1'), html.index('<img'))
        self.assertNotIn('FIXTURE Lamp <b>', html)

    def test_constant_history_uses_centered_line_and_one_price_summary(self):
        from rich_ui import history
        html = history([('01.12.2026', 4990), ('02.12.2026', 4990)])
        self.assertIn('Uendret varepris i perioden', html)
        self.assertIn('points="20.0,80.0 300.0,80.0"', html)
        self.assertNotIn('Høyest:', html)
        self.assertNotIn('Lavest i perioden', html)
        self.assertEqual(html.count('<tr>'), 2)

    def test_long_history_retains_every_value_without_overlapping_markers(self):
        from rich_ui import history
        points = [(str(i), 4000 + i) for i in range(365)]
        html = history(points)
        self.assertEqual(html.count('<circle '), 1)
        self.assertEqual(html.count('<tr>'), len(points))
        self.assertIn('max="364"', html)
        self.assertIn('class="sp-history-scroll" tabindex="0" role="region"', html)
        self.assertNotIn('sp-history-scroll', history(points[:35]))
        self.assertEqual(len(html.split('<polyline points="')[1].split('"')[0].split()), len(points))
        self.assertEqual(history(points[:7]).count('<circle '), 7)
        for direction in ('Forrige', 'Neste'):
            label = f'aria-label="{direction} prisobservasjon"'
            self.assertIn(label, html)
            self.assertNotIn(label, history(points[:35]))

    def test_single_observation_shows_actual_price_without_a_trend(self):
        product = INDEX['products'][0]
        body = {'offers': []}
        html = build.product_body(product, body, base='/',
                                  presentation={'history': [('01.12.2026', 5490)]})
        self.assertIn('Varepris uten frakt · 01.12.2026', html)
        self.assertIn('<strong>5 490 kr</strong>', html)
        self.assertNotIn('Ingen prishistorikk ennå', html)
        self.assertNotIn('Lavest i perioden', html)
        self.assertNotIn('data-observations=', html)
        self.assertNotIn('type="range"', html)
        empty = build.product_body(product, body, base='/', presentation={'history': []})
        self.assertIn('Ingen prishistorikk ennå', empty)

    def test_product_navigation_targets_are_named_and_focusable_without_scripts(self):
        product = INDEX['products'][0]
        body = COMPARISONS['fixture-lamp']
        sections = {'prices': 'Butikker og priser', 'history': 'Prishistorikk',
                    'about': 'Om produktet', 'specifications': 'Spesifikasjoner'}
        for extra in (None, {'alternatives': [('Demo', 'Eksempel', 'Se produkt', '/p/demo/')]}):
            with self.subTest(rich=bool(extra)):
                html = build.product_body(product, body, base='/', presentation=extra)
                expected = dict(sections)
                if extra:
                    expected['alternatives'] = 'Hva får jeg for pengene?'
                else:
                    self.assertNotIn('href="#alternatives"', html)
                for key, title in expected.items():
                    self.assertEqual(html.count(f'href="#{key}"'), 1)
                    self.assertIn(f'id="{key}" tabindex="-1" aria-labelledby="{key}-heading"', html)
                    self.assertIn(f'<h2 id="{key}-heading">{title}</h2>', html)

    def test_header_search_preserves_base_path_and_noindex(self):
        html = build.page('Test', '', base='/beta/', noindex=True)
        self.assertIn('action="/beta/search/" method="get"', html)
        self.assertIn('name="q"', html)
        self.assertIn('<meta name="robots" content="noindex">', html)
        self.assertIn('<details class="sp-menu">', html)

    def test_confirmed_free_shipping_is_explicit(self):
        winner = offer('free', 'FIXTURE Shop', 129900,
                       shipping_state='confirmed_free',
                       total={'minor': 129900, 'currency': 'NOK'})
        winner['ranking']['total_price']['ranking_eligible'] = True
        selected, kind = build.find_hero_offer([winner], 'free', None)
        html = build.render_price_hero(selected, kind)
        self.assertIn('Varepris 1\u00a0299 kr + frakt 0 kr', html)
        self.assertIn('Fri frakt', html)

    def test_test_shipping_terms_cannot_support_a_hero_claim(self):
        winner = offer('test', 'FIXTURE Shop', 100,
                       shipping_state='confirmed_free',
                       total={'minor': 100, 'currency': 'NOK'})
        winner['ranking']['total_price']['ranking_eligible'] = True
        winner['shipping']['terms'] = {'is_test_data': True}
        self.assertEqual(build.find_hero_offer([winner], 'test', 'test'), (None, 'none'))
        html = build.offer_row(winner, lowest=None, excluded=False)
        self.assertIn('Frakt ikke bekreftet', html)
        self.assertIn('Totalpris ukjent', html)
        self.assertNotIn('Fri frakt', html)

    def test_api_total_winner_takes_priority_over_lower_item_price(self):
        total = offer('total', 'FIXTURE Total Shop', 200,
                      shipping_state='confirmed_free',
                      total={'minor': 200, 'currency': 'NOK'})
        total['ranking']['total_price']['ranking_eligible'] = True
        item = offer('item', 'FIXTURE Item Shop', 100)
        selected, kind = build.find_hero_offer([item, total], 'total', 'item')
        self.assertIs(selected, total)
        self.assertEqual(kind, 'total')

    def test_excluded_offer_retains_information_but_has_no_clickout(self):
        excluded = offer('excluded', 'FIXTURE Excluded Shop', 12300,
                         token=TOKEN_WINNER)
        html = build.offer_row(excluded, lowest='excluded', excluded=True)
        self.assertIn('FIXTURE Excluded Shop', html)
        self.assertIn('123 kr', html)
        self.assertIn('Ingen lenke', html)
        self.assertNotIn('/go/', html)
        self.assertNotIn('Laveste pris', html)

    def test_light_design_has_no_automatic_dark_token_override(self):
        self.assertNotIn('prefers-color-scheme: dark', build.STYLE)


if __name__ == '__main__':
    unittest.main()
