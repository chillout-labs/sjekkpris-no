"""Homepage-only release. Existing product rendering stays unchanged."""
from analytics_consent import head_markup as gtm_head_markup, body_markup as gtm_body_markup, footer_link as gtm_footer_link
from brand_assets import brand_head, brand_link, write_brand_assets

from html import escape as e
import json
import hashlib
from home_ui import SHELL_SCRIPT, render_header_search, HOME_SEARCH_SCRIPT, render_home, HOME_STYLE
from product_ui import ui_icon, PRODUCT_STYLE
from category_catalog import category_navigation, category_href, render_category_index, discovery_categories
from catalogue_ui import render_listing, LISTING_STYLE

def page(title: str, body: str, *, base: str, noindex: bool, home: bool = False, category_nav: str = "",
         profile_url: str | None = None) -> str:
    css_name = "home-" + hashlib.sha256((PRODUCT_STYLE + HOME_STYLE + LISTING_STYLE).encode()).hexdigest()[:12] + ".css"
    robots = '<meta name="robots" content="noindex">' if noindex else ""
    header_search = '' if home else render_header_search(base, profile_url=profile_url)
    search_script = '<script>'+SHELL_SCRIPT+('' if home else HOME_SEARCH_SCRIPT)+'</script>'
    # Keep homepage's existing search IDs separate from the shared header.
    return f"""<!doctype html>
<html lang="nb"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light">{robots}<title>{e(title)}</title>
<link rel="stylesheet" href="{e(base)}{css_name}">{brand_head(base)}{gtm_head_markup()}</head><body>
<a class="sp-skip" href="#main">Hopp til innhold</a>
<header class="sp-header"><div class="sp-shell sp-topbar">
{brand_link(base)}
<p class="sp-tagline">Smartere valg. Mer for pengene.</p>
{header_search}
<details class="sp-menu"><summary>{ui_icon('menu')}<span>Meny</span></summary>
<nav aria-label="Hovedmeny"><a href="{e(base)}">Alle produkter</a><a href="{e(base)}search/">Søk etter produkter</a><a href="{e(base)}kategori/">Utforsk kategorier</a></nav></details>
</div>{category_nav}</header><main id="main" class="sp-shell">{body}</main>
<footer class="sp-footer"><div class="sp-shell"><strong>SjekkPris</strong><p>Uavhengig prissammenligning. Du handler hos butikken.</p><p>Vi kan motta provisjon når du handler via lenkene våre. Beta – innholdet er under utvikling.</p>{gtm_footer_link()}</div></footer>
{search_script}{gtm_body_markup()}</body></html>"""


def home_money(amount):
    if amount is None: return None
    major, cents = divmod(int(amount['minor']), 100)
    price = f"{major:,}".replace(',', '\u00a0')
    if cents: price += f",{cents:02d}"
    return price + (' kr' if amount['currency'] == 'NOK' else ' ' + str(amount['currency']))


