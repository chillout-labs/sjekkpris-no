"""Private, network-isolated responsive check of the actual catalogue renderer.

Run with Playwright and locally installed Chromium/Chrome. The output directory
must be a new directory outside the checkout. All product data is synthetic.
"""
import argparse
import functools
import json
import re
import sys
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tests')]
import build
from test_build import offer, TOKEN_WINNER

WIDTHS = (320, 390, 430, 768, 1024, 1366, 1920, 2560, 3440)
PAGES = {'home': '/', 'category': '/kategori/tv/', 'search': '/search/?q=Eksempel',
         'category-index': '/kategori/', 'category-parent': '/kategori/elektronikk/', 'product': '/p/catalogue/fixture-000/', 'empty': '/p/catalogue/fixture-001/'}
IMAGE = 'https://sjekkpris.no/assets/tv-illustration.webp'


class Fixtures:
    def __init__(self):
        self.products, self.comparisons = [], {}
        for i in range(240):
            slug = f'fixture-{i:03}'
            brand = ['Nord', 'Fjord', 'EksempelmerkeMedLangSammenhengendeBetegnelse'][i % 3]
            price = None if i % 11 == 1 else 499000 + i * 1700
            name = f'Eksempel {brand} TV {43 + i % 35} tommer – Modell {i:03}'
            if i % 17 == 2:
                name += ' med ekstra lang modellbetegnelse og tilbehør for sammenligning'
            if i==4: name='Eksempel Fjord TV X-1200'
            if i==5: name='Eksempel Nord TV X-12000'
            group, group_label, leaf, leaf_label = {
                3: ('electronics', 'Elektronikk', 'audio', 'Lyd og hodetelefoner'),
                7: ('home', 'Hjem og kjøkken', 'kitchen', 'Kjøkkenutstyr'),
                9: ('sport', 'Sport og fritid', 'training', 'Treningsutstyr'),
            }.get(i%12, ('electronics','Elektronikk','tv','TV'))
            if leaf!='tv': name=f'Eksempel {brand} {leaf_label} - Modell {i:03}'
            category = {'id': 'fixture-'+leaf, 'display_name': leaf_label, 'active': True,
                        'path': [{'id': 'fixture-'+group, 'display_name': group_label},
                                 {'id': 'fixture-'+leaf, 'display_name': leaf_label}]}
            item = {'namespace': 'catalogue', 'local_slug': slug, 'local_name': name,
                    'local_brand': brand, 'image': None if i % 7 == 1 or leaf!='tv' else {'url': IMAGE},
                    'categories': {'primary': category}, 'offer_count': 3 if price else 0,
                    'lowest_item_price': {'minor': price, 'currency': 'NOK'} if price else None,
                    'lowest_item_price_confirmed_at': None}
            rows = []
            if price:
                status='backorder' if i%6==2 else 'preorder' if i%6==5 else 'in_stock'
                priced = offer('a', 'Eksempelbutikk A', price, availability=status, shipping_state='known_amount',
                               total={'minor': price + 9900, 'currency': 'NOK'}, token=TOKEN_WINNER)
                priced['shipping']['amount'] = {'minor': 9900, 'currency': 'NOK'}
                priced['ranking']['total_price']['ranking_eligible'] = True
                rows = [priced, offer('b', 'Eksempelbutikk B', price + 5000, availability=status),
                        offer('c', 'Eksempelbutikk C', price + 12000, availability='out_of_stock', eligible=False)]
                # Multiple sources can carry the same store. Vary counts without
                # introducing real identifiers or changing the price winner.
                priced['merchant'] = {'id': 'fixture-a'}
                rows[1]['merchant'] = {'id': 'fixture-a' if i % 3 == 0 else 'fixture-b'}
                rows[1]['link'] = dict(priced['link'])
                if i == 0:
                    rows.extend(offer(str(j), f'Eksempelbutikk {j}', price + 15000 + j * 100,
                                      token=TOKEN_WINNER if j != 7 else None) for j in range(4, 10))
                    item['offer_count'] = len(rows)
            self.products.append(item)
            self.comparisons[slug] = {'identity': item, 'offers': rows, 'excluded': [],
                                     'lowest_item_price': 'a' if rows else None,
                                     'lowest_known_total_price': 'a' if rows else None}

    def get(self, path):
        path = path.split('?')[0]
        return {'products': self.products} if path.endswith('/catalogue') else self.comparisons[path.split('/')[-2]]


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def check_facet_return(page, origin, products, width):
    from home_release import home_money, page as layout, render_listing

    # The preview supplies optional attributes. Exercise those controls without
    # inventing any production data or changing the ordinary catalogue build.
    products = [p for p in products if p['categories']['primary']['display_name'] == 'TV']
    choices = [('55', '55 tommer'), ('65', '65 tommer')]
    values = {p['local_slug']: {'size': p['local_name'].split(' tommer')[0].split()[-1]}
              for p in products if ' tommer' in p['local_name']}
    body = render_listing(products, base='/', money=home_money, day=build.day,
                          segment=build.segment, category=True, title='TV',
                          facets=[('size', 'Skjermstørrelse', choices)], facet_values=values)
    html = layout('TV', body, base='/', noindex=True)
    url = origin + '/facet-preview/'
    page.route(url, lambda route: route.fulfill(body=html, content_type='text/html; charset=utf-8'))
    page.goto(url)
    if width < 768:
        page.locator('#filter-open').click()
    for value in ('55', '65'):
        page.locator(f'input[data-facet][value="{value}"]').check()
    if width < 768:
        page.locator('#filter-apply').click()
    cards = page.locator('#search-results li:not([hidden]) a')
    count = cards.count()
    assert 0 < count < 50
    path = cards.first.get_attribute('href')
    cards.first.click()
    page.wait_for_url(origin + path)
    page.go_back()
    assert page.url == url and cards.count() == count
    assert page.locator('input[data-facet]:checked').count() == 2
    chips = page.locator('#active-filters button')
    assert chips.count() == 2
    chips.first.click()
    page.reload()
    assert chips.count() == 1 and 0 < cards.count() < count
    # A fresh entry from a shared URL must not inherit the previous selection.
    page.goto(origin + '/')
    page.goto(url)
    assert chips.count() == 0 and cards.count() == 50
    page.unroute(url)


def wait_for_visible_suggestion(page):
    page.wait_for_function('''() => {
        const field = document.querySelector('#home-query').getBoundingClientRect();
        const list = document.querySelector('#home-suggestions').getBoundingClientRect();
        const active = document.querySelector('[role=option][aria-selected=true]')?.getBoundingClientRect();
        return active && field.top >= 0 && list.bottom <= innerHeight &&
               active.top >= list.top && active.bottom <= list.bottom;
    }''')


