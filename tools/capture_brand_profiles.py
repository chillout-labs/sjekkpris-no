"""Network-isolated actual-template B2/brand QA using the existing fixtures."""
import argparse
import functools
import json
from pathlib import Path
import threading
from http.server import ThreadingHTTPServer

from playwright.sync_api import sync_playwright
from capture_adaptive_wide import ROOT, Fixtures, QuietHandler, IMAGE, WIDTHS, PAGES, build


def capture(output, executable):
    output.mkdir(parents=True, exist_ok=False)
    site = output / 'site'
    routes = {'fjord':'Fjord', 'nord':'Nord', 'long-brand':'EksempelmerkeMedLangSammenhengendeBetegnelse'}
    fixtures = Fixtures()
    assert build.build(fixtures,site,base='/',noindex=True,brand_profiles=routes) == 240
    server = ThreadingHTTPServer(('127.0.0.1',0),functools.partial(QuietHandler,directory=str(site)))
    threading.Thread(target=server.serve_forever,daemon=True).start()
    origin = f'http://127.0.0.1:{server.server_port}'
    pages = {k:PAGES[k] for k in ('home','category','search','product','empty')}
    pages.update({'brands':'/merke/','brand-profile':'/merke/fjord/','long-brand':'/merke/long-brand/'})
    records, errors, interactions = [], [], []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=executable)
            page = browser.new_page(device_scale_factor=1)
            page.on('pageerror',lambda error: errors.append(str(error)))
            def intercept(route):
                if route.request.url.startswith(origin+'/'):
                    route.continue_()
                elif route.request.url == IMAGE:
                    route.fulfill(path=str(ROOT/'tools'/'design_assets'/'tv-illustration.webp'),content_type='image/webp')
                else:
                    route.abort()
            page.route('**/*',intercept)
            for width in WIDTHS:
                page.set_viewport_size({'width':width,'height':1100 if width>=1920 else 920})
                for name,path in pages.items():
                    response = page.goto(origin+path,wait_until='load')
                    assert response and response.ok
                    decline=page.get_by_role('button',name='Avvis analyse')
                    if decline.is_visible(): decline.click()
                    data=page.evaluate('''() => {
                      const logo=document.querySelector('.sp-brand img'), header=document.querySelector('header.sp-header');
                      return {width:innerWidth,scroll:document.documentElement.scrollWidth,
                        header:getComputedStyle(header).backgroundColor, logo:logo.complete && logo.naturalWidth>0,
                        src:logo.getAttribute('src'), links:document.querySelectorAll('.sp-brand-grid a').length,
                        cards:document.querySelectorAll('#search-results li[data-name]').length}; }''')
                    assert data['scroll']<=width+1,(name,width,data)
                    assert page.locator('.sp-brand').evaluate('''link=>{
                        const box=link.getBoundingClientRect();
                        return box.width>=44 && box.height>=44;
                    }''')
                    assert page.locator('header.sp-header').evaluate('''header=>{
                        const menu=header.querySelector('.sp-menu');
                        const links=header.querySelectorAll('.sp-category-nav a');
                        const bg=getComputedStyle(header).backgroundColor;
                        const rail=getComputedStyle(header.querySelector('.sp-category-nav')).backgroundColor;
                        return getComputedStyle(menu.querySelector('summary')).color!==bg &&
                               Array.from(links).every(link=>getComputedStyle(link).color!==rail);
                    }''')
                    assert data['header']=='rgb(23, 38, 59)' and data['logo'] and data['src'].endswith('logo-f-white.svg'),data
                    if name in ('home','brands'): assert data['links']==3,data
                    if name in ('brand-profile','long-brand'):
                        assert page.locator('#search-results > li').count()==80
                        assert page.locator('meta[name=robots]').get_attribute('content')=='noindex'
                    records.append({'page':name,**data})
                    if width in (390,1366,3440):
                        page.screenshot(path=str(output/f'{name}-{width}.png'),animations='disabled')
                for start in ('/merke/','/'):
                    page.goto(origin + start)
                    link = page.locator('.sp-brand-grid a[href="/merke/long-brand/"]')
                    link.focus()
                    page.keyboard.press('Enter')
                    page.wait_for_url(origin + '/merke/long-brand/')
                    assert page.locator('h1').inner_text() == routes['long-brand']
                    assert page.locator('.sp-breadcrumb').evaluate('el=>el.scrollWidth<=el.clientWidth')
                    page.go_back()
                    assert page.url == origin + start
                    page.wait_for_function('document.activeElement.getAttribute("href")==="/merke/long-brand/"')
                    assert link.evaluate('''el=>{
                        const box=el.getBoundingClientRect();
                        return box.top>=0 && box.bottom<=innerHeight &&
                               getComputedStyle(el).outlineStyle!=='none';
                    }''')
                interactions.append({'width':width,'brand_return':'pass'})
                profile = origin + '/merke/long-brand/?category=tv&min=5000&sort=price'
                page.goto(profile)
                crumb = page.locator('.sp-breadcrumb a').last
                assert crumb.get_attribute('href') == '/merke/'
                crumb.press('Enter')
                page.wait_for_url(origin + '/merke/')
                assert page.locator('.sp-brand-grid a').count() == 3
                page.go_back()
                assert page.url == profile
                page.wait_for_function('document.activeElement.hasAttribute("data-brand-ancestor")')
                assert page.locator('#listing-category').input_value() == 'tv'
                assert page.locator('#listing-min').input_value() == '5000'
                assert page.locator('#listing-sort').input_value() == 'price'
                interactions.append({'width':width,'brand_ancestor_return':'pass'})
                page.goto(origin + '/merke/fjord/?category=tv&min=99999&sort=price')
                assert page.locator('#listing-brand').count() == 0
                cards = page.locator('#search-results li:not([hidden])')
                assert cards.count() == 0
                action = page.locator('#listing-relax-filter')
                assert action.inner_text() == 'Fjern minsteprisen – vis 60 produkter'
                action.press('Enter')
                assert cards.count() == 50
                page.locator('#listing-more').click()
                assert cards.count() == 60
                assert cards.evaluate_all('''rows=>rows.every(row=>row.dataset.brand==='Fjord' &&
                    row.dataset.categorySlugs.split(' ').includes('tv'))''')
                link = cards.nth(51).locator('a')
                product = link.get_attribute('href')
                assert product.startswith('/p/catalogue/') and '?' not in product
                saved = page.url
                link.press('Enter')
                page.wait_for_url(origin + product)
                page.go_back()
                assert page.url == saved and cards.count() == 60
                page.wait_for_function('href=>document.activeElement.getAttribute("href")===href',arg=product)
                assert page.locator('#listing-category').input_value() == 'tv'
                assert page.locator('#listing-sort').input_value() == 'price'
                assert page.locator('#listing-min').input_value() == ''
                interactions.append({'width':width,'brand_filtered_product_return':'pass'})
                field = page.locator('#home-query')
                assert page.locator('#home-search-form').get_attribute('action') == '/merke/fjord/'
                assert page.locator('.sp-brand-summary a').get_attribute('href') == '/search/'
                field.fill('X12000')
                assert cards.count() == 0 and page.locator('#home-suggestions li').count() == 0
                assert page.locator('#listing-empty').is_visible()
                field.fill('X1200')
                assert cards.count() == 1 and cards.first.get_attribute('data-brand') == 'Fjord'
                suggestions = page.locator('#home-suggestions .sp-suggestion-copy span')
                assert suggestions.all_text_contents() == [cards.first.get_attribute('data-name')]
                saved = page.url
                field.press('ArrowDown')
                field.press('Enter')
                page.wait_for_url(origin + '/p/catalogue/fixture-004/')
                page.go_back()
                page.locator('#home-option-0[aria-selected=true]').wait_for()
                assert page.url == saved and field.input_value() == 'X1200'
                assert field.evaluate('el=>el===document.activeElement')
                assert page.locator('#listing-category').input_value() == 'tv'
                assert page.locator('#listing-sort').input_value() == 'price'
                field.press('Escape')
                page.reload()
                assert cards.count() == 1 and cards.first.get_attribute('data-brand') == 'Fjord'
                interactions.append({'width':width,'scoped_brand_search':'pass'})
                if width < 768:
                    page.goto(origin + PAGES['product'])
                    toggle = page.locator('.sp-mobile-search-toggle')
                    field = page.locator('#home-query')
                    toggle.focus()
                    page.set_viewport_size({'width':844,'height':390})
                    page.wait_for_function('document.activeElement.id === "home-query"')
                    page.set_viewport_size({'width':width,'height':920})
                    page.wait_for_function('document.activeElement.id === "home-query" && document.querySelector(".sp-mobile-search-toggle").getAttribute("aria-expanded") === "true"')
                    assert field.is_visible()
                    field.press('Escape')
                    assert toggle.evaluate('el=>document.activeElement===el')
                    interactions.append({'width':width,'product_search_rotation':'pass'})
                if width in (390,1366,3440):
                    page.goto(origin+'/')
                    page.locator('.sp-brand-grid a[href="/merke/fjord/"]').focus()
                    page.keyboard.press('Enter')
                    page.wait_for_url(origin+'/merke/fjord/')
                    assert page.locator('h1').inner_text()=='Fjord'
                    if width<768: page.locator('#filter-open').click()
                    page.locator('#listing-category').select_option('tv')
                    if width<768: page.locator('#filter-apply').click()
                    expected=sum(p['local_brand']=='Fjord' and p['categories']['primary']['display_name']=='TV' for p in fixtures.products)
                    status = f'Viser 50 av {expected} produkter' if expected>50 else f'{expected} produkter'
                    page.wait_for_function('expected=>document.getElementById("result-status").textContent===expected',arg=status)
                    page.locator('.sp-menu summary').focus()
                    page.keyboard.press('Enter')
                    assert page.locator('.sp-menu nav').is_visible()
                    interactions.append({'width':width,'brand_navigation_filter_menu':'pass'})
            browser.close()
    finally:
        server.shutdown()
    assert not errors,errors
    (output/'metrics.json').write_text(json.dumps({'records':records,'interactions':interactions,'page_errors':errors},indent=2),encoding='utf-8')
    print(f'{len(records)} page checks, {len(interactions)} interaction checks, {len(errors)} page errors')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('--executable',required=True)
    args=parser.parse_args()
    capture(args.output.resolve(),args.executable)