def write_home(client_products, out, *, base, noindex, day, segment, categories=None, brand_profiles=None):
    from brand_profiles import prepare, discovery, grid, summary
    profiles = prepare(brand_profiles, client_products, noindex=noindex)
    write_brand_assets(out, base)
    products = client_products
    categories = categories or {}
    navigation = category_navigation(categories,base)
    choices, memberships = discovery_categories(categories)
    css = '* { box-sizing:border-box }\n' + PRODUCT_STYLE + HOME_STYLE + LISTING_STYLE
    (out / 'home.css').write_text(css, encoding='utf-8')
    css_name = 'home-' + hashlib.sha256((PRODUCT_STYLE + HOME_STYLE + LISTING_STYLE).encode()).hexdigest()[:12] + '.css'
    (out / css_name).write_text(css, encoding='utf-8')
    body = render_home(products, base=base, money=home_money, day=day, segment=segment, category_links=[(n['name'],category_href(n,base),len(n['products'])) for n in sorted(categories.values(),key=lambda n:n['name']) if n['parent'] is None], brand_section=discovery(profiles,base))
    (out / 'index.html').write_text(page('SjekkPris – sammenlign priser', body, base=base, noindex=noindex, home=True, category_nav=navigation), encoding='utf-8')
    index = [{'name':p.get('local_name') or p['local_slug'], 'url':f"{base}p/{segment(p['namespace'])}/{segment(p['local_slug'])}/", 'price':home_money(p.get('lowest_item_price')), 'brand':p.get('local_brand') or '', 'category_terms':' '.join(label for _,label in memberships.get((p['namespace'],p['local_slug']), ())), 'price_minor':(p.get('lowest_item_price') or {}).get('minor'), 'currency':(p.get('lowest_item_price') or {}).get('currency')} for p in products]
    (out / 'search-index.json').write_text(json.dumps(index), encoding='utf-8')
    body = render_listing(products, base=base, money=home_money, day=day, segment=segment, category_choices=choices, memberships=memberships)
    (out / 'search').mkdir(exist_ok=True)
    (out / 'search' / 'index.html').write_text(page('Søk – SjekkPris',body,base=base,noindex=True,category_nav=navigation),encoding='utf-8')

    if profiles:
        # Explicit private preview only: no inferred production routes, no index.
        target = out / 'merke'
        target.mkdir(exist_ok=True)
        content = '<section class="sp-home sp-brand-discovery"><h1>Utforsk merker</h1>' + grid(profiles,base) + '</section>'
        (target / 'index.html').write_text(page('Merker - SjekkPris',content,base=base,noindex=True,category_nav=navigation),encoding='utf-8')
        for slug, name, members in profiles:
            member_keys = {(p['namespace'],p['local_slug']) for p in members}
            counts = {}
            for identity in member_keys:
                for key in {s for s,_ in memberships.get(identity,())}:
                    counts[key] = counts.get(key,0)+1
            scoped_choices = [(key,label,counts[key]) for key,label,_ in choices if counts.get(key)]
            content = render_listing(members,base=base,money=home_money,day=day,segment=segment,title=name,category=True,
                                     breadcrumbs=[('Merker',base+'merke/')],category_choices=scoped_choices,memberships=memberships,
                                     profile_summary=summary(members,scoped_choices,base))
            folder = target / slug
            folder.mkdir(exist_ok=True)
            (folder / 'index.html').write_text(
                page(name+' - SjekkPris',content,base=base,noindex=True,category_nav=navigation,
                     profile_url=base+'merke/'+slug+'/'),encoding='utf-8')

    if categories:
        # The daily renderer's taxonomy is built from the original catalogue
        # cards. Join the presentation facts by route, preserving its memberships.
        discovery = {(p['namespace'], p['local_slug']): p for p in products}
        target = out / 'kategori'
        target.mkdir(exist_ok=True)
        overview_nav = category_navigation(categories, base, active_href=base+'kategori/', current_page=True)
        (target / 'index.html').write_text(page('Kategorier – SjekkPris', render_category_index(categories,base), base=base, noindex=True, category_nav=overview_nav), encoding='utf-8')
        for node in categories.values():
            crumbs = [(categories[key]['name'],category_href(categories[key],base)) for key in node['ancestors']]
            children = [(categories[key]['name'], category_href(categories[key], base),
                         len(categories[key]['products']), categories[key]['slug']) for key in node['children']]
            parent = categories.get(node['parent'])
            siblings = []
            if parent:
                for key in parent['children']:
                    sibling = categories[key]
                    if sibling is node:
                        continue
                    products_in_branch = sibling['products'].values()
                    controls = {
                        'brands': sorted({p['local_brand'] for p in products_in_branch if p.get('local_brand')}),
                        'stock': any('_in_stock' in p for p in products_in_branch),
                        'compare': any((p.get('_qualified_store_count') or 0) > 1 for p in products_in_branch),
                    }
                    siblings.append((sibling['name'], category_href(sibling, base), len(sibling['products']), controls))
            members = [discovery[key] for key in node['products']]
            content = render_listing(members,base=base,money=home_money,day=day,segment=segment,title=node['name'],category=True,breadcrumbs=crumbs,children=children, siblings=siblings, parent_name=parent['name'] if parent else '', memberships=memberships)
            folder = target / node['slug']
            folder.mkdir(exist_ok=True)
            root = categories[node['ancestors'][0]] if node['ancestors'] else node
            section_nav = category_navigation(categories, base, active_href=category_href(root, base),
                                              current_page=root is node)
            (folder / 'index.html').write_text(page(node['name']+' – SjekkPris',content,base=base,noindex=True,category_nav=section_nav),encoding='utf-8')