def capture(output, executable, enforce, discovery=False, category_discovery=False):
    from playwright.sync_api import expect, sync_playwright
    output.mkdir(parents=True, exist_ok=False)
    site = output / 'site'
    fixtures = Fixtures()
    if category_discovery:
        # A single product may belong to both branches of the same parent and
        # to another root. Repeated memberships must never inflate counts.
        audio = fixtures.products[3]['categories']['primary']
        kitchen = fixtures.products[7]['categories']['primary']
        fixtures.products[0]['categories']['additional'] = [audio, audio, kitchen]
        # Long labels are supplied by the fixture taxonomy, not inferred from names.
        root = {'id': 'fixture-long-root', 'display_name': 'Utstyr til lange turer og vinteraktiviteter i alle årstider og værforhold'}
        leaf = {'id': 'fixture-long-leaf', 'display_name': 'EksempelproduktkategoriMedEtLangtSammenhengendeNavnUtenMellomrom'}
        fixtures.products[5]['categories']['additional'] = [{**leaf, 'path': [root, leaf]}]
        fixtures.products[14]['local_name'] = 'Eksempel Åsøy Ægir Nord TV AB-12/34'
        fixtures.products[15]['local_name'] = 'Eksempel Åsøy Ægir Nord TV AB-12/340'
        variants = ('blå S', 'blå M', 'sort S', 'sort M')
        for number, variant in enumerate(variants, 18):
            fixtures.products[number]['local_name'] = (
                f'Eksempel vindjakke med vanntett membran og justerbar hette {variant} med refleks og lommer'
            )
        for number in (16, 17):
            fixtures.products[number]['local_name'] = (
                'Eksempel trådløse hodetelefoner med aktiv støydemping og lang batteritid '
                f'Modell X-{number:03} med etui og ladekabel i svart'
            )
        for number, repetitions in ((8, 4), (10, 10)):
            fixtures.products[number]['local_name'] = (
                'Eksempel ' + 'LangtModellnavnUtenMellomrom' * repetitions + f' Modell {number:03}'
            )
    # The price winner has no clickout, but a second store is available.
    fixtures.comparisons['fixture-237']['offers'][0]['link'] = {
        'clickout_available': False, 'clickout_url': None
    }
    # Keep the existing search/filter cases intact. Only the last two offers
    # on this product have a shop link, beyond the initial six visible rows.
    late_offers = fixtures.comparisons['fixture-234']
    late_offers['offers'].extend(offer(str(i), f'Eksempelbutikk {i}', 1000000 + i * 100,
                                      token=TOKEN_WINNER) for i in range(4, 10))
    late_offers['identity']['offer_count'] = len(late_offers['offers'])
    for row in late_offers['offers'][:7]:
        row['link'] = {'clickout_available': False, 'clickout_url': None}
    assert build.build(fixtures, site, base='/', noindex=True) == 240
    if enforce:
        # Exercise the private gallery renderer without changing the catalogue fixtures.
        comparison = fixtures.comparisons['fixture-000']
        missing = 'https://sjekkpris.no/assets/fixture-missing.webp'
        gallery = [({'url': missing if i == 2 else IMAGE}, f'Eksempelbilde {i}') for i in range(1, 10)]
        observations = [('01.12.2026', 5490), ('02.12.2026', 5350), ('03.12.2026', 4890),
                        ('04.12.2026', 5100), ('05.12.2026', 5040), ('06.12.2026', 5190),
                        ('07.12.2026', 4990)]
        body = build.product_body(comparison['identity'], comparison, base='/',
                                  presentation={'gallery': gallery, 'history': observations,
                                                'attributes': [('Modell', 'ABX-015678-10'),
                                                               ('Skjermstørrelse', '65 tommer'),
                                                               ('Oppløsning', '3840 × 2160'),
                                                               ('Tilkobling', 'HDMI 2.1'),
                                                               ('Energiklasse', 'A')],
                                                'specs': [('Produktnummer', 'ABX-015678-10'),
                                                          ('Kompatibilitet', 'Vannbeskyttelse og fleksibel tilkobling')],
                                                'variants': [('S', '/p/catalogue/fixture-000/', True),
                                                             ('Ekstra stor', '/p/catalogue/fixture-001/', False),
                                                             ('Mørk blå med ekstra lang passform', '/p/catalogue/fixture-002/', False)]})
        (site/'gallery-test.html').write_text(
            build.page('Privat galleritest', body, base='/', noindex=True), encoding='utf-8')
        # A dense series must remain fully navigable without hundreds of markers.
        history = [(f'Dag {i+1}', 4000 + i) for i in range(365)]
        wide_prices = [('1. september 2026', 12345678), ('2. september 2026', 12345679)]
        body = build.product_body(comparison['identity'], comparison, base='/',
                                  presentation={'history': wide_prices})
        (site/'wide-prices-test.html').write_text(
            build.page('Privat pristest', body, base='/', noindex=True), encoding='utf-8')
        body = build.product_body(comparison['identity'], comparison, base='/',
                                  presentation={'history': history})
        (site/'history-test.html').write_text(
            build.page('Privat historikktest', body, base='/', noindex=True), encoding='utf-8')
    server = ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(QuietHandler, directory=str(site)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    origin = f'http://127.0.0.1:{server.server_port}'
    records, errors, interactions = [], [], []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=executable)
            page = browser.new_page(device_scale_factor=1)
            page.on('pageerror', lambda e: errors.append(str(e)))
            def intercept(route):
                url = route.request.url
                if url.startswith(origin + '/'):
                    route.continue_()
                elif url == IMAGE:
                    route.fulfill(path=str(ROOT / 'tools/design_assets/tv-illustration.webp'), content_type='image/webp')
                else:
                    route.abort()
            page.route('**/*', intercept)
            for width in WIDTHS:
                page.set_viewport_size({'width': width, 'height': 900})
                for name, path in PAGES.items():
                    response = page.goto(origin + path, wait_until='load')
                    assert response and response.ok, (width, name, response.status if response else None)
                    page.evaluate('document.fonts.ready')
                    page.locator('main').wait_for()
                    decline = page.get_by_role('button', name='Avvis analyse')
                    if decline.is_visible():
                        decline.click()
                    def decode_visible():
                        result=page.evaluate('''async () => {
                            const images=Array.from(document.images).filter(img=>{
                              const r=img.getBoundingClientRect();return r.width>0&&r.height>0&&r.bottom>0&&r.top<innerHeight;
                            });
                            await Promise.all(images.map(img=>img.decode()));
                            return images.length;
                        }''')
                        return result
                    decoded=decode_visible()
                    metrics = page.evaluate('''() => {
                        const grid = document.querySelector('.sp-listing .sp-product-grid, .sp-catalogue>.sp-product-grid');
                        const card = grid?.querySelector('li:not([hidden])');
                        const main = document.querySelector('main');
                        return {overflow: document.documentElement.scrollWidth - innerWidth,
                            shell: Math.round(main.getBoundingClientRect().width),
                            columns: grid ? getComputedStyle(grid).gridTemplateColumns.split(' ').length : null,
                            cardWidth: card ? Math.round(card.getBoundingClientRect().width) : null,
                            navigationMs: Math.round(performance.getEntriesByType('navigation')[0].duration),
                            heading: document.querySelectorAll('h1').length,
                            visibleCards: grid ? grid.querySelectorAll('li:not([hidden])').length : null,
                            cardHeight: card ? Math.round(card.getBoundingClientRect().height) : null,
                            noindex: document.querySelector('meta[name=robots]')?.content === 'noindex'};
                    }''')
                    records.append({'width': width, 'page': name, 'visibleImagesDecoded':decoded, **metrics})
                    assert metrics['heading'] == 1 and metrics['noindex'], (width, name, metrics)
                    if enforce:
                        assert metrics['overflow'] <= 0, (width, name, metrics)
                        if name in ('category', 'search', 'home', 'category-parent'):
                            assert metrics['columns'] >= (2 if width < 768 else 3 if width >= 1024 else 2), (width, name, metrics)
                            if width >= 1366:
                                assert metrics['columns'] >= {1366:4, 1920:5, 2560:7, 3440:8}[width], (width, name, metrics)
                            assert metrics['cardWidth'] >= (125 if width < 768 else 175), (width, name, metrics)
                    if width in (390, 1366, 3440) and name in ('home', 'category', 'category-index', 'category-parent', 'search', 'product'):
                        page.screenshot(path=str(output / f'{name}-{width}.png'), animations='disabled')
                        if name=='home':
                            page.locator('#products').evaluate("(e)=>e.scrollIntoView({block:'start'})")
                            decode_visible()
                            page.screenshot(path=str(output / f'home-cards-{width}.png'), animations='disabled')
                            page.evaluate('scrollTo(0,0)')
                    if discovery and name == 'home' and width == 390:
                        field = page.locator('#home-query')
                        field.fill('Eksempel')
                        page.locator('#home-suggestions li').first.wait_for()
                        field.press('Escape')
                        field.press('ArrowUp')
                        for w, h in ((568, 320), (844, 390)):
                            page.set_viewport_size({'width': w, 'height': h})
                            wait_for_visible_suggestion(page)
                            interactions.append({'width': w, 'height': h, 'page': name, 'short_suggestions': 'pass'})
                        field.press('Escape')
                        page.set_viewport_size({'width': width, 'height': 900})
                    if discovery and name == 'home' and width == 390:
                        index_url = origin + '/search-index.json'
                        for scenario in ('change','clear','escape','blur'):
                            pending = []
                            page.route(index_url, lambda route: pending.append(route))
                            page.goto(origin + path)
                            field = page.locator('#home-query')
                            with page.expect_request(index_url):
                                field.fill('Eksempel')
                            field.fill('Modell 003')
                            if scenario == 'clear':
                                field.fill('')
                            elif scenario == 'escape':
                                field.press('Escape')
                            elif scenario == 'blur':
                                field.press('Tab')
                            assert len(pending) == 1
                            with page.expect_request_finished(lambda request: request.url == index_url):
                                pending[0].fulfill(path=str(site / 'search-index.json'))
                            page.unroute(index_url)
                            options = page.locator('#home-suggestions li')
                            if scenario == 'change':
                                options.first.wait_for()
                                assert options.count() == 1 and 'Modell 003' in options.first.inner_text()
                            else:
                                assert options.count() == 0 and field.get_attribute('aria-expanded') == 'false'
                            assert field.get_attribute('aria-busy') is None
                        page.goto(origin + path)
                        interactions.append({'width':width,'page':name,'delayed_suggestion_index':'pass'})
                    if discovery and name in ('home','search') and width == 390:
                        field = page.locator('#home-query')
                        field.fill('Eksempel')
                        page.locator('#home-suggestions li').first.wait_for()
                        field.select_text()
                        original_url = page.url
                        session = page.context.new_cdp_session(page)
                        session.send('Input.imeSetComposition', {'text':'Modell 003','selectionStart':10,'selectionEnd':10})
                        assert field.input_value() == 'Modell 003'
                        assert page.url == original_url and field.get_attribute('aria-expanded') == 'false'
                        assert page.locator('#home-suggestions li').count() == 0
                        session.send('Input.insertText', {'text':'Modell 003'})
                        session.detach()
                        page.locator('#home-suggestions li').first.wait_for()
                        assert page.locator('#home-suggestions li').count() == 1
                        if name == 'search':
                            assert page.locator('#search-results li:not([hidden])').count() == 1
                            assert 'q=Modell+003' in page.url
                            page.go_back()
                            assert page.url == original_url and field.input_value() == 'Eksempel'
                        page.goto(origin + path)
                        interactions.append({'width':width,'page':name,'composed_query':'pass'})
                    if discovery and name == 'home' and width == 390:
                        field = page.locator('#home-query')
                        field.fill('Modell 003')
                        page.locator('#home-suggestions li').first.wait_for()
                        field.press('ArrowDown')
                        field.press('Enter')
                        page.wait_for_url(origin + '/p/catalogue/fixture-003/')
                        page.go_back()
                        page.locator('#home-option-0[aria-selected=true]').wait_for()
                        field.press('Escape')
                        assert field.input_value() == 'Modell 003' and field.get_attribute('aria-expanded') == 'false'
                        other = page.locator('.sp-product-card>a').first
                        other_path = other.get_attribute('href')
                        assert other_path != '/p/catalogue/fixture-003/'
                        other.click()
                        page.wait_for_url(origin + other_path)
                        page.go_back()
                        assert field.get_attribute('aria-expanded') == 'false'
                        assert field.get_attribute('aria-activedescendant') is None
                        assert page.evaluate('!history.state?.suggestion')
                        interactions.append({'width':width,'page':name,'dismissed_suggestion':'pass'})
                    if discovery and name == 'search' and width == 390:
                        field = page.locator('#home-query')
                        field.focus()
                        field.press('ArrowUp')
                        assert page.locator('#home-suggestions li').last.get_attribute('aria-selected') == 'true'
                        for w, h in ((568,320), (844,390), (320,240), (390,900)):
                            page.set_viewport_size({'width':w,'height':h})
                            wait_for_visible_suggestion(page)
                        page.evaluate('window.scrollBy(0,500)')
                        page.keyboard.press('ArrowUp')
                        wait_for_visible_suggestion(page)
                        field.press('Escape')
                        interactions.append({'width':width,'page':name,'suggestion_resize':'pass'})
                        page.goto(origin + '/search/?q=Modell+003&stock=1&sort=price')
                        field.focus()
                        field.press('ArrowDown')
                        field.press('Enter')
                        page.wait_for_url(origin + '/p/catalogue/fixture-003/')
                        page.go_back()
                        page.locator('#home-option-0[aria-selected=true]').wait_for()
                        field.select_text()
                        field.press('Backspace')
                        assert field.input_value() == '' and field.get_attribute('aria-expanded') == 'false'
                        assert field.get_attribute('aria-activedescendant') is None
                        assert page.locator('#home-suggestions li').count() == 0
                        assert page.locator('#listing-stock').is_checked()
                        assert page.locator('#listing-sort').input_value() == 'price'
                        field.fill('Modell 004')
                        field.press('Escape')
                        page.go_back()
                        assert field.input_value() == 'Modell 003'
                        assert page.locator('#search-results li:not([hidden])').count() == 1
                        page.goto(origin + path)
                        interactions.append({'width':width,'page':name,'clear_search_history':'pass'})
                    if category_discovery and name in ('home','search') and width == 320:
                        page.set_viewport_size({'width':320,'height':240})
                        field = page.locator('#home-query')
                        field.fill('vindjakke')
                        options = page.locator('#home-suggestions li')
                        expect(options).to_have_count(4)
                        shown = set()
                        for _ in variants:
                            field.press('ArrowDown')
                            active = page.locator('#home-suggestions li[aria-selected=true]')
                            detail = active.locator('[data-name-ending]')
                            expect(detail).to_be_in_viewport(ratio=1)
                            variant = detail.get_attribute('data-name-ending')
                            expect(active).to_have_accessible_name(re.compile(re.escape(variant)))
                            shown.add(variant)
                        assert shown == set(variants)
                        field.press('Escape')
                        interactions.append({'width':width,'page':name,'variant_suggestions':'pass'})
                        for variant in variants:
                            field.fill(variant)
                            # A one-letter size may also match inside other words.
                            # The exact phrase must be first and visibly identifiable.
                            expect(options.first).to_have_accessible_name(re.compile(re.escape(variant)))
                            field.press('ArrowDown')
                            active = page.locator('#home-suggestions li[aria-selected=true]')
                            expect(active.locator('[data-name-ending]')).to_have_attribute('data-name-ending', variant)
                            field.press('Escape')
                        interactions.append({'width':width,'page':name,'variant_exact':'pass'})
                        field.fill('hodetelefoner med aktiv støydemping')
                        options = page.locator('#home-suggestions li')
                        expect(options).to_have_count(2)
                        for number in (16, 17):
                            field.press('ArrowDown')
                            active = page.locator('#home-suggestions li[aria-selected=true]')
                            expect(active).to_have_accessible_name(re.compile(re.escape(fixtures.products[number]['local_name'])))
                            detail = active.locator('[data-name-ending]')
                            expect(detail).to_have_attribute('data-name-ending', f'Modell X-{number:03}')
                            expect(detail).to_be_in_viewport(ratio=1)
                        field.press('Escape')
                        interactions.append({'width':width,'page':name,'model_middle':'pass'})
                        for query in ('X-017', 'X017'):
                            field.fill(query)
                            expect(options).to_have_count(1)
                            field.press('ArrowDown')
                            active = page.locator('#home-suggestions li[aria-selected=true]')
                            expect(active.locator('[data-name-ending]')).to_have_attribute('data-name-ending', 'Modell X-017')
                            field.press('Escape')
                        interactions.append({'width':width,'page':name,'model_single':'pass'})
                        field.fill('LangtModellnavn')
                        options = page.locator('#home-suggestions li')
                        expect(options).to_have_count(2)
                        for number in (8, 10):
                            field.press('ArrowDown')
                            active = page.locator('#home-suggestions li[aria-selected=true]')
                            expect(active).to_have_accessible_name(re.compile(re.escape(fixtures.products[number]['local_name'])))
                            ending = active.locator('[data-name-ending]')
                            expect(ending).to_have_attribute('data-name-ending', re.compile(f'Modell {number:03}$'))
                            expect(ending).to_be_in_viewport(ratio=1)
                            assert ending.evaluate('el => el.getBoundingClientRect().bottom <= el.closest("ul").getBoundingClientRect().bottom')
                        field.press('Escape')
                        interactions.append({'width':width,'page':name,'model_ending':'pass'})
                        for number in (8, 10):
                            query = f'Modell {number:03}'
                            field = page.locator('#home-query')
                            field.fill(query)
                            page.locator('#home-suggestions li').first.wait_for()
                            field.press('ArrowDown')
                            field.press('Enter')
                            page.wait_for_url(origin + f'/p/catalogue/fixture-{number:03}/')
                            page.go_back()
                            active = page.locator('#home-suggestions li[aria-selected=true]')
                            active.wait_for()
                            assert field.input_value() == query and field.evaluate('el=>el===document.activeElement')
                            label = active.locator('.sp-suggestion-copy > span')
                            expect(label).to_have_text(fixtures.products[number]['local_name'])
                            expect(label).to_have_attribute('title', fixtures.products[number]['local_name'])
                            expect(active.locator('[data-name-ending]')).to_have_attribute('data-name-ending', query)
                            assert label.evaluate('el => el.clientHeight <= 2 * parseFloat(getComputedStyle(el).lineHeight) + 1')
                            assert active.evaluate('''el => {
                                const row = el.getBoundingClientRect(), panel = el.parentElement.getBoundingClientRect();
                                return row.top >= panel.top && row.bottom <= panel.bottom;
                            }''')
                            assert active.evaluate('''el=>{
                                const row=el.getBoundingClientRect(), panel=el.parentElement.getBoundingClientRect();
                                return panel.bottom<=innerHeight && row.top>=panel.top &&
                                       (row.height>panel.height ? row.top<=panel.top+8 : row.bottom<=panel.bottom);
                            }''')
                            field.press('Escape')
                        page.set_viewport_size({'width':width,'height':900})
                        page.goto(origin + path)
                        interactions.append({'width':width,'page':name,'long_suggestion_return':'pass'})
                        if name == 'home':
                            page.set_viewport_size({'width':320,'height':240})
                            field.fill('Modell 010')
                            field.press('ArrowDown')
                            expect(page.locator('#home-suggestions [aria-selected=true] strong')).to_be_visible()
                            field.fill('ingenprodukt823klm')
                            feedback = page.locator('#home-search-status')
                            expect(feedback).to_contain_text('Ingen produktforslag')
                            expect(feedback).to_be_in_viewport(ratio=1)
                            expect(field).to_be_in_viewport(ratio=1)
                            expect(field).to_be_focused()
                            expect(field).to_have_attribute('aria-expanded', 'false')
                            field.press('Escape')
                            expect(feedback).to_be_empty()
                            expect(field).to_have_value('ingenprodukt823klm')
                            page.set_viewport_size({'width':width,'height':900})
                            page.goto(origin + path)
                            interactions.append({'width':width,'page':name,'empty_suggestion_feedback':'pass'})
                    if category_discovery and name == 'search' and width in (320, 768, 1366, 3440):
                        query = fixtures.products[10]['local_name']
                        field = page.locator('#home-query')
                        field.fill(query)
                        field.press('Escape')
                        status = page.locator('#result-status')
                        expect(status).to_have_text('1 produkt for «' + query + '»')
                        expect(status).to_have_attribute('title', query)
                        assert status.evaluate('''el => {
                            const line = parseFloat(getComputedStyle(el).lineHeight);
                            return el.clientHeight <= 2 * line + 1 && el.scrollWidth <= el.clientWidth;
                        }''')
                        assert field.input_value() == query
                        page.goto(origin + path)
                        interactions.append({'width':width,'page':name,'long_result_status':'pass'})
                    if category_discovery and name in ('home','search') and width == 390:
                        field = page.locator('#home-query')
                        for query in ('Åsøy AB1234','A\u030asøy AB-12/34','Ægir AB‑12/34','Åsøy AB.12.34'):
                            field.fill(query)
                            options = page.locator('#home-suggestions .sp-suggestion-copy span')
                            options.first.wait_for()
                            assert options.all_text_contents() == ['Eksempel Åsøy Ægir Nord TV AB-12/34']
                            assert options.first.evaluate('''el=>{
                                const panel=el.closest('.sp-suggestions');
                                return getComputedStyle(el).color !== getComputedStyle(panel).backgroundColor;
                            }''')
                            if name == 'search':
                                rows = page.locator('#search-results li:not([hidden])')
                                assert rows.count() == 1 and rows.first.get_attribute('data-name') == options.first.inner_text()
                            field.press('Escape')
                        page.goto(origin + path)
                        interactions.append({'width':width,'page':name,'nordic_model_search':'pass'})
                    if discovery and name in ('category','search'):
                        assert metrics['visibleCards']==50, (width,name,metrics)
                        if width in (390,1366,3440):
                            page.locator('#listing-more').click()
                            assert page.locator('#search-results li:not([hidden])').count()==100
                            links = page.locator('#search-results li:not([hidden]) a')
                            assert links.nth(50).evaluate('(e)=>e===document.activeElement')
                            listing_url = page.url
                            product_path = links.nth(50).get_attribute('href')
                            # Return to a card that was only partly visible before navigation.
                            links.nth(50).evaluate('link=>scrollBy(0,link.getBoundingClientRect().top-innerHeight+25)')
                            page.keyboard.press('Enter')
                            page.wait_for_url(origin + product_path)
                            page.go_back()
                            assert page.url == listing_url
                            assert links.count() == 100
                            page.wait_for_function('href => document.activeElement.getAttribute("href") === href',
                                                   arg=product_path)
                            assert links.nth(50).evaluate('''link => {
                                const box = link.getBoundingClientRect();
                                return box.top >= 0 && box.bottom <= innerHeight;
                            }''')
                            interactions.append({'width':width,'page':name,'product_return':'pass'})
                            if name == 'search':
                                field = page.locator('#home-query')
                                field.focus()
                                field.press('Escape')
                                field.press('Enter')
                                assert page.url == listing_url and links.count() == 100
                                page.reload()
                                assert links.count() == 100
                                interactions.append({'width':width,'page':name,'repeat_search':'pass'})
                            if width < 768: page.locator('#filter-open').click()
                            page.locator('#listing-stock').check()
                            if width < 768: page.locator('#filter-apply').click()
                            assert page.locator('#search-results li:not([hidden])[data-in-stock=false]').count()==0
                            assert page.locator('#search-results li:not([hidden])').count()>0
                            interactions.append({'width':width,'page':name,'load_more_and_stock':'pass'})
                            if width < 768:
                                page.locator('#filter-open').click()
                            page.locator('#listing-compare').check()
                            if width < 768:
                                page.locator('#filter-apply').click()
                            cards = page.locator('#search-results li:not([hidden])')
                            assert cards.count() > 0
                            assert cards.evaluate_all('rows => rows.every(r => r.dataset.inStock === "true" && Number(r.dataset.storeCount) > 1)')
                            page.reload()
                            assert page.locator('#listing-compare').is_checked()
                            assert page.locator('#listing-stock').is_checked()
                            page.locator('#active-filters').get_by_role('button',name='Fjern filter: Flere butikker').click()
                            assert not page.locator('#listing-compare').is_checked()
                            assert page.locator('#listing-stock').is_checked()
                            interactions.append({'width':width,'page':name,'multiple_stores_and_stock':'pass'})
                            if name=='search':
                                page.locator('#active-filters').get_by_role('button',name='Fjern filter: På lager').click()
                                page.locator('#home-query').fill('X1200')
                                assert page.locator('#search-results li:not([hidden])').first.get_attribute('data-name').endswith('X-1200')
                                # Check full result and autocomplete share exact model priority.
                                page.locator('#home-query').focus()
                                page.locator('#home-suggestions li').first.wait_for()
                                assert 'X-1200\n' in page.locator('#home-suggestions li').first.inner_text() or page.locator('#home-suggestions li').first.inner_text().endswith('X-1200')
                                page.locator('#home-query').press('ArrowDown')
                                assert page.locator('#home-query').get_attribute('aria-activedescendant')=='home-option-0'
                                page.locator('#home-query').press('Escape')
                                field = page.locator('#home-query')
                                assert field.get_attribute('aria-expanded') == 'false'
                                field.press('ArrowDown')
                                assert field.get_attribute('aria-activedescendant') == 'home-option-0'
                                field.press('Escape')
                                field.press('ArrowUp')
                                last = page.locator('#home-suggestions li').last
                                assert last.get_attribute('aria-selected') == 'true'
                                assert field.get_attribute('aria-activedescendant') == last.get_attribute('id')
                                field.press('Tab')
                                assert field.get_attribute('aria-expanded') == 'false'
                                assert page.locator('#home-search-form button').evaluate('el=>el===document.activeElement')
                                interactions.append({'width':width,'page':name,'reopen_suggestions':'pass'})
                                field.focus()
                                field.press('ArrowDown')
                                listing_url = page.url
                                product_path = page.locator('#search-results li:not([hidden]) a').first.get_attribute('href')
                                field.press('Enter')
                                page.wait_for_url(origin + product_path)
                                page.go_back()
                                assert page.url == listing_url and field.input_value() == 'X1200'
                                page.locator('#home-option-0[aria-selected=true]').wait_for()
                                assert field.evaluate('el=>el===document.activeElement')
                                assert field.get_attribute('aria-activedescendant') == 'home-option-0'
                                field.press('Escape')
                                interactions.append({'width':width,'page':name,'suggestion_return':'pass'})
                                field.fill('TV Eksempel Nord')
                                assert page.locator('#search-results li:not([hidden])').count()>0
                                field.fill('x' * 160)
                                assert page.locator('#listing-empty').is_visible()
                                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                                page.locator('#listing-edit-search').click()
                                assert field.evaluate('el => el === document.activeElement && el.selectionStart === 0 && el.selectionEnd === el.value.length')
                                page.keyboard.type('X1200')
                                assert field.input_value() == 'X1200'
                                assert page.locator('#search-results li:not([hidden])').first.get_attribute('data-name').endswith('X-1200')
                                interactions.append({'width':width,'page':name,'empty_search_recovery':'pass'})
                                field.fill('Eksempel')
                                for query, model in [('Fjord X1200','X-1200'),('Nord X12000','X-12000')]:
                                    field.fill(query)
                                    cards = page.locator('#search-results li:not([hidden])')
                                    assert cards.count() == 1 and cards.first.get_attribute('data-name').endswith(model)
                                    assert page.locator('#home-suggestions .sp-suggestion-copy span').inner_text() == cards.first.get_attribute('data-name')
                                    field.press('Escape')
                                field.fill('Eksempel')
                                field.press('Escape')
                                interactions.append({'width':width,'page':name,'exact_model_multiword_autocomplete_empty':'pass'})
                    if category_discovery and name == 'search':
                        links = page.get_by_role('navigation', name='Kategorier', exact=True).get_by_role('link')
                        links.first.focus()
                        page.keyboard.press('End')
                        assert links.last.evaluate('''link => {
                            const rect = link.getBoundingClientRect();
                            return link === document.activeElement && rect.left >= 0 && rect.right <= innerWidth &&
                                   rect.height >= 44 && getComputedStyle(link).outlineStyle !== 'none';
                        }''')
                        page.keyboard.press('ArrowLeft')
                        assert links.nth(links.count()-2).evaluate('link=>link===document.activeElement')
                        page.keyboard.press('Home')
                        assert links.first.evaluate('link=>link===document.activeElement')
                        page.keyboard.press('ArrowRight')
                        assert links.nth(1).evaluate('link=>link===document.activeElement')
                        page.keyboard.press('Tab')
                        assert links.nth(2).evaluate('link=>link===document.activeElement')
                        interactions.append({'width':width,'page':name,'category_keyboard':'pass'})
                        page.keyboard.press('End')
                        root_href = links.last.get_attribute('href')
                        page.keyboard.press('Enter')
                        page.wait_for_url(origin + root_href)
                        active = page.locator('.sp-category-nav [aria-current]')
                        assert active.count() == 1 and active.get_attribute('aria-current') == 'page'
                        assert active.get_attribute('href') == root_href
                        assert active.evaluate('el=>el.getBoundingClientRect().left>=0 && el.getBoundingClientRect().right<=innerWidth')
                        leaf_link = page.get_by_role('navigation', name='Underkategorier').get_by_role('link').first
                        leaf_link.click()
                        assert page.locator('h1').inner_text() == leaf['display_name']
                        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                        assert page.locator('.sp-breadcrumb').evaluate('el=>el.scrollWidth <= el.clientWidth')
                        assert active.count() == 1 and active.get_attribute('aria-current') == 'location'
                        assert active.get_attribute('href') == root_href
                        page.go_back()
                        page.go_back()
                        page.wait_for_function('document.activeElement === document.querySelector(".sp-category-nav a:last-child")')
                        assert active.count() == 0
                        assert links.last.evaluate('el=>el.getBoundingClientRect().left>=0 && el.getBoundingClientRect().right<=innerWidth')
                        page.goto(origin + '/kategori/')
                        assert active.count() == 1 and active.get_attribute('aria-current') == 'page'
                        assert active.get_attribute('href') == '/kategori/'
                        interactions.append({'width':width,'page':name,'active_category':'pass'})
                        assert page.locator('.sp-category-tree a').evaluate_all('links=>links.every(a=>a.scrollWidth<=a.clientWidth)')
                        tree_link = page.locator('.sp-category-tree a[href="/kategori/elektronikk/"]')
                        tree_link.press('Enter')
                        page.wait_for_url(origin + '/kategori/elektronikk/')
                        page.go_back()
                        expect(tree_link).to_be_focused()
                        interactions.append({'width':width,'page':'category','tree_return':'pass'})
                        tree = page.locator('.sp-category-tree')
                        tree.locator('a, small').evaluate_all("els => els.forEach(el => el.style.fontSize='200%')")
                        assert tree.locator('a').evaluate_all('''links => links.every(link =>
                            link.scrollWidth <= link.clientWidth &&
                            Array.from(link.children).every(el => el.scrollWidth <= el.clientWidth)
                        )''')
                        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                        interactions.append({'width':width,'page':name,'tree_large_text':'pass'})
                        page.goto(origin + path)
                        interactions.append({'width':width,'page':name,'long_category_labels':'pass'})
                    if category_discovery and name=='category-parent':
                        children = page.get_by_role('navigation',name='Underkategorier').get_by_role('link')
                        assert children.count() == 2
                        if width in (390, 1366, 3440):
                            page.goto(origin + '/kategori/elektronikk/?brand=Nord&min=4990&max=4990&stock=1&sort=price')
                            assert children.locator('span:last-child').all_text_contents() == ['1 produkt', '1 produkt']
                            assert 'brand=Nord' in children.first.get_attribute('href')
                            children.first.click()
                            assert page.locator('#search-results li:not([hidden])').count() == 1
                            assert page.locator('#listing-brand').input_value() == 'Nord'
                            assert page.locator('#listing-stock').is_checked()
                            assert page.locator('#listing-sort').input_value() == 'price'
                            ancestor = page.get_by_role('navigation', name='Brødsmulesti').get_by_role('link', name='Elektronikk')
                            assert 'brand=Nord' in ancestor.get_attribute('href')
                            assert ancestor.evaluate('''el => {
                                const box = el.getBoundingClientRect();
                                return box.width >= 44 && box.height >= 44 && box.right <= innerWidth;
                            }''')
                            expect(ancestor).to_have_accessible_name('Elektronikk')
                            ancestor.click()
                            assert page.locator('#search-results li:not([hidden])').count() == 1
                            assert page.locator('#active-filters button').count() == 4
                            page.go_back()
                            expect(ancestor).to_be_focused()
                            page.go_back()
                            expect(children.first).to_be_focused()
                            assert page.locator('#listing-brand').input_value() == 'Nord'
                            assert page.locator('#listing-stock').is_checked()
                            assert page.locator('#listing-sort').input_value() == 'price'
                            assert page.locator('#active-filters button').count() == 4
                            interactions.append({'width':width,'page':name,'filtered_child_return':'pass'})
                            page.locator('#active-filters').get_by_role('button', name='Fjern filter: Til 4990 kr').click()
                            assert 'max=' not in children.first.get_attribute('href')
                            assert children.first.locator('span').last.inner_text() != '1 produkt'
                            page.goto(origin + '/kategori/elektronikk/?min=99999')
                            assert children.first.locator('span').last.inner_text() == '0 treff · vis alle'
                            assert '?' not in children.first.get_attribute('href')
                            assert children.first.get_attribute('data-show-all') is not None
                            children.first.click()
                            assert page.locator('#search-results li:not([hidden])').count() > 0
                            assert page.locator('#listing-min').input_value() == ''
                            page.go_back()
                            expect(children.first).to_be_focused()
                            assert page.locator('#listing-min').input_value() == '99999'
                            assert page.locator('#search-results li:not([hidden])').count() == 0
                            assert children.first.locator('span').last.inner_text() == '0 treff · vis alle'
                            page.locator('#active-filters button').first.click()
                            assert children.first.get_attribute('data-show-all') is None
                            assert page.locator('#search-results li:not([hidden])').count() > 0
                            interactions.append({'width':width,'page':name,'empty_child_return':'pass'})
                            group = page.locator('.sp-subcategory-group .sp-category-chips')
                            group.evaluate("el => el.style.fontSize='200%'")
                            assert children.evaluate_all('''links => links.every(link =>
                                link.scrollWidth <= link.clientWidth &&
                                Array.from(link.children).every(el => el.scrollWidth <= el.clientWidth)
                            )''')
                            if width < 768:
                                assert children.first.evaluate('el => el.offsetWidth === el.parentElement.clientWidth')
                            group.evaluate("el => el.style.removeProperty('font-size')")
                            interactions.append({'width':width,'page':name,'large_child_text':'pass'})
                            interactions.append({'width':width,'page':name,'filtered_children':'pass'})
                    if category_discovery and name=='category':
                        sibling = page.get_by_role('navigation', name='Se også i Elektronikk').get_by_role('link')
                        assert sibling.count() == 1
                        if width in (390, 1366, 3440):
                            page.goto(origin + '/kategori/tv/?brand=Nord&min=4990&max=4990&stock=1&sort=price')
                            assert 'brand=Nord' in sibling.get_attribute('href')
                            assert sibling.locator('span').last.inner_text().endswith(' totalt')
                            sibling.click()
                            assert page.locator('#search-results li:not([hidden])').count() == 1
                            assert page.locator('#listing-brand').input_value() == 'Nord'
                            assert page.locator('#listing-stock').is_checked()
                            assert page.locator('#listing-sort').input_value() == 'price'
                            page.go_back()
                            expect(sibling).to_be_focused()
                            assert page.locator('#active-filters button').count() == 4
                            interactions.append({'width':width,'page':name,'filtered_sibling_return':'pass'})
                            page.locator('#active-filters').get_by_role('button', name='Fjern filter: Til 4990 kr').click()
                            assert 'max=' not in sibling.get_attribute('href')
                            page.locator('#active-filters').get_by_role('button', name='Fjern filter: Nord').click()
                            assert 'brand=' not in sibling.get_attribute('href')
                            page.goto(origin + '/kategori/tv/?brand=Fjord&min=5000')
                            assert sibling.locator('span').last.inner_text() == '0 treff · vis alle'
                            assert '?' not in sibling.get_attribute('href')
                            assert sibling.get_attribute('data-show-all') is not None
                            sibling.click()
                            assert page.locator('#search-results li:not([hidden])').count() > 0
                            page.go_back()
                            expect(sibling).to_be_focused()
                            assert page.locator('#listing-brand').input_value() == 'Fjord'
                            interactions.append({'width':width,'page':name,'filtered_siblings':'pass'})
                    if category_discovery and name=='search' and width in (390,1366,3440):
                        field=page.locator('#home-query')
                        field.fill('Eksempel')
                        field.press('Escape')
                        if width<768: page.locator('#filter-open').click()
                        page.locator('#listing-category').select_option('tv')
                        assert '180' in page.locator('#result-status').inner_text()
                        assert page.locator('#listing-brand option').first.text_content() == 'Alle merker (180)'
                        assert page.locator('#listing-category option').first.text_content() == 'Alle kategorier (240)'
                        assert page.locator('#listing-brand option[value="Nord"]').inner_text().endswith(')')
                        if width<768:
                            page.screenshot(path=str(output/f'filters-{width}.png'),animations='disabled')
                            page.locator('#filter-apply').click()
                        assert page.locator('#search-results li:not([hidden])').evaluate_all("(els)=>els.every(el=>el.dataset.categorySlugs.split(' ').includes('tv'))")
                        page.locator('#active-filters').get_by_role('button',name='Fjern filter: Elektronikk › TV').click()
                        field.fill('TV under 5 000 kr')
                        assert page.locator('#search-results li:not([hidden])').count()==1
                        assert 'fixture-000' in page.locator('#search-results li:not([hidden]) a').first.get_attribute('href')
                        assert page.locator('#search-criteria').is_visible()
                        page.locator('#home-suggestions li').first.wait_for()
                        assert page.locator('#home-suggestions li').count()==1
                        field.press('Escape')
                        page.screenshot(path=str(output/f'price-search-{width}.png'),animations='disabled')
                        field.fill('TV under 4 990 kr')
                        assert page.locator('#listing-empty').is_visible()
                        field.fill('TV maks 4 990 kr')
                        assert page.locator('#search-results li:not([hidden])').count()==1
                        field.press('Escape')
                        page.locator('#search-criteria').get_by_role('button').click()
                        assert field.input_value()=='TV'
                        assert page.locator('#search-results li:not([hidden])').count()>1
                        field.fill('Eksempel')
                        field.press('Escape')
                        interactions.append({'width':width,'page':name,'taxonomy_counts_price_clause':'pass'})
                        if width < 768:
                            page.locator('#filter-open').click()
                        page.locator('#listing-category').select_option('tv')
                        page.locator('#listing-brand').select_option('Nord')
                        page.locator('#listing-stock').check()
                        if width < 768:
                            page.locator('#filter-apply').click()
                        field.fill('Eksempel TV')
                        field.focus()
                        suggestions = page.locator('#home-suggestions li')
                        suggestions.first.wait_for()
                        cards = page.locator('#search-results li:not([hidden])')
                        expected = cards.evaluate_all('rows => rows.slice(0,8).map(row => row.dataset.name)')
                        assert len(expected) == 8
                        assert suggestions.locator('.sp-suggestion-copy span').all_text_contents() == expected
                        field.press('Escape')
                        page.reload()
                        assert field.input_value() == 'Eksempel TV'
                        assert page.locator('#listing-brand').input_value() == 'Nord'
                        assert page.locator('#listing-category').input_value() == 'tv'
                        assert page.locator('#listing-stock').is_checked()
                        assert cards.evaluate_all('rows => rows.slice(0,8).map(row => row.dataset.name)') == expected
                        field.fill('X1200')
                        assert cards.count() == suggestions.count() == 0
                        field.press('Escape')
                        page.locator('#listing-clear-filters').click()
                        assert cards.first.get_attribute('data-name').endswith('X-1200')
                        field.press('Enter')
                        field.fill('TV under 4 990,01 kr')
                        assert cards.count() == 1
                        field.fill('TV under 4 990,00 kr')
                        assert cards.count() == 0
                        field.fill('TV maks 4 990,00 kr')
                        assert cards.count() == 1
                        field.press('Escape')
                        field.press('Enter')
                        page.go_back()
                        assert field.input_value() == 'X1200'
                        page.go_forward()
                        assert field.input_value() == 'TV maks 4 990,00 kr'
                        interactions.append({'width':width,'page':name,'filtered_suggestions_price_history':'pass'})
                        field.fill('Eksempel')
                        field.press('Escape')
                        if width < 768:
                            page.locator('#filter-open').click()
                        minimum = page.locator('#listing-min')
                        maximum = page.locator('#listing-max')
                        minimum.fill('7000')
                        maximum.fill('5000')
                        if width < 768:
                            page.locator('#filter-apply').click()
                            assert page.locator('#filter-dialog').evaluate('dialog=>dialog.open')
                            assert maximum.evaluate('el=>el===document.activeElement')
                            maximum.press('Escape')
                        page.locator('#listing-edit-price').click()
                        assert maximum.evaluate('el=>el===document.activeElement')
                        maximum.fill('8000')
                        assert minimum.get_attribute('aria-invalid') == maximum.get_attribute('aria-invalid') == 'false'
                        if width < 768:
                            page.locator('#filter-apply').click()
                        assert field.input_value() == 'Eksempel' and cards.count() > 0
                        assert cards.evaluate_all('rows=>rows.every(row=>Number(row.dataset.price)>=700000 && Number(row.dataset.price)<=800000)')
                        interactions.append({'width':width,'page':name,'repair_price_range':'pass'})
                        area = '#active-filters'
                        if width < 768:
                            page.locator('#filter-open').click()
                            area = '#mobile-active-filters'
                        chips = page.locator(area + ' button')
                        assert chips.count() == 2
                        chips.first.focus()
                        page.keyboard.press('Enter')
                        assert chips.count() == 1
                        assert chips.first.evaluate('el=>el===document.activeElement')
                        page.keyboard.press('Space')
                        assert chips.count() == 0
                        assert minimum.input_value() == maximum.input_value() == ''
                        if width < 768:
                            page.keyboard.press('Escape')
                            assert page.locator('#filter-open').evaluate('el=>el===document.activeElement')
                        else:
                            assert page.locator('#listing-sort').evaluate('el=>el===document.activeElement')
                        assert field.input_value() == 'Eksempel'
                        interactions.append({'width':width,'page':name,'filter_chip_keyboard':'pass'})
                        page.goto(origin + '/search/?q=Eksempel&min=4%20990%2C01&max=5041%2C00&sort=price')
                        assert cards.evaluate_all('rows=>rows.map(row=>row.dataset.price)') == ['502400', '504100']
                        page.reload()
                        assert cards.count() == 2
                        field.fill('Nord')
                        field.press('Escape')
                        field.press('Enter')
                        page.go_back()
                        assert field.input_value() == 'Eksempel' and cards.count() == 2
                        page.go_forward()
                        assert field.input_value() == 'Nord' and cards.count() == 1
                        interactions.append({'width':width,'page':name,'shared_decimal_links':'pass'})
                        if width < 768:
                            page.locator('#filter-open').click()
                        minimum.fill('4\u00a0990,01')
                        maximum.fill('5\u202f041,00')
                        assert 'min=4990.01' in page.url and 'max=5041.00' in page.url
                        for value in ('1e3', '1,001', '4 99,90', '-1'):
                            minimum.fill(value)
                            assert minimum.get_attribute('aria-invalid') == 'true' and cards.count() == 0
                        minimum.fill('5041,00')
                        assert minimum.get_attribute('aria-invalid') == 'false' and cards.count() == 1
                        if width < 768:
                            page.locator('#filter-apply').click()
                        page.reload()
                        assert cards.count() == 1 and cards.first.get_attribute('data-price') == '504100'
                        interactions.append({'width':width,'page':name,'decimal_price_entry':'pass'})
                        page.goto(origin + '/search/?q=Eksempel&brand=Fjord&min=0&sort=price-desc')
                        page.locator('#listing-more').click()
                        known = cards.evaluate_all('rows=>rows.map(row=>row.dataset.price)')
                        assert known and '' not in known
                        assert list(map(int, known)) == sorted(map(int, known), reverse=True)
                        page.locator('#active-filters').get_by_role('button', name='Fjern filter: Fra 0 kr').click()
                        page.locator('#listing-more').click()
                        prices = cards.evaluate_all('rows=>rows.map(row=>row.dataset.price)')
                        assert prices[:len(known)] == known and prices[len(known):]
                        assert all(price == '' for price in prices[len(known):])
                        field.fill('Eksempel minst 0 kr')
                        field.press('Escape')
                        page.locator('#listing-more').click()
                        assert cards.evaluate_all('rows=>rows.map(row=>row.dataset.price)') == known
                        interactions.append({'width':width,'page':name,'known_prices_only':'pass'})
                        page.goto(origin + '/search/?q=Eksempel+under+5+041%2C00+kr&min=5041&brand=Nord&sort=price')
                        remove = page.locator('#listing-remove-criterion')
                        assert remove.is_visible() and cards.count() == 0
                        field.fill('Eksempel maks 5\u202f041,00 kr')
                        field.press('Escape')
                        assert cards.count() == 1 and not remove.is_visible()
                        field.fill('Eksempel maks 5 040,99 kr')
                        field.press('Escape')
                        assert remove.is_visible()
                        remove.click()
                        assert field.input_value() == 'Eksempel'
                        assert minimum.input_value() == '5041' and page.locator('#listing-brand').input_value() == 'Nord'
                        assert page.locator('#listing-sort').input_value() == 'price'
                        assert cards.first.get_attribute('data-price') == '504100'
                        field.press('Escape')
                        interactions.append({'width':width,'page':name,'conflicting_price_limits':'pass'})
                        for key, price, label in [('brand',5058,'merkefilteret'),('category',5041,'kategorifilteret')]:
                            page.goto(origin + f'/search/?q=Eksempel&category=tv&brand=Nord&min={price}&max={price}&sort=price')
                            assert cards.count() == 0
                            action = page.locator('#listing-relax-filter')
                            assert action.inner_text() == f'Fjern {label} – vis 1 produkt'
                            action.press('Enter')
                            assert cards.count() == 1 and cards.first.get_attribute('data-price') == str(price * 100)
                            assert cards.first.locator('a').evaluate('el=>el===document.activeElement')
                            assert field.input_value() == 'Eksempel' and page.locator('#listing-sort').input_value() == 'price'
                            assert page.locator('#listing-brand').input_value() == ('' if key=='brand' else 'Nord')
                            assert page.locator('#listing-category').input_value() == ('' if key=='category' else 'tv')
                            page.reload()
                            assert cards.count() == 1
                        interactions.append({'width':width,'page':name,'relax_filter':'pass'})
                        for limits, label, kept in [('min=4991&max=4991','minsteprisen','max'),
                                                    ('min=4989&max=4989','maksprisen','min')]:
                            page.goto(origin + '/search/?q=Eksempel&category=tv&brand=Nord&sort=price&' + limits)
                            assert cards.count() == 0
                            action = page.locator('#listing-relax-filter')
                            assert action.inner_text().startswith(f'Fjern {label} – vis ')
                            predicted = int(action.inner_text().split(' – vis ')[1].split()[0])
                            action.click()
                            assert cards.count() == predicted
                            assert cards.first.get_attribute('data-price') == '499000'
                            assert page.locator('#listing-' + kept).input_value() == limits.split(kept + '=')[1].split('&')[0]
                            assert page.locator('#listing-brand').input_value() == 'Nord'
                            assert page.locator('#listing-category').input_value() == 'tv'
                            assert cards.evaluate_all('rows=>rows.every(row=>row.dataset.price!=="")')
                        interactions.append({'width':width,'page':name,'relax_price_bound':'pass'})
                        for query, label in [('Modell+002&category=tv','På lager'),('Modell+003&brand=Nord','Flere butikker')]:
                            page.goto(origin + '/search/?sort=price&stock=1&compare=1&q=' + query)
                            assert cards.count() == 0
                            action = page.locator('#listing-relax-filter')
                            assert action.inner_text() == f'Fjern «{label}» – vis 1 produkt'
                            action.press('Enter')
                            assert cards.count() == 1
                            assert page.locator('#listing-stock').is_checked() == (label == 'Flere butikker')
                            assert page.locator('#listing-compare').is_checked() == (label == 'På lager')
                            assert cards.first.get_attribute('data-in-stock') == ('false' if label == 'På lager' else 'true')
                            assert cards.first.get_attribute('data-store-count') == ('2' if label == 'På lager' else '1')
                            page.reload()
                            assert cards.count() == 1
                        interactions.append({'width':width,'page':name,'relax_toggle':'pass'})
                        for order in ('price','price-desc','name','relevance','stores'):
                            page.goto(origin + '/search/?q=Eksempel&stock=1&compare=1&sort=' + order)
                            field.focus()
                            field.press('ArrowDown')
                            expected = cards.evaluate_all('rows=>rows.slice(0,8).map(row=>row.dataset.name)')
                            assert len(expected) == 8
                            assert suggestions.locator('.sp-suggestion-copy span').all_text_contents() == expected
                            field.fill('Modell 003')
                            assert cards.count() == suggestions.count() == 0
                            assert field.get_attribute('aria-activedescendant') is None
                            field.press('Escape')
                            page.go_back()
                            assert field.input_value() == 'Eksempel'
                            field.press('ArrowDown')
                            assert suggestions.locator('.sp-suggestion-copy span').all_text_contents() == expected
                            field.press('Escape')
                        interactions.append({'width':width,'page':name,'filtered_suggestion_order':'pass'})
                        page.goto(origin + '/search/?q=Eksempel&brand=Nord&category=elektronikk&min=4990&max=4990&stock=1')
                        categories = page.locator('#listing-category')
                        brands = page.locator('#listing-brand')
                        assert cards.count() == 1 and categories.locator('option').first.text_content() == 'Alle kategorier (1)'
                        assert brands.locator('option').first.text_content() == 'Alle merker (1)'
                        assert sum(label.endswith('(1)') for label in categories.locator('option').all_text_contents()[1:]) == 5
                        if width < 768:
                            page.locator('#filter-open').click()
                        categories.select_option('kjokkenutstyr')
                        assert cards.count() == 1
                        categories.select_option('sport-og-fritid')
                        assert cards.count() == 0 and brands.locator('option').first.text_content() == 'Alle merker (0)'
                        categories.select_option('')
                        assert cards.count() == 1
                        if width < 768:
                            page.locator('#filter-apply').click()
                        interactions.append({'width':width,'page':name,'multi_category_counts':'pass'})
                    if enforce and name == 'empty':
                        assert page.locator('.sp-image-expand,.sp-image-dialog').count() == 0
                    if enforce and name == 'product':
                        expand = page.get_by_role('button', name='Se større bilde')
                        expand.focus()
                        page.keyboard.press('Enter')
                        dialog = page.get_by_role('dialog', name='Forstørret produktbilde')
                        assert dialog.is_visible()
                        assert not dialog.locator('.sp-image-controls').is_visible()
                        image = dialog.locator('img')
                        image.evaluate('async el => await el.decode()')
                        assert image.get_attribute('alt') == page.locator('.sp-image img').get_attribute('alt')
                        assert image.get_attribute('referrerpolicy') == 'no-referrer'
                        page.keyboard.press('Escape')
                        assert not dialog.is_visible()
                        assert expand.evaluate('el => el === document.activeElement')
                        interactions.append({'width':width,'page':name,'image_dialog_keyboard':'pass'})
                        sections = page.get_by_role('navigation', name='Produktseksjoner')
                        assert sections.evaluate('nav => nav.scrollWidth <= nav.clientWidth')
                        assert sections.get_by_role('link').evaluate_all('links => links.every(link => { const box = link.getBoundingClientRect(); return box.width >= 44 && box.height >= 44 && box.left >= 0 && box.right <= innerWidth; })')
                        for title in ('Butikker og priser', 'Prishistorikk', 'Om produktet', 'Spesifikasjoner'):
                            assert page.get_by_role('region', name=title, exact=True).count() == 1
                        sections.locator('a[href="#specifications"]').focus()
                        page.keyboard.press('Enter')
                        page.wait_for_function('document.activeElement.id === "specifications"')
                        sections.locator('a[href="#specifications"][aria-current]').wait_for()
                        sections.locator('a[href="#prices"]').focus()
                        page.keyboard.press('Enter')
                        page.wait_for_function('document.activeElement.id === "prices"')
                        page.go_back()
                        sections.locator('a[href="#specifications"][aria-current]').wait_for()
                        assert page.locator('#specifications').evaluate('el => el === document.activeElement')
                        page.go_forward()
                        sections.locator('a[href="#prices"][aria-current]').wait_for()
                        interactions.append({'width':width,'page':name,'product_section_navigation':'pass'})
                        rows = page.locator('#price-rows tr:not([hidden])')
                        more = page.locator('#offer-more')
                        assert rows.count() == 6
                        table = page.get_by_role('table', name='Sammenlign butikkenes priser og frakt')
                        assert table.get_by_role('rowheader').count() == 6
                        assert table.get_by_role('columnheader').count() == 5
                        if width < 768:
                            assert rows.first.locator('th').bounding_box()['width'] >= 100
                        more.focus()
                        page.keyboard.press('Enter')
                        assert rows.count() == 9
                        assert table.get_by_role('rowheader').count() == 9
                        assert rows.nth(6).evaluate('row => row === document.activeElement')
                        assert rows.nth(6).locator('a').count() == 0
                        assert page.locator('#offer-count-status').inner_text() == 'Viser alle 9 tilbud.'
                        page.keyboard.press('Tab')
                        assert rows.nth(7).locator('a').evaluate('link => link === document.activeElement')
                        more.focus()
                        page.keyboard.press('Space')
                        assert rows.count() == 6
                        assert more.evaluate('el => el === document.activeElement')
                        assert page.locator('#offer-count-status').inner_text() == 'Viser 6 av 9 tilbud.'
                        interactions.append({'width':width,'page':name,'offer_list_keyboard':'pass'})
                        shipping = page.locator('#include-shipping')
                        unknown = rows.filter(has_text='Eksempelbutikk B').locator('a')
                        winner = page.locator('#price-winner [data-price-mode]:visible a.sp-cta')
                        expect(unknown).to_have_accessible_description('5 040 kr Frakt ukjent På lager Lagerdato ukjent')
                        expect(winner).to_have_accessible_description(
                            'Laveste varepris 4 990 kr Pris uten frakt · Frakt 99 kr På lager '
                            'Lagerdato ukjent Pris bekreftet 11.10.2026')
                        shipping.check()
                        expect(unknown).to_have_accessible_description(
                            'Totalpris ukjent Frakt ukjent På lager Lagerdato ukjent')
                        expect(winner).to_have_accessible_description(
                            'Laveste kjente totalpris 5 089 kr Varepris 4 990 kr + frakt 99 kr På lager '
                            'Lagerdato ukjent Pris bekreftet 11.10.2026')
                        assert rows.filter(has_text='Eksempelbutikk C').locator('a').count() == 0
                        interactions.append({'width':width,'page':name,'offer_link_context':'pass'})
                        more.click()
                        order = rows.locator('th').all_inner_texts()
                        page.goto(origin + '/')
                        page.go_back()
                        assert shipping.is_checked()
                        assert page.locator('.sp-product').get_attribute('data-price-basis') == 'total'
                        assert rows.count() == 9 and rows.locator('th').all_inner_texts() == order
                        assert more.get_attribute('aria-expanded') == 'true'
                        assert page.locator('#price-sort-status').inner_text() == page.locator('#price-sort-status').get_attribute('data-total-status')
                        interactions.append({'width':width,'page':name,'offer_view_return':'pass'})
                        sections.locator('a[href="#specifications"]').press('Enter')
                        page.wait_for_function('document.activeElement.id === "specifications"')
                        page.goto(origin + '/')
                        page.go_back()
                        assert page.url.endswith('#specifications')
                        assert shipping.is_checked() and rows.count() == 9
                        assert rows.locator('th').all_inner_texts() == order
                        page.go_back()
                        assert page.url.endswith('#prices')
                        assert shipping.is_checked() and rows.count() == 9
                        interactions.append({'width':width,'page':name,'offer_fragment_return':'pass'})
                        page.goto(origin + '/p/catalogue/fixture-237/')
                        other = page.get_by_role('link', name='Se andre tilbud')
                        assert other.bounding_box()['height'] >= 44
                        other.focus()
                        page.keyboard.press('Enter')
                        page.wait_for_function('document.activeElement.id === "prices"')
                        assert page.url.endswith('#prices')
                        assert rows.first.locator('a').count() == 0
                        assert rows.nth(1).locator('a').count() == 1
                        page.keyboard.press('Tab')
                        page.wait_for_function('document.activeElement.id === "include-shipping"')
                        interactions.append({'width':width,'page':name,'other_offers_navigation':'pass'})
                        page.goto(origin + '/p/catalogue/fixture-234/')
                        assert rows.count() == 6 and rows.locator('a').count() == 0
                        assert page.locator('#offer-count-status').inner_text() == (
                            'Viser 6 av 9 tilbud. Butikklenker finnes blant de øvrige tilbudene.')
                        other.focus()
                        page.keyboard.press('Enter')
                        page.wait_for_function('document.activeElement.id === "prices"')
                        assert rows.count() == 9 and rows.locator('a').count() == 2
                        assert more.get_attribute('aria-expanded') == 'true'
                        assert page.locator('#offer-count-status').inner_text() == 'Viser alle 9 tilbud.'
                        more.click()
                        assert rows.count() == 6
                        assert 'Butikklenker finnes' in page.locator('#offer-count-status').inner_text()
                        interactions.append({'width':width,'page':name,'hidden_shop_links':'pass'})
                    if enforce and name in ('category', 'search'):
                        first = page.locator('#search-results li:not([hidden]) a').first
                        first.focus()
                        assert first.evaluate('(e)=>e===document.activeElement')
                        if width < 768:
                            page.locator('#filter-open').click()
                            assert page.locator('#filter-dialog').evaluate('(e)=>e.open')
                            page.locator('#filter-apply').click()
                            assert not page.locator('#filter-dialog').evaluate('(e)=>e.open')
                    if discovery and name == 'search' and width < 768:
                        previous = origin + '/search/?q=Eksempel&min=5000&sort=price'
                        page.goto(previous)
                        page.locator('#home-query').fill('Modell 072')
                        page.locator('#filter-open').click()
                        page.locator('#listing-min').fill('6000')
                        page.go_back()
                        assert page.url == previous
                        assert not page.locator('#filter-dialog').is_visible()
                        assert page.locator('#home-query').input_value() == 'Eksempel'
                        assert page.locator('#listing-min').input_value() == '5000'
                        assert page.locator('#listing-sort').input_value() == 'price'
                        page.wait_for_function('document.activeElement.id === "filter-open"')
                        interactions.append({'width':width,'page':name,'filter_history':'pass'})
                        page.locator('#filter-open').click()
                        minimum = page.locator('#listing-min')
                        minimum.focus()
                        viewport = page.viewport_size
                        page.set_viewport_size({'width':844,'height':width})
                        page.wait_for_function('document.querySelector("#filter-desktop-slot #listing-min") !== null')
                        assert not page.locator('#filter-dialog').is_visible()
                        assert minimum.evaluate('el=>el===document.activeElement')
                        page.set_viewport_size(viewport)
                        page.locator('#filter-dialog').wait_for()
                        assert minimum.evaluate('el=>el===document.activeElement')
                        assert minimum.input_value() == '5000'
                        page.keyboard.press('Escape')
                        page.wait_for_function('document.activeElement.id === "filter-open"')
                        page.set_viewport_size({'width':844,'height':width})
                        page.wait_for_function('document.activeElement.matches(".sp-listing-filters summary")')
                        page.set_viewport_size(viewport)
                        page.wait_for_function('document.activeElement.id === "filter-open"')
                        assert not page.locator('#filter-dialog').is_visible()
                        interactions.append({'width':width,'page':name,'filter_rotation':'pass'})
                        page.set_viewport_size({'width':width,'height':240})
                        page.goto(previous + '&max=9000&stock=1&compare=1&brand=Fjord&category=tv')
                        page.locator('#filter-open').click()
                        assert page.locator('#mobile-active-filters button').count() == 6
                        minimum.focus()
                        assert minimum.evaluate('''el=>{
                            const field=el.getBoundingClientRect();
                            const area=el.closest('#filter-mobile-slot').getBoundingClientRect();
                            return field.top>=area.top && field.bottom<=area.bottom;
                        }''')
                        assert page.locator('#filter-apply').evaluate('el=>el.getBoundingClientRect().bottom<=innerHeight')
                        maximum = page.locator('#listing-max')
                        maximum.fill('4000')
                        page.locator('#filter-apply').click()
                        assert maximum.evaluate('''el=>{
                            const area=el.closest('#filter-mobile-slot').getBoundingClientRect();
                            const help=document.getElementById('listing-price-help').getBoundingClientRect();
                            return el===document.activeElement && el.getBoundingClientRect().top>=area.top &&
                                   help.height>0 && help.bottom<=area.bottom;
                        }''')
                        maximum.fill('9000')
                        page.locator('#filter-apply').click()
                        assert not page.locator('#filter-dialog').is_visible()
                        page.set_viewport_size(viewport)
                        interactions.append({'width':width,'page':name,'short_filter_dialog':'pass'})
                        long_brand = 'EksempelmerkeMedLangSammenhengendeBetegnelse'
                        page.goto(previous + '&brand=' + long_brand + '&category=tv')
                        page.locator('#filter-open').click()
                        brand = page.locator('#listing-brand')
                        brand.focus()
                        assert brand.input_value() == long_brand
                        page.locator('.sp-listing-filters button').last.focus()
                        page.keyboard.press('Shift+Tab')
                        expect(brand).to_be_focused()
                        assert brand.evaluate('''el => {
                            const slot = el.closest('#filter-mobile-slot').getBoundingClientRect();
                            const box = el.getBoundingClientRect();
                            return box.top >= slot.top + 6 && box.bottom <= slot.bottom - 6;
                        }''')
                        assert brand.evaluate('''el=>{
                            const label=el.nextElementSibling;
                            return label.textContent===el.selectedOptions[0].textContent &&
                                   label.scrollWidth<=label.clientWidth && label.scrollHeight<=label.clientHeight &&
                                   el.getBoundingClientRect().height>=44;
                        }''')
                        page.emulate_media(forced_colors='active')
                        assert not page.locator('#listing-brand + span').is_visible()
                        assert brand.is_visible()
                        page.emulate_media(forced_colors='none')
                        brand.select_option('Nord')
                        assert brand.evaluate('el=>el.nextElementSibling.textContent===el.selectedOptions[0].textContent')
                        page.keyboard.press('Escape')
                        interactions.append({'width':width,'page':name,'long_filter_label':'pass'})
                        page.set_viewport_size({'width':width,'height':240})
                        page.goto(previous + '&max=9000&stock=1&compare=1&brand=' + long_brand + '&category=tv')
                        page.locator('#filter-open').click()
                        chips = page.locator('#mobile-active-filters button')
                        assert chips.count() == 6
                        chips.last.focus()
                        for remaining in range(5, -1, -1):
                            page.keyboard.press('Enter' if remaining % 2 else 'Space')
                            assert chips.count() == remaining
                            target = chips.last if remaining else page.locator('#listing-category')
                            assert target.evaluate('''el=>{
                                const slot = el.closest('#filter-mobile-slot').getBoundingClientRect();
                                const box = el.getBoundingClientRect();
                                return el===document.activeElement && box.top>=slot.top &&
                                       box.bottom<=slot.bottom && el.scrollWidth<=el.clientWidth;
                            }''')
                        assert page.locator('#listing-brand').input_value() == ''
                        assert page.locator('#listing-min').input_value() == maximum.input_value() == ''
                        page.keyboard.press('Escape')
                        page.set_viewport_size(viewport)
                        interactions.append({'width':width,'page':name,'remove_filter_sequence':'pass'})
                if category_discovery and width in (390, 1366, 3440):
                    check_facet_return(page, origin, fixtures.products, width)
                    interactions.append({'width':width,'page':'category','facet_return':'pass'})
            if enforce:
                touch = page.context.new_cdp_session(page)
                touch.send('Emulation.setTouchEmulationEnabled', {'enabled': True})
                no_script = browser.new_page(java_script_enabled=False)
                no_script.route('**/*', intercept)
                for width, height in ((320, 240), (390, 300), (768, 320), (1366, 320)):
                    viewport = {'width': width, 'height': height}
                    no_script.set_viewport_size(viewport)
                    no_script.goto(origin + PAGES['product'])
                    offers = no_script.locator('#price-rows tr:not([hidden])')
                    assert offers.count() == 9
                    assert not no_script.locator('#include-shipping').is_visible()
                    assert not no_script.locator('#offer-more').is_visible()
                    assert 'Totalpris 5 089 kr' in offers.first.inner_text().replace('\u00a0', ' ')
                    assert 'Totalpris' not in offers.nth(1).inner_text()
                    assert no_script.evaluate('document.documentElement.scrollWidth <= innerWidth')
                    interactions.append({'width':width,'page':'product','no_script_totals':'pass'})
                    page.set_viewport_size(viewport)
                    page.goto(origin + PAGES['product'] + f'?viewport={width}')
                    page.locator('#offer-more').focus()
                    page.keyboard.press('Enter')
                    page.keyboard.press('Tab')
                    link = page.locator('#price-rows tr').nth(7).locator('a')
                    expect(link).to_be_focused()
                    page.wait_for_function('''() => {
                        const box = document.activeElement.getBoundingClientRect();
                        return box.top >= 6 && box.bottom <= innerHeight - 6;
                    }''')
                    interactions.append({'width':width,'page':'product','short_offer_focus':'pass'})
                    page.goto(origin + PAGES['product'] + f'?anchor={width}#prices')
                    page.wait_for_function('document.activeElement.id === "prices"')
                    page.locator('#include-shipping').check()
                    page.locator('#offer-more').click()
                    page.locator('.sp-tabs a[href="#specifications"]').press('Enter')
                    page.wait_for_function('document.activeElement.id === "specifications"')
                    page.goto(origin + '/')
                    page.go_back()
                    page.go_back()
                    page.wait_for_function('''() => {
                        const first = document.querySelector('#price-rows tr');
                        const heading = document.querySelector('#prices-heading').getBoundingClientRect();
                        return document.activeElement.id === 'prices' && heading.top >= 0 &&
                               heading.bottom <= innerHeight && first.getBoundingClientRect().top < innerHeight;
                    }''')
                    assert page.locator('#include-shipping').is_checked()
                    assert page.locator('#price-rows tr:not([hidden])').count() == 9
                    interactions.append({'width':width,'page':'product','short_anchor_return':'pass'})
                    sections = page.locator('.sp-tabs')
                    links = sections.locator('a')
                    sections.evaluate("el => el.style.fontSize='200%'")
                    links.last.evaluate("el => el.textContent='Produktsikkerhetsinformasjon og tekniske spesifikasjoner'")
                    links.first.focus()
                    section_links = links.all()
                    for key, sequence in [('Tab', section_links[1:]), ('Shift+Tab', section_links[-2::-1])]:
                        for link in sequence:
                            page.keyboard.press(key)
                            expect(link).to_be_focused()
                            page.wait_for_function('''() => {
                                const box = document.activeElement.getBoundingClientRect();
                                return box.top >= 5 && box.bottom <= innerHeight - 5;
                            }''')
                            assert link.evaluate('''el => {
                                const box = el.getBoundingClientRect();
                                return box.width >= 44 && box.height >= 44 && box.left >= 0 &&
                                    box.right <= innerWidth && el.scrollWidth <= el.clientWidth;
                            }''')
                    if width < 768:
                        assert links.first.evaluate('el => el.clientWidth >= el.parentElement.clientWidth - 2')
                    links.last.press('Enter')
                    expect(page.locator('#specifications')).to_be_focused()
                    expect(links.last).to_have_attribute('aria-current','location')
                    interactions.append({'width':width,'page':'product','large_section_labels':'pass'})
                    if category_discovery:
                        page.goto(origin + '/p/catalogue/fixture-000/')
                        trail = page.locator('.sp-product .sp-breadcrumb')
                        expect(trail.locator('[aria-current="page"]')).to_have_count(1)
                        links = trail.locator('a:visible')
                        assert links.count() == (1 if width < 768 else 3)
                        assert links.evaluate_all('''links => links.every(link => {
                            const box = link.getBoundingClientRect();
                            return box.width >= 44 && box.height >= 44 && box.left >= 0 && box.right <= innerWidth;
                        })''')
                        expect(links.last).to_have_accessible_name('TV')
                        links.last.press('Enter')
                        page.wait_for_url(origin + '/kategori/tv/')
                        page.go_back()
                        expect(links.last).to_be_focused()
                        interactions.append({'width':width,'page':'product','breadcrumb_return':'pass'})
                        category_details = page.locator('#specifications .sp-category-details')
                        category_details.locator('summary').press('Enter')
                        assert category_details.locator('li').all_inner_texts() == ['Lyd og hodetelefoner', 'Kjøkkenutstyr']
                        page.goto(origin + '/p/catalogue/fixture-005/')
                        category_details.locator('summary').press('Enter')
                        assert category_details.locator('li').inner_text() == leaf['display_name']
                        assert category_details.evaluate('el => el.scrollWidth <= el.clientWidth')
                        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                        interactions.append({'width':width,'page':'product','category_details':'pass'})
                    page.goto(origin + '/gallery-test.html')
                    meta = page.locator('.sp-meta')
                    meta.locator('dd').first.evaluate("el => el.textContent='Nord Familieutstyr og forbrukerelektronikk'")
                    for size in ('', '200%'):
                        meta.evaluate('(el,size) => el.style.fontSize=size', size)
                        assert meta.evaluate('''list => {
                            const rows = Array.from(list.children).filter(row => row.offsetHeight > 0);
                            const narrow = list.clientWidth <= 15 * parseFloat(getComputedStyle(list).fontSize);
                            return rows.every(row => {
                                const [label,value] = row.children;
                                const l = label.getBoundingClientRect(), v = value.getBoundingClientRect();
                                return value.scrollWidth <= value.clientWidth &&
                                    (narrow ? l.bottom <= v.top : l.top === v.top && l.right <= v.left);
                            });
                        }''')
                    meta.evaluate("el => el.style.removeProperty('font-size')")
                    interactions.append({'width':width,'page':'product','product_metadata':'pass'})
                    attributes = page.locator('.sp-key-attributes')
                    assert attributes.locator('div').count() == 5
                    for size in ('', '200%'):
                        attributes.evaluate('(el,size) => el.style.fontSize=size', size)
                        assert attributes.evaluate('''list => {
                            const label = list.querySelectorAll('dt')[1];
                            const range = document.createRange();
                            range.selectNodeContents(label);
                            return range.getClientRects().length === 1 &&
                                list.scrollWidth <= list.clientWidth &&
                                Array.from(list.children).every(item => item.scrollWidth <= item.clientWidth);
                        }''')
                    attributes.evaluate("el => el.style.removeProperty('font-size')")
                    interactions.append({'width':width,'page':'product','attribute_layout':'pass'})
                    variants = page.locator('.sp-variants a')
                    expect(variants.first).to_have_attribute('aria-current', 'page')
                    assert variants.first.bounding_box()['width'] >= 44
                    variants.evaluate_all("links => links.forEach(a => a.style.fontSize='200%')")
                    variants.first.focus()
                    for link in variants.all()[1:]:
                        page.keyboard.press('Tab')
                        expect(link).to_be_focused()
                        page.wait_for_function('''() => {
                            const box = document.activeElement.getBoundingClientRect();
                            return box.top >= 6 && box.bottom <= innerHeight - 6 &&
                                box.left >= 0 && box.right <= innerWidth;
                        }''')
                    page.keyboard.press('Shift+Tab')
                    expect(variants.nth(1)).to_be_focused()
                    variants.evaluate_all("links => links.forEach(a => a.style.removeProperty('font-size'))")
                    interactions.append({'width':width,'page':'product','variant_focus':'pass'})
                    specs = page.locator('.sp-specs')
                    specs.evaluate_all("lists => lists.forEach(list => list.style.fontSize='200%')")
                    page.locator('.sp-tabs a[href="#specifications"]').press('Enter')
                    expect(page.locator('#specifications')).to_be_focused()
                    assert specs.locator('div').evaluate_all('''rows => rows.every(row => {
                        const [key,value] = row.children;
                        return key.scrollWidth <= key.clientWidth && value.scrollWidth <= value.clientWidth &&
                            (row.clientWidth > 18 * parseFloat(getComputedStyle(row).fontSize) ||
                             key.getBoundingClientRect().bottom <= value.getBoundingClientRect().top);
                    })''')
                    specs.evaluate_all("lists => lists.forEach(list => list.style.removeProperty('font-size'))")
                    interactions.append({'width':width,'page':'product','large_specifications':'pass'})
                    strip = page.locator('.sp-thumbnails')
                    thumbs = strip.locator('button')
                    thumbs.first.press('End')
                    expect(thumbs.last).to_be_focused()
                    assert thumbs.last.get_attribute('aria-pressed') == 'true'
                    assert thumbs.last.evaluate('''el => {
                        const strip = el.parentElement.getBoundingClientRect();
                        return el.getBoundingClientRect().right <= strip.right - 6;
                    }''')
                    expand = page.locator('.sp-image-expand')
                    expand.press('Enter')
                    dialog = page.locator('.sp-image-dialog')
                    page.keyboard.press('ArrowRight')
                    assert dialog.locator('img').get_attribute('alt') == 'Eksempelbilde 1'
                    page.keyboard.press('Escape')
                    expect(expand).to_be_focused()
                    assert thumbs.first.get_attribute('aria-pressed') == 'true'
                    assert thumbs.first.evaluate('''el => {
                        const strip = el.parentElement.getBoundingClientRect();
                        return el.getBoundingClientRect().left >= strip.left + 6;
                    }''')
                    interactions.append({'width':width,'page':'gallery','gallery_wrap':'pass'})
                    page.set_viewport_size({'width':width, 'height':180})
                    expand.press('Enter')
                    page.keyboard.press('End')
                    assert dialog.locator('img').get_attribute('alt') == 'Eksempelbilde 9'
                    assert dialog.evaluate('''el => {
                        const photo = el.querySelector('img').getBoundingClientRect();
                        const controls = Array.from(el.querySelectorAll('button'));
                        return photo.height >= 90 && el.scrollHeight <= el.clientHeight &&
                               el.scrollWidth <= el.clientWidth && controls.every(button => {
                                   const box = button.getBoundingClientRect();
                                   return box.top >= 0 && box.bottom <= innerHeight && box.height >= 44;
                               });
                    }''')
                    page.keyboard.press('Escape')
                    expect(expand).to_be_focused()
                    interactions.append({'width':width,'page':'gallery','short_gallery':'pass'})
                    expand.press('Enter')
                    page.evaluate('''() => {
                        document.querySelector('.sp-image-dialog').close();
                        document.querySelector('.sp-tabs a[href="#specifications"]').focus();
                    }''')
                    page.evaluate('() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')
                    expect(page.locator('.sp-tabs a[href="#specifications"]')).to_be_focused()
                    interactions.append({'width':width,'page':'gallery','gallery_close_focus':'pass'})
                    page.set_viewport_size(viewport)
                    photo = page.locator('.sp-gallery .sp-image:visible')
                    photo.evaluate("el => el.scrollIntoView({block:'center', behavior:'instant'})")
                    box = photo.bounding_box()
                    x, y = box['x'] + box['width']/2, box['y'] + box['height']/2
                    for distance, expected in ((-24, 9), (-80, 1), (80, 9)):
                        touch.send('Input.dispatchTouchEvent', {
                            'type':'touchStart', 'touchPoints':[{'x':x, 'y':y}]})
                        for fraction in (0.25, 0.5, 0.75, 1):
                            touch.send('Input.dispatchTouchEvent', {
                                'type':'touchMove', 'touchPoints':[{'x':x+distance*fraction, 'y':y}]})
                        touch.send('Input.dispatchTouchEvent', {'type':'touchEnd', 'touchPoints':[]})
                        expect(thumbs.nth(expected-1)).to_have_attribute('aria-pressed', 'true')
                    interactions.append({'width':width,'page':'gallery','gallery_swipe':'pass'})
                    expand.evaluate("el => el.scrollIntoView({block:'center', behavior:'instant'})")
                    box = expand.bounding_box()
                    point = {'x':box['x'] + box['width']/2, 'y':box['y'] + box['height']/2}
                    touch.send('Input.dispatchTouchEvent', {'type':'touchStart', 'touchPoints':[point]})
                    touch.send('Input.dispatchTouchEvent', {'type':'touchEnd', 'touchPoints':[]})
                    expect(dialog).to_be_visible()
                    assert dialog.locator('img').get_attribute('alt') == 'Eksempelbilde 9'
                    interactions.append({'width':width,'page':'gallery','gallery_tap_after_swipe':'pass'})
                    image = dialog.locator('img').bounding_box()
                    x, y = image['x'] + image['width']/2, image['y'] + image['height']/2
                    touch.send('Input.dispatchTouchEvent', {'type':'touchStart', 'touchPoints':[{'x':x, 'y':y}]})
                    for offset in (20, 40, 60, 80):
                        touch.send('Input.dispatchTouchEvent', {'type':'touchMove', 'touchPoints':[{'x':x-offset, 'y':y}]})
                    touch.send('Input.dispatchTouchEvent', {'type':'touchEnd', 'touchPoints':[]})
                    expect(dialog.locator('img')).to_have_attribute('alt', 'Eksempelbilde 1')
                    next_image = dialog.get_by_role('button', name='Neste bilde').bounding_box()
                    point = {'x':next_image['x'] + next_image['width']/2, 'y':next_image['y'] + next_image['height']/2}
                    touch.send('Input.dispatchTouchEvent', {'type':'touchStart', 'touchPoints':[point]})
                    touch.send('Input.dispatchTouchEvent', {'type':'touchEnd', 'touchPoints':[]})
                    expect(dialog.locator('img')).to_have_attribute('alt', 'Eksempelbilde 2')
                    interactions.append({'width':width,'page':'gallery','gallery_control_after_swipe':'pass'})
                    page.keyboard.press('Home')
                    page.keyboard.press('ArrowRight')
                    expect(dialog.locator('.sp-image-unavailable')).to_be_visible()
                    expect(dialog.locator('img')).to_be_hidden()
                    page.keyboard.press('Escape')
                    expect(thumbs.nth(1)).to_be_focused()
                    expect(photo.locator('.sp-image-unavailable')).to_be_visible()
                    expect(expand).to_be_hidden()
                    page.keyboard.press('ArrowRight')
                    expect(expand).to_be_visible()
                    expect(photo.locator('img')).to_be_visible()
                    interactions.append({'width':width,'page':'gallery','gallery_image_failure':'pass'})
                    chart = page.locator('.sp-history-chart')
                    slider = chart.locator('input')
                    slider.press('Home')
                    expect(slider).to_have_attribute('aria-valuetext', '01.12.2026: 5 490 kr')
                    slider.press('End')
                    expect(chart.locator('output')).to_have_text('07.12.2026: 4 990 kr')
                    dot = chart.locator('circle').nth(2)
                    dot.evaluate("el => el.scrollIntoView({block:'center', behavior:'instant'})")
                    box = dot.bounding_box()
                    point = {'x':box['x'] + box['width']/2, 'y':box['y'] + box['height']/2}
                    touch.send('Input.dispatchTouchEvent', {'type':'touchStart', 'touchPoints':[point]})
                    touch.send('Input.dispatchTouchEvent', {'type':'touchEnd', 'touchPoints':[]})
                    expect(slider).to_have_value('2')
                    expect(slider).to_have_attribute('aria-valuetext', '03.12.2026: 4 890 kr')
                    expect(chart.locator('output')).to_have_text('03.12.2026: 4 890 kr')
                    expect(dot).to_have_class('sp-point-selected')
                    assert chart.locator('.sp-point-selected').count() == 1
                    chart.locator('summary').press('Enter')
                    assert chart.locator('table tr').count() == 7
                    first_row = chart.locator('table tr').first
                    assert first_row.evaluate('''row => {
                        const date = row.cells[0].getBoundingClientRect();
                        const price = row.cells[1].getBoundingClientRect();
                        return date.height > 0 && date.top === price.top && date.right <= price.left;
                    }''')
                    interactions.append({'width':width,'page':'history','history_rows':'pass'})
                    interactions.append({'width':width,'page':'history','observation_selection':'pass'})
                    page.goto(origin + '/wide-prices-test.html#history')
                    chart = page.locator('.sp-history-chart')
                    chart.locator('summary').press('Enter')
                    chart.locator('input').press('Home')
                    expect(chart.locator('output')).to_have_text('1. september 2026: 12 345 678 kr')
                    for amount in chart.locator('.sp-history-summary strong, tbody td, output span:last-child').all():
                        assert amount.evaluate('''el => {
                            const range = document.createRange();
                            range.selectNodeContents(el);
                            return range.getClientRects().length === 1 && el.scrollWidth <= el.clientWidth;
                        }''')
                    interactions.append({'width':width,'page':'history','wide_prices':'pass'})
                    page.goto(origin + '/history-test.html#history')
                    chart = page.locator('.sp-history-chart')
                    slider = chart.locator('input')
                    marker = chart.locator('circle')
                    assert marker.count() == 1
                    assert chart.locator('polyline').evaluate('line => line.points.numberOfItems') == 365
                    previous = chart.get_by_role('button', name='Forrige prisobservasjon')
                    following = chart.get_by_role('button', name='Neste prisobservasjon')
                    slider.press('Home')
                    expect(previous).to_have_attribute('aria-disabled', 'true')
                    expect(chart.locator('output')).to_have_text('Dag 1: 4 000 kr')
                    slider.press('ArrowRight')
                    expect(marker.locator('title')).to_have_text('Dag 2: 4 001 kr')
                    slider.press('End')
                    expect(slider).to_have_attribute('aria-valuetext', 'Dag 365: 4 364 kr')
                    assert marker.evaluate('dot => dot.cx.baseVal.value === 300')
                    expect(following).to_have_attribute('aria-disabled', 'true')
                    previous.click()
                    expect(slider).to_have_value('363')
                    expect(chart.locator('output')).to_have_text('Dag 364: 4 363 kr')
                    following.click()
                    expect(slider).to_have_value('364')
                    expect(following).to_have_attribute('aria-disabled', 'true')
                    interactions.append({'width':width,'page':'history','step_history':'pass'})
                    graph = chart.locator('svg')
                    graph.evaluate("el => el.scrollIntoView({block:'center', behavior:'instant'})")
                    point = graph.evaluate('''el => {
                        const p = el.querySelector('polyline').points.getItem(182);
                        const pos = new DOMPoint(p.x, p.y).matrixTransform(el.getScreenCTM());
                        return {x: pos.x, y: pos.y};
                    }''')
                    touch.send('Input.dispatchTouchEvent', {'type':'touchStart', 'touchPoints':[point]})
                    touch.send('Input.dispatchTouchEvent', {'type':'touchEnd', 'touchPoints':[]})
                    visible_price = '''() => {
                        const r = document.querySelector('.sp-history-readout').getBoundingClientRect();
                        return r.top >= 0 && r.bottom <= innerHeight;
                    }'''
                    page.wait_for_function(visible_price)
                    selected = int(slider.input_value())
                    assert abs(selected - 182) <= 1
                    slider.evaluate("el => el.scrollIntoView({block:'start', behavior:'instant'})")
                    slider.press('ArrowRight')
                    expect(slider).to_have_value(str(selected + 1))
                    page.wait_for_function(visible_price)
                    expect(slider).to_be_in_viewport(ratio=1)
                    interactions.append({'width':width,'page':'history','short_history':'pass'})
                    summary = chart.locator('summary')
                    summary.evaluate("el => el.scrollIntoView({block:'end', behavior:'instant'})")
                    summary.press('Enter')
                    rows = chart.locator('table tr')
                    assert rows.count() == 365
                    scroll = chart.locator('.sp-history-scroll')
                    selected_row = rows.nth(selected + 1)
                    expect(selected_row).to_have_attribute('aria-current', 'true')
                    assert chart.locator('tr[aria-current]').count() == 1
                    def inside_list(row):
                        return row.evaluate('''el => {
                            const list = el.closest('.sp-history-scroll').getBoundingClientRect();
                            const row = el.getBoundingClientRect();
                            return row.top >= list.top && row.bottom <= list.bottom;
                        }''')
                    expect(selected_row).to_be_in_viewport()
                    assert inside_list(selected_row)
                    page.keyboard.press('Tab')
                    expect(scroll).to_be_focused()
                    for key, row in [('End', rows.last), ('Home', rows.first)]:
                        page.keyboard.press(key)
                        page.wait_for_function('''key => {
                            const list = document.querySelector('.sp-history-scroll');
                            return key === 'Home' ? list.scrollTop === 0 :
                                list.scrollHeight - list.scrollTop - list.clientHeight <= 1;
                        }''', arg=key)
                        assert inside_list(row)
                    page.keyboard.press('Escape')
                    expect(chart.locator('summary')).to_be_focused()
                    expect(scroll).to_be_hidden()
                    interactions.append({'width':width,'page':'history','history_keyboard':'pass'})
                    readout = chart.locator('.sp-history-readout')
                    readout.evaluate("el => el.style.fontSize='200%'")
                    slider.evaluate("el => el.scrollIntoView({block:'start', behavior:'instant'})")
                    slider.press('Home')
                    expect(slider).to_have_value('0')
                    page.wait_for_function(visible_price)
                    expect(slider).to_be_in_viewport(ratio=1)
                    slider.press('End')
                    expect(slider).to_have_value('364')
                    page.wait_for_function(visible_price)
                    expect(slider).to_be_in_viewport(ratio=1)
                    interactions.append({'width':width,'page':'history','large_history_text':'pass'})
                    slider.press('Home')
                    slider.press('ArrowRight')
                    page.goto(origin + '/')
                    page.go_back()
                    expect(slider).to_have_value('1')
                    expect(slider).to_have_attribute('aria-valuetext', 'Dag 2: 4 001 kr')
                    expect(chart.locator('output')).to_have_text('Dag 2: 4 001 kr')
                    expect(marker.locator('title')).to_have_text('Dag 2: 4 001 kr')
                    expect(rows.nth(1)).to_have_attribute('aria-current', 'true')
                    expect(chart.locator('tr[aria-current]')).to_have_count(1)
                    interactions.append({'width':width,'page':'history','history_selection_return':'pass'})
                    interactions.append({'width':width,'page':'history','dense_observations':'pass'})
                no_script.close()
            browser.close()
    finally:
        server.shutdown()
    (output / 'metrics.json').write_text(json.dumps({'records': records, 'page_errors': errors, 'interaction_checks': interactions}, indent=2), encoding='utf-8')
    assert not errors, errors
    print(f'{len(records)} responsive page checks; {len(errors)} uncaught page errors')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--executable')
    parser.add_argument('--enforce', action='store_true')
    parser.add_argument('--discovery', action='store_true')
    parser.add_argument('--category-discovery', action='store_true')
    args = parser.parse_args()
    capture(args.output.resolve(), args.executable, args.enforce, args.discovery, args.category_discovery)
