"""Shared search/category presentation. Input is a product view model, not offers."""
from html import escape as e
import json
from home_ui import by_store_count, render_product_card, SEARCH_MATCH_SCRIPT


def render_listing(products, *, base, money, day, segment, title='Søk etter produkter', category=False, breadcrumbs=(), children=(), facets=(), facet_values=None, card_attributes=None, siblings=(), parent_name="", category_choices=(), memberships=None, profile_summary=''):
    # Only category ancestors support carrying listing filters to the parent.
    ancestor = 'data-brand-ancestor' if profile_summary else 'data-category-ancestor'
    separator = '<span aria-hidden="true">›</span>'
    trail = ''.join(f'<a href="{e(url)}" {ancestor}>{separator}{e(label)}</a>'
                    for label, url in breadcrumbs)
    def category_group(links, heading, *, related=False):
        items = []
        for label, url, count, *extra in sorted(links, key=lambda item: item[0].casefold()):
            metadata = ''
            if extra and related:
                controls = json.dumps(extra[0], ensure_ascii=False, separators=(',', ':'))
                metadata = f' data-sibling-controls="{e(controls, quote=True)}"'
            elif extra:
                metadata = f' data-child-slug="{e(extra[0], quote=True)}"'
            count_label = 'produkt' if count == 1 else 'produkter'
            items.append(f'<a href="{e(url)}"{metadata}><span class="sp-category-name">{e(label)}</span>'
                         f'<span>{count} {count_label}</span></a>')
        chips = ''.join(items)
        return f'<section class="sp-subcategory-group"><h2>{e(heading)}</h2><nav class="sp-category-chips" aria-label="{e(heading)}">{chips}</nav></section>' if chips else ''
    subcategories = category_group(children, 'Underkategorier')
    related = category_group(siblings, 'Se også i '+parent_name, related=True) if parent_name else ''
    memberships = memberships or {}
    facet_values = facet_values or {}
    card_attributes = card_attributes or {}
    def card(product):
        html = render_product_card(product, base=base, money=money, day=day, segment=segment,
                                   attributes=card_attributes.get(product['local_slug'], ()))
        membership = memberships.get((product['namespace'],product['local_slug']), ())
        html = html.replace('<li ', '<li data-category-slugs="'+e(' '.join(slug for slug,_ in membership),quote=True)+'" data-category-terms="'+e(' '.join(label for _,label in membership),quote=True)+'" ',1)
        if facets:
            data = ''.join(f'data-facet-{i}="{e(str(facet_values.get(product["local_slug"], {}).get(key, "")), quote=True)}" ' for i,(key,label,choices) in enumerate(facets))
            html = html.replace('<li ', '<li '+data, 1)
        return html
    cards = ''.join(card(product) for product in by_store_count(products))
    has_stores = any(p.get('_qualified_store_count') is not None for p in products)
    default_label = 'Relevans'
    if category:
        default_label = 'Flest butikker' if has_stores else 'Produktrekkefølge'
    store_sort = '<option value="stores">Flest butikker</option>' if has_stores and not category else ''
    facet_controls = ''.join(
        f'<fieldset class="sp-facet-group"><legend>{e(label)}</legend><p>Velg ett eller flere</p>'
        + ''.join(f'<label class="sp-facet-choice"><input type="checkbox" aria-label="{e(label+": "+text,quote=True)}" data-facet="{i}" data-label="{e(label,quote=True)}" data-option-label="{e(text,quote=True)}" value="{e(value,quote=True)}"><span>{e(text)}</span></label>' for value,text in choices)
        + '</fieldset>' for i,(key,label,choices) in enumerate(facets))
    # A private profile has already selected one exact brand.
    brands = [] if profile_summary else sorted({p.get('local_brand') for p in products if p.get('local_brand')})
    options = ''.join(f'<option value="{e(b,quote=True)}" data-label="{e(b,quote=True)}">{e(b)} ({sum(p.get("local_brand")==b for p in products)})</option>' for b in brands)
    category_options = ''.join(f'<option value="{e(slug,quote=True)}" data-label="{e(label,quote=True)}">{e(label)} ({count})</option>' for slug,label,count in category_choices)
    category_control = (
        f'<label>Kategori<span class="sp-filter-choice"><select id="listing-category">'
        f'<option value="" data-label="Alle kategorier">Alle kategorier ({len(products)})</option>'
        f'{category_options}</select><span aria-hidden="true"></span></span></label>'
    ) if category_options else ''
    stock_filter = '<label class="sp-stock-choice"><input id="listing-stock" type="checkbox"> Vis bare produkter på lager</label>' if any('_in_stock' in p for p in products) else ''
    compare_filter = ''
    if any((p.get('_qualified_store_count') or 0) > 1 for p in products):
        compare_filter = ('<label class="sp-stock-choice"><input id="listing-compare" type="checkbox">'
                          'Flere butikker</label>')
    brand = (
        f'<label>Merke<span class="sp-filter-choice"><select id="listing-brand">'
        f'<option value="" data-label="Alle merker">Alle merker ({len(products)})</option>'
        f'{options}</select><span aria-hidden="true"></span></span></label>'
    ) if brands else ''
    profile_marker = ' data-brand-profile' if profile_summary else ''
    return f'''<section class="sp-home sp-listing" data-category="{str(category).lower()}"{profile_marker}>
<nav class="sp-breadcrumb" aria-label="Brødsmulesti"><a href="{e(base)}">Hjem</a>{trail}<span aria-current="page">{separator}{e(title)}</span></nav>
<h1>{e(title)}</h1><p class="sp-listing-intro">Sammenlign produkter og butikkenes varepriser. Frakt vises på produktsiden.</p>{profile_summary}
{subcategories}<div class="sp-listing-layout">
<div id="filter-desktop-slot">
<details class="sp-listing-filters" open><summary>Filtrer produkter</summary><div>
<div class="sp-price-range"><label>Min. pris (kr)<input id="listing-min" aria-describedby="listing-price-help" type="text" inputmode="decimal" autocomplete="off" placeholder="Valgfri"></label><label>Maks. pris (kr)<input id="listing-max" aria-describedby="listing-price-help" type="text" inputmode="decimal" autocomplete="off" placeholder="Valgfri"></label></div><p id="listing-price-help" class="sp-filter-help" role="status" hidden></p>{stock_filter}{compare_filter}{category_control}{brand}{facet_controls}
<button id="listing-reset" type="button">Nullstill filtre</button></div></details></div>
<div class="sp-listing-main"><div class="sp-listing-toolbar"><button id="filter-open" class="sp-filter-open" type="button" aria-haspopup="dialog" aria-controls="filter-dialog" hidden>Filter <span id="filter-count"></span></button><p id="result-status" role="status" aria-live="polite">{len(products)} produkter</p>
<label><span id="listing-sort-label">Sorter etter</span><select id="listing-sort" aria-labelledby="listing-sort-label"><option value="relevance">{default_label}</option>{store_sort}<option value="name">Produktnavn</option><option value="price">Laveste varepris</option><option value="price-desc">Høyeste varepris</option></select></label></div>
<div id="active-filters" class="sp-active-filters" aria-label="Valgte filtre"></div><div id="search-criteria" class="sp-active-filters" aria-label="Forståtte søkekriterier" hidden></div>
<div class="sp-home-empty" id="listing-empty" hidden>
<h2 id="listing-empty-title">Ingen produkter funnet</h2>
<p id="listing-empty-help">Prøv et annet søk eller fjern et filter.</p>
<div class="sp-empty-actions">
<button type="button" id="listing-edit-price" hidden>Rett prisintervallet</button>
<button type="button" id="listing-remove-criterion" hidden>Fjern prisvilkåret fra søket</button>
<button type="button" id="listing-relax-filter" hidden></button>
<button type="button" id="listing-clear-filters" hidden>Fjern filtrene</button>
<button type="button" id="listing-edit-search" hidden>Endre søk</button>
<button type="button" id="listing-show-all">Vis alle produkter</button>
<a href="{e(base)}kategori/">Utforsk kategorier</a>
</div></div>
<h2 class="sp-sr">Produkter</h2><ul class="sp-product-grid" id="search-results">{cards}</ul><div class="sp-more-results" id="listing-more-wrap" hidden><p id="listing-progress" role="status"></p><button type="button" id="listing-more">Vis flere produkter</button></div><noscript>Alle produkter vises. Filtrering og sortering krever JavaScript.</noscript>
</div></div>{related}
<dialog id="filter-dialog" aria-labelledby="filter-heading"><div class="sp-filter-heading"><h2 id="filter-heading">Filtre</h2><button id="filter-close" type="button" aria-label="Lukk filtre">✕</button></div><div id="filter-mobile-slot"><div class="sp-active-filters" id="mobile-active-filters" aria-label="Valgte filtre"></div></div><button id="filter-apply" type="button">Vis produkter</button></dialog>
</section><script>{LISTING_SCRIPT}</script>'''


LISTING_SCRIPT = r"""
(()=>{
""" + SEARCH_MATCH_SCRIPT + r"""
 const root=document.querySelector('.sp-listing'); if(!root)return;
 const form=document.querySelector('.sp-search'), input=form.querySelector('input');
 const grid=document.getElementById('search-results'), rows=Array.from(grid.children);
 const cat=document.getElementById('listing-category'), brand=document.getElementById('listing-brand'), max=document.getElementById('listing-max'), min=document.getElementById('listing-min'), sort=document.getElementById('listing-sort');
 const facets=Array.from(root.querySelectorAll('input[data-facet]'));
 const facetGroups=[...new Set(facets.map(el=>el.dataset.facet))].map(key=>facets.filter(el=>el.dataset.facet===key));
 const category=root.dataset.category==='true', stock=document.getElementById('listing-stock');
 const searchable=!category||root.hasAttribute('data-brand-profile');
 const compare=document.getElementById('listing-compare');
 const toggles = [[stock,'På lager'],[compare,'Flere butikker']].filter(([el])=>el);
 const ordinals=new Map(rows.map((row,i)=>[row,i]));
 const pageSize=50; let visibleLimit=pageSize;
 const more=document.getElementById('listing-more'), moreWrap=document.getElementById('listing-more-wrap');
 // Only public, supported controls can be restored from a shared URL.
 const fields = {category:cat, brand, min, max, sort, stock, compare};
 const ancestors = Array.from(root.querySelectorAll('[data-category-ancestor]'), link=>({
   link, href:link.getAttribute('href')
 }));
 const siblings = Array.from(root.querySelectorAll('[data-sibling-controls]'), link=>({
   link, href:link.getAttribute('href'), controls:JSON.parse(link.dataset.siblingControls),
   count:link.lastElementChild, total:link.lastElementChild.textContent
 }));
 const childLinks = Array.from(root.querySelectorAll('[data-child-slug]'), link=>({
   link, href:link.getAttribute('href'), count:link.lastElementChild
 }));
 let editingQuery = false;
 let priceToFix = null;
 // Keep the expanded results and last product with this history entry only.
 // Shared URLs continue to describe the search and filters, not the scroll position.
 const facetKey=control=>JSON.stringify([control.dataset.label,control.value]);
 function selectedFacetKeys() {
   return facets.filter(control=>control.checked).map(facetKey);
 }
 function rememberResults(product=null) {
   const listing={limit:visibleLimit, product, facets:selectedFacetKeys()};
   history.replaceState({...history.state,listing,suggestion:null},'');
 }
 function restoreFocus() {
   const product=history.state?.listing?.product;
   if(!product)return;
   const link=Array.from(grid.querySelectorAll('li:not([hidden]) a')).find(a=>a.getAttribute('href')===product);
   if(!link)return;
   link.focus({preventScroll:true});
   const box=link.getBoundingClientRect();
   if(box.top<0||box.bottom>innerHeight){
     link.scrollIntoView({block:box.height>innerHeight?'start':'center',behavior:'instant'});
   }
 }
 // Accept Norwegian decimal commas and grouped kroner as well as existing
 // dot-decimal links. Only whole groups of three digits may be separated.
 function priceValue(raw) {
   const match=raw.trim().match(/^(\d{1,9}|\d{1,3}(?:[ \u00a0\u202f]\d{3}){1,2})(?:[,.](\d{1,2}))?$/);
   if(!match)return '';
   const kroner=match[1].replace(/[ \u00a0\u202f]/g,'');
   return kroner+(match[2]?'.'+match[2]:'');
 }
 function priceMinor(value, fallback) {
   if(!value)return fallback;
   const [kroner,ore='']=value.split('.');
   return Number(kroner)*100+Number(ore.padEnd(2,'0'));
 }
 function restore() {
   editingQuery = false;
   const params = new URLSearchParams(location.search);
   if (searchable) input.value = params.get('q') || '';
   for (const [key, control] of Object.entries(fields)) {
     if (!control) continue;
     const value = params.get(key) || '';
     if (control.type === 'checkbox') control.checked = value === '1';
     else if (control === min || control === max) control.value = priceValue(value).replace('.',',');
     else control.value = Array.from(control.options).some(o=>o.value===value) ? value : control.options[0].value;
   }
   const saved=history.state?.listing;
   const selected=new Set(Array.isArray(saved?.facets)?saved.facets:[]);
   facets.forEach(control=>control.checked=selected.has(facetKey(control)));
   const limit=saved?.limit;
   visibleLimit=Number.isSafeInteger(limit)&&limit>pageSize ? Math.min(limit,rows.length) : pageSize;
   filter(true);
 }
 function save(newEntry=false) {
   const url = new URL(location.href);
   if (searchable) {
     const query = input.value.trim();
     if (query) url.searchParams.set('q',query);
     else url.searchParams.delete('q');
   }
   writeFilters(url.searchParams);
   const changed=url.href!==location.href;
   const selected=selectedFacetKeys();
   if(!changed&&!history.state?.listing&&!history.state?.suggestion&&!selected.length)return;
   const listing=selected.length?{facets:selected}:null;
   if(newEntry&&changed) history.pushState({listing},'',url);
   else history.replaceState({...history.state,listing,suggestion:null},'',url);
 }
 function writeFilters(params) {
   for (const [key, control] of Object.entries(fields)) {
     if (!control) continue;
     const value = control===min||control===max ? priceValue(control.value) :
       control.type === 'checkbox' ? (control.checked ? '1' : '') : control.value;
     if(value&&control.validity.valid&&!(control===sort&&value==='relevance'))params.set(key,value);
     else params.delete(key);
   }
 }
 function updateCategoryLinks(counts, invalid) {
   if(!childLinks.length&&!ancestors.length&&!siblings.length)return;
   const params=new URLSearchParams();
   if(!invalid)writeFilters(params);
   const query=params.toString();
   for(const {link,href} of ancestors){
     link.setAttribute('href',query?href+'?'+query:href);
   }
   for(const {link,href,controls,count,total} of siblings){
     // A sibling's products aren't in the current grid. Its count is a
     // catalogue total, and only supported controls can travel to it.
     const supported=(!params.has('brand')||controls.brands.includes(params.get('brand')))&&
       (!params.has('stock')||controls.stock)&&(!params.has('compare')||controls.compare);
     link.toggleAttribute('data-show-all',!supported);
     count.textContent=!supported?'0 treff · vis alle':query?total+' totalt':total;
     link.setAttribute('href',supported&&query?href+'?'+query:href);
   }
   for(const {link,href,count} of childLinks){
     const total=counts.get(link.dataset.childSlug)||0;
     link.toggleAttribute('data-show-all',total===0);
     count.textContent=total===0?'0 treff · vis alle':total+' '+(total===1?'produkt':'produkter');
     // A child with no matches may not offer the chosen brand or stock
     // control, so its link explicitly opens the full category.
     link.setAttribute('href',total&&query?href+'?'+query:href);
   }
 }
 function clearControl(control){
   if(control.type==='checkbox')control.checked=false;
   else control.value='';
   save();
   filter();
 }
 function filter(keepLimit=false){
   if(!keepLimit)visibleLimit=pageSize;
   const q=searchable?input.value.trim():'';
   const parsed=spParseQuery(q);
   const minValue=priceValue(min.value), maxValue=priceValue(max.value);
   const minimum=priceMinor(minValue,0), limit=priceMinor(maxValue,Infinity);
   let n=0, withoutMin=0, withoutMax=0, withoutStock=0, withoutCompare=0;
   const invalidMin=Boolean(min.value.trim()&&!minValue);
   const invalidMax=Boolean(max.value.trim()&&!maxValue);
   const invalidPrice=invalidMin||invalidMax;
   const reversed=!invalidPrice&&minimum>limit;
   priceToFix=invalidMin?min:(invalidMax||reversed)?max:null;
   const invalid=priceToFix!==null;
   const priceHelp=document.getElementById('listing-price-help');
   priceHelp.hidden=!invalid;
   priceHelp.textContent=invalidPrice?'Oppgi en pris fra 0 kr med maks to desimaler.':
     reversed?'Maksprisen må være minst like høy som minsteprisen.':'';
   min.setAttribute('aria-invalid',String(reversed||invalidMin));
   max.setAttribute('aria-invalid',String(reversed||invalidMax));
   const scores=new Map(rows.map(row=>[row,spSearchScore(row.dataset.name,row.dataset.brand,parsed.term,row.dataset.categoryTerms)]));
   const matches=[], brandCounts=new Map(), categoryCounts=new Map();
   const rowPrice=row=>row.dataset.price!==''&&row.dataset.currency==='NOK'?Number(row.dataset.price):Infinity;
   const hasPriceRange=Boolean(minValue||maxValue);
   const selectedFacets=facetGroups.map(group=>group.filter(el=>el.checked));
   const count=(map,key)=>map.set(key,(map.get(key)||0)+1);
   rows.forEach(row=>{
     const price=rowPrice(row), categories=(row.dataset.categorySlugs||'').split(' ').filter(Boolean);
     const baseMatch=!invalid&&scores.get(row)>=0&&spPriceMatches(row.dataset.price,row.dataset.currency,parsed.price)&&
       !selectedFacets.some(selected=>selected.length&&!selected.some(el=>row.getAttribute('data-facet-'+el.dataset.facet)===el.value));
     const stockOK=!stock?.checked||row.dataset.inStock==='true';
     const compareOK=!compare?.checked||Number(row.dataset.storeCount)>1;
     const eligible=baseMatch&&stockOK&&compareOK;
     const priceOK=!hasPriceRange||(Number.isFinite(price)&&price>=minimum&&price<=limit);
     const common=eligible&&priceOK;
     const categoryOK=!cat?.value||categories.includes(cat.value), brandOK=!brand?.value||row.dataset.brand===brand.value;
     // Count only products excluded by a single active toggle.
     if(baseMatch&&categoryOK&&brandOK&&priceOK){
       if(!stockOK&&compareOK)withoutStock++;
       if(stockOK&&!compareOK)withoutCompare++;
     }
     // An unknown price can return only when no explicit price bound remains.
     if(eligible&&categoryOK&&brandOK&&!priceOK){
       if(minValue&&(!maxValue||price<=limit))withoutMin++;
       if(maxValue&&(!minValue||(Number.isFinite(price)&&price>=minimum)))withoutMax++;
     }
     // Count the unrestricted option once per product, even when it belongs
     // to several branches or has no supplied brand or category.
     if(common&&categoryOK){
       count(brandCounts,'');
       if(row.dataset.brand)count(brandCounts,row.dataset.brand);
     }
     if(common&&brandOK){
       count(categoryCounts,'');
       categories.forEach(slug=>count(categoryCounts,slug));
     }
     row.hidden=!(common&&categoryOK&&brandOK);
     if(!row.hidden){n++; matches.push(row);}
   });
   for(const [control,counts] of [[brand,brandCounts],[cat,categoryCounts]]) {
     if(!control)continue;
     Array.from(control.options).forEach(o=>{o.textContent=o.dataset.label+' ('+(counts.get(o.value)||0)+')';});
     control.nextElementSibling.textContent=control.selectedOptions[0].textContent;
   }
   updateCategoryLinks(categoryCounts,invalid);
   const understood=document.getElementById('search-criteria');
   understood.replaceChildren(); understood.hidden=!parsed.price;
   if(parsed.price){
     const criterion=document.createElement('button');criterion.type='button';
     criterion.textContent='Varepris '+parsed.price.label+' ×';criterion.setAttribute('aria-label','Fjern priskriterium fra søk');
     criterion.addEventListener('click',removePriceCriterion);
     understood.append(criterion);
   }
   matches.sort((a,b)=>{
     // Server order already ranks known store counts. Free text takes precedence.
     if(sort.value==='stores')return ordinals.get(a)-ordinals.get(b);
     if(sort.value==='relevance')return scores.get(b)-scores.get(a)||ordinals.get(a)-ordinals.get(b);
     if(sort.value==='price'||sort.value==='price-desc'){
       const x=rowPrice(a), y=rowPrice(b);
       if(x===Infinity||y===Infinity)return x===y?0:x===Infinity?1:-1;
       if(x!==y)return sort.value==='price-desc'?y-x:x-y;
     }
     return a.dataset.name.localeCompare(b.dataset.name,'nb');
   });
   const fragment=document.createDocumentFragment();
   matches.forEach((row,i)=>{row.hidden=i>=visibleLimit; fragment.appendChild(row);});
   grid.appendChild(fragment);
   moreWrap.hidden=n<=visibleLimit;
   document.getElementById('listing-progress').textContent='Viser '+Math.min(n,visibleLimit)+' av '+n+' produkter';
   const status=document.getElementById('result-status');
   status.textContent=(n>visibleLimit?'Viser '+visibleLimit+' av ':'')+n+' '+(n===1?'produkt':'produkter')+(q&&n?' for «'+q+'»':'');
   if(q&&n)status.title=q;
   else status.removeAttribute('title');
   document.getElementById('listing-empty').hidden=n!==0;
   document.getElementById('filter-apply').textContent=invalid?'Rett prisintervallet':
     'Vis '+n+' '+(n===1?'produkt':'produkter');
   const activeAreas=[document.getElementById('active-filters'),document.getElementById('mobile-active-filters')];
   activeAreas.forEach(area=>area.replaceChildren());
   const selected=[
     [cat,cat?.selectedOptions[0]?.value?cat.selectedOptions[0].dataset.label:''],
     [brand,brand?.value],
     [min,minValue?'Fra '+minValue.replace('.',',')+' kr':''],[max,maxValue?'Til '+maxValue.replace('.',',')+' kr':''],
     ...toggles.filter(([el])=>el.checked),
     ...facets.map(el=>[el,el.checked?el.dataset.label+': '+el.dataset.optionLabel:''])
   ].filter(([,label])=>label);
   document.getElementById('filter-count').textContent=selected.length||'';
   for(const active of activeAreas){
     selected.forEach(([control,label],index)=>{
       const button=document.createElement('button');
       button.type='button';
       button.textContent=label+' ×';
       button.setAttribute('aria-label','Fjern filter: '+label);
       button.addEventListener('click',event=>{
         clearControl(control);
         // The list is rebuilt. Keep keyboard navigation in the same group
         // until the last active filter is removed.
         const adjacent=active.children[index]||active.lastElementChild;
         if(event.detail===0&&adjacent)adjacent.focus();
         else (dialog.open?control:sort).focus();
       });
       active.appendChild(button);
     });
   }
   if(n)return;
   const queryMatches=rows.filter(row=>scores.get(row)>=0&&spPriceMatches(row.dataset.price,row.dataset.currency,parsed.price)).length;
   const clearFilters=document.getElementById('listing-clear-filters');
   const filtered=queryMatches>0&&(selected.length>0||invalid);
   const conflict=invalid?null:priceConflict(parsed.price,minValue?minimum:null,maxValue?limit:null);
   // The unrestricted option already counts products matching every other filter.
   const relax=document.getElementById('listing-relax-filter');
   const alternatives=[
     [brand,'merkefilteret',brandCounts.get('')],
     [cat,'kategorifilteret',categoryCounts.get('')],
     [min,'minsteprisen',withoutMin],
     [max,'maksprisen',withoutMax],
     [stock,'«På lager»',withoutStock],
     [compare,'«Flere butikker»',withoutCompare]
   ];
   const choice=filtered&&!invalid&&!conflict&&selected.length>1 &&
     alternatives.find(([control,,count])=>control?.value&&count>0);
   relax.hidden=!choice;
   if(choice){
     const [control,label,count]=choice;
     relax.textContent='Fjern '+label+' – vis '+count+' '+(count===1?'produkt':'produkter');
     relax.onclick=()=>{
       clearControl(control);
       grid.querySelector('li:not([hidden]) a')?.focus();
     };
   }
   clearFilters.hidden=!filtered;
   clearFilters.classList.toggle('sp-secondary-action',invalid||Boolean(conflict)||Boolean(choice));
   clearFilters.textContent='Fjern filtrene – vis '+queryMatches+' '+(queryMatches===1?'produkt':'produkter');
   document.getElementById('listing-edit-price').hidden=!invalid;
   document.getElementById('listing-remove-criterion').hidden=!conflict;
   document.getElementById('listing-edit-search').hidden=!q||filtered||invalid||Boolean(conflict);
   document.getElementById('listing-show-all').hidden=!rows.length||(!q&&filtered);
   document.getElementById('listing-empty-title').textContent=invalid?'Sjekk prisintervallet':
     conflict?'Prisgrensene overlapper ikke':filtered?'Ingen treff med valgte filtre':
     q?'Ingen treff på søket':'Ingen produkter funnet';
   document.getElementById('listing-empty-help').textContent=invalid?priceHelp.textContent:
     conflict||(filtered?'Fjern ett filter om gangen, eller fjern alle for å se flere produkter.':
     q?'Prøv et kortere navn, et merke eller et modellnummer.':
     'Utforsk en annen kategori for å finne produkter.');
 }
 function priceConflict(criterion,minimum,limit){
   if(!criterion)return null;
   // A lower limit can rule out a ceiling, and an upper limit can rule
   // out a floor. Use the same strict/inclusive comparisons as the cards.
   const ceiling=criterion.operator==='under'||criterion.operator==='maks'||criterion.operator==='maksimum';
   const bound=ceiling?minimum:limit;
   if(!Number.isFinite(bound)||spPriceMatches(bound,'NOK',criterion))return null;
   const label=ceiling?'Minstepris':'Makspris';
   const amount=new Intl.NumberFormat(document.documentElement.lang,{maximumFractionDigits:2}).format(bound/100);
   return 'Søket krever varepris '+criterion.label+'. '+label+' i filteret er '+amount+' kr.';
 }
 function removePriceCriterion(){
   input.value=spParseQuery(input.value).term;
   save();
   filter();
   input.focus();
 }
 document.getElementById('listing-remove-criterion').addEventListener('click',removePriceCriterion);
 more.addEventListener('click',()=>{
   const previous=visibleLimit;
   visibleLimit+=pageSize;
   filter(true);
   rememberResults();
   const next=Array.from(grid.querySelectorAll('li:not([hidden])'))[previous];
   next?.querySelector('a')?.focus();
 });
 grid.addEventListener('click',event=>{
   const link=event.target.closest('a');
   if(!link||event.defaultPrevented||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
   rememberResults(link.getAttribute('href'));
 });
 addEventListener('pageshow',event=>{
   if(event.persisted||performance.getEntriesByType('navigation')[0]?.type==='back_forward'){
     requestAnimationFrame(restoreFocus);
   }
 });
 function reset(){
   if(cat)cat.value='';
   if(brand)brand.value='';
   for(const [el] of toggles)el.checked=false;
   facets.forEach(el=>el.checked=false);
   max.value='';min.value='';
   save();filter();
 }
 document.getElementById('listing-reset').addEventListener('click',reset);
 document.getElementById('listing-clear-filters').addEventListener('click',()=>{reset();document.getElementById('listing-sort').focus();});
 document.getElementById('listing-edit-search').addEventListener('click',()=>{
   input.focus();
   input.select();
 });
 document.getElementById('listing-show-all').addEventListener('click',()=>{
   if(searchable)input.value='';
   reset();
   sort.focus();
 });
 [...Object.values(fields),...facets].filter(Boolean).forEach(el=>el.addEventListener('input',()=>{save();filter();}));
 if(searchable){
   // One history entry per search, not one per keystroke.
   function matchesCurrentQuery(){
     return input.value.trim()===(new URLSearchParams(location.search).get('q')||'');
   }
   function updateQuery(event){
     if(event.isComposing||matchesCurrentQuery())return;
     save(!editingQuery);
     editingQuery=true;
     filter();
   }
   input.addEventListener('input',updateQuery);
   input.addEventListener('compositionend',updateQuery);
   form.addEventListener('submit',e=>{
     e.preventDefault();
     editingQuery=false;
     // The input handler already applied this query. Keep expanded results.
     if(matchesCurrentQuery())return;
     save(true);
     filter();
   });
 }
 addEventListener('popstate',()=>{
   if(dialog.open)dialog.close();
   restore();
 });
 const mq=matchMedia('(max-width:767px)'), dialog=document.getElementById('filter-dialog');
 const panel=root.querySelector('.sp-listing-filters'), opener=document.getElementById('filter-open');
 function placeFilters(){
   const active=document.activeElement;
   const editing=panel.contains(active) && active.matches('input, select, button');
   const wasOpen=dialog.open;
   if(wasOpen)dialog.close();
   document.getElementById(mq.matches?'filter-mobile-slot':'filter-desktop-slot').appendChild(panel);
   panel.open=true;
   opener.hidden=!mq.matches;
   // Reparenting the filters drops focus. Resume an active edit across the breakpoint.
   if(editing){
     if(mq.matches)dialog.showModal();
     active.focus();
   }else if(wasOpen||active===opener||panel.contains(active)){
     (mq.matches?opener:panel.querySelector('summary')).focus();
   }
 }
 opener.addEventListener('click',()=>dialog.showModal());
 document.getElementById('filter-close').addEventListener('click',()=>dialog.close());
 function editPrice(){
   if(!priceToFix)return;
   if(mq.matches&&!dialog.open)dialog.showModal();
   panel.open=true;
   priceToFix.focus();
   document.getElementById('listing-price-help').scrollIntoView({block:'nearest'});
   priceToFix.scrollIntoView({block:'nearest'});
 }
 document.getElementById('listing-edit-price').addEventListener('click',editPrice);
 document.getElementById('filter-apply').addEventListener('click',()=>{
   if(priceToFix)editPrice();
   else dialog.close();
 });
 dialog.addEventListener('close',()=>{
   // A delayed close event from a layout change must not steal focus.
   if(mq.matches&&!dialog.open)opener.focus();
 });
 mq.addEventListener('change',placeFilters);placeFilters();
 restore();
})();
"""

LISTING_STYLE = r"""
.sp-listing { padding-bottom:32px }.sp-listing h1 { font-size:36px; letter-spacing:-1px; overflow-wrap:anywhere }.sp-listing-intro { color:var(--sp-muted); max-width:680px; margin-top:12px!important }
.sp-listing-layout { display:grid; grid-template-columns:220px minmax(0,1fr); gap:28px; margin-top:28px; align-items:start }.sp-listing-main { min-width:0 }
.sp-listing-filters { border:1px solid var(--sp-line); border-radius:12px; padding:18px; position:sticky; top:20px }.sp-listing-filters summary { cursor:pointer; font-weight:700; min-height:44px; display:flex; align-items:center }.sp-listing-filters>div { display:grid; gap:20px; margin-top:20px }
.sp-listing label { display:grid; gap:7px; font-size:12px; color:var(--sp-muted) }.sp-listing input,.sp-listing select { min-width:0; width:100%; border:1px solid var(--sp-line); background:white; color:var(--sp-ink); border-radius:8px; min-height:44px; padding:10px; font:14px Arial,sans-serif }
/* Keep the native selector and arrow while allowing its current label to wrap. */
.sp-filter-choice { display:grid; min-width:0 }
.sp-filter-choice select,.sp-filter-choice span { grid-area:1/1 }
.sp-filter-choice select { height:100% }
.sp-filter-choice span:not(:empty) {
 display:flex; align-items:center; pointer-events:none; margin:1px 26px 1px 1px;
 padding:8px 0 8px 10px; background:white; color:var(--sp-ink); border-radius:7px;
 font:.875rem/1.35 Arial,sans-serif; overflow-wrap:anywhere; min-width:0;
}
@media(max-width:767px) { .sp-filter-choice span:not(:empty) { font-size:1rem } }
@media(max-height:300px) { .sp-filter-choice span:not(:empty) { line-height:1.25; padding-block:6px } }
@media(forced-colors:active) { .sp-filter-choice span:not(:empty) { display:none } }
.sp-listing button { border:1px solid var(--sp-line); background:white; color:var(--sp-green); border-radius:8px; padding:10px 14px; min-height:44px; cursor:pointer; font-weight:700 }.sp-listing button:hover { background:var(--sp-mint) }
.sp-listing-toolbar { display:flex; justify-content:space-between; align-items:center; gap:16px; margin-bottom:20px }.sp-listing-toolbar>p { font-size:14px; min-width:0; overflow-wrap:anywhere }.sp-listing-toolbar label { min-width:160px }
.sp-listing .sp-product-grid { grid-template-columns:repeat(3,minmax(0,1fr)) }.sp-listing .sp-home-empty h2 { font-size:22px; margin-bottom:8px }.sp-listing .sp-home-empty button { margin-top:16px }.sp-listing [hidden] { display:none!important }
@media(max-width:999px) { .sp-listing-layout { grid-template-columns:180px minmax(0,1fr); gap:18px }.sp-listing .sp-product-grid { grid-template-columns:repeat(2,minmax(0,1fr)) } }
@media(max-width:767px) { .sp-listing h1 { font-size:29px }.sp-listing-intro { font-size:14px }.sp-listing-layout { display:block; margin-top:20px }.sp-listing-filters { position:static; padding:14px; margin-bottom:18px }.sp-listing-filters summary { min-height:32px; display:flex; align-items:center }.sp-listing-toolbar { gap:12px }.sp-listing-toolbar label { min-width:145px }.sp-listing-toolbar>p { font-size:12px; overflow-wrap:anywhere } }

.sp-category-chips { display:flex; flex-wrap:wrap; gap:9px; margin:22px 0 0 }
.sp-category-chips a { display:flex; align-items:center; gap:10px; min-height:44px; padding:9px 13px; border:1px solid var(--sp-line); border-radius:8px; color:var(--sp-ink); font-size:13px; text-decoration:none }
.sp-category-chips a:hover { background:var(--sp-mint) }.sp-category-chips span { color:var(--sp-muted); font-size:11px }
.sp-listing .sp-active-filters { display:flex; flex-wrap:wrap; gap:8px; margin-bottom:14px }.sp-listing .sp-active-filters:empty { display:none }
.sp-listing .sp-active-filters button { background:var(--sp-mint); font-size:12px }
.sp-price-range { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:10px }
@media(min-width:768px) { .sp-listing .sp-card-image { height:210px; aspect-ratio:auto; flex-shrink:0 }.sp-listing .sp-card-image img { max-height:100% } }
#filter-desktop-slot { position:sticky; top:20px }
.sp-listing #filter-dialog { max-width:none; max-height:none; width:100%; height:100dvh; margin:0; padding:20px; padding-bottom:max(20px,env(safe-area-inset-bottom)); border:0; color:var(--sp-ink); background:white }
#filter-dialog[open] { display:flex; flex-direction:column }
#filter-dialog::backdrop { background:#10203b66 }
.sp-filter-heading { display:flex; flex-shrink:0; align-items:center; justify-content:space-between; gap:16px; padding-bottom:14px; border-bottom:1px solid var(--sp-line) }
.sp-filter-heading h2 { font-size:22px }.sp-filter-heading button { border:0 }
#filter-mobile-slot { overflow-y:auto; overscroll-behavior:contain; min-height:0; flex:1; padding:16px 4px 20px; scroll-padding-block:8px }
#filter-mobile-slot .sp-listing-filters>div { margin-top:0 }
#filter-mobile-slot .sp-listing-filters { border:0; padding:0; margin:0 }
#filter-mobile-slot summary { display:none }
.sp-listing #filter-apply { flex-shrink:0; width:100%; background:var(--sp-green); color:white; font-size:16px; min-height:50px }
body:has(#filter-dialog[open]) { overflow:hidden }
.sp-category-index { padding-bottom:40px }.sp-category-index>p { color:var(--sp-muted); margin-top:12px }
.sp-category-tree { list-style:none; padding:0; display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:20px; margin-top:28px }
.sp-category-tree>li { border:1px solid var(--sp-line); border-radius:12px; padding:18px }
.sp-category-tree ul { list-style:none; padding-left:15px; border-left:1px solid var(--sp-line) }
.sp-category-tree a { display:flex; align-items:center; justify-content:space-between; gap:12px; min-height:44px; color:var(--sp-ink); font-size:14px; text-decoration:none; padding:8px 0 }
.sp-category-tree a:hover { color:var(--sp-green) }.sp-category-tree small { white-space:nowrap; font-size:11px; color:var(--sp-muted) }
@media(max-width:767px) {
 .sp-category-tree { grid-template-columns:1fr }.sp-category-tree ul { padding-left:10px }
 #filter-desktop-slot { position:static }
 .sp-listing-toolbar { flex-wrap:wrap; display:grid; grid-template-columns:auto minmax(0,1fr) }
 .sp-listing-toolbar>p { grid-row:2; grid-column:1/-1 }.sp-listing-toolbar label { min-width:0 }
 .sp-filter-open { align-self:end }.sp-listing-toolbar label select { padding-right:24px }
 .sp-listing .sp-product-grid { grid-template-columns:1fr }
 .sp-listing .sp-product-card>a { display:grid; grid-template-columns:108px minmax(0,1fr); gap:4px 14px; padding:14px }
 .sp-listing .sp-card-image { grid-column:1; grid-row:1/8; align-self:center; aspect-ratio:1; height:108px; margin:0; padding:0 }
 .sp-listing .sp-product-card h3 { grid-column:2; padding:0 0 4px; margin:0; font-size:15px }
 .sp-listing .sp-product-card p,.sp-listing .sp-card-bottom { grid-column:2; margin:0 }
 .sp-listing .sp-product-category { display:none }
 .sp-listing .sp-card-confirmed { display:none }
 .sp-listing .sp-card-price { font-size:20px }
 .sp-listing .sp-card-bottom { margin-top:6px; font-size:12px }
}
"""

LISTING_STYLE += r"""
.sp-listing .sp-filter-help { font-size:13px;line-height:1.5;color:#8c321d;background:#fff4ee;border-left:3px solid #b14b2d;padding:12px;border-radius:4px;margin:0 }
.sp-listing input[aria-invalid=true] { border-color:#b14b2d }.sp-empty-actions { display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-top:20px }.sp-listing .sp-empty-actions button { margin-top:0 }.sp-empty-actions a { min-height:44px;display:inline-flex;align-items:center;color:var(--sp-green);font-size:14px }.sp-listing #listing-relax-filter,.sp-listing #listing-clear-filters:not(.sp-secondary-action),.sp-listing #listing-edit-search,.sp-listing #listing-edit-price,.sp-listing #listing-remove-criterion { background:var(--sp-green);color:white }.sp-listing #listing-relax-filter:hover,.sp-listing #listing-clear-filters:not(.sp-secondary-action):hover,.sp-listing #listing-edit-search:hover,.sp-listing #listing-edit-price:hover,.sp-listing #listing-remove-criterion:hover { background:#004c40 }
@media(max-width:767px) { .sp-listing .sp-home-empty { padding:22px 18px }.sp-empty-actions { align-items:stretch;flex-direction:column }.sp-empty-actions button { width:100% }.sp-empty-actions a { justify-content:center }.sp-listing input,.sp-listing select { font-size:16px } }
"""


LISTING_STYLE += r"""
/* Keep comparison controls compact while preserving their accessible labels. */
.sp-listing[data-category=true] .sp-product-category { display:none }
.sp-listing #filter-count:not(:empty) { display:inline-flex; align-items:center; justify-content:center; min-width:22px; height:22px; margin-left:5px; padding:0 5px; border-radius:50%; background:var(--sp-green); color:white; font-size:12px; font-variant-numeric:tabular-nums }
@media(min-width:768px) {
 .sp-listing .sp-card-image { height:180px; margin-bottom:12px }
 .sp-listing .sp-product-card h3 { padding-bottom:12px; font-size:15px }
 .sp-listing .sp-card-bottom { margin-top:12px }
}
@media(max-width:767px) {
 .sp-listing-toolbar { gap:12px; margin-bottom:16px; align-items:center }
 .sp-listing-toolbar label>span { position:absolute; width:1px; height:1px; padding:0; margin:-1px; overflow:hidden; clip:rect(0,0,0,0); white-space:nowrap; border:0 }
 .sp-listing-toolbar label { display:block }
 .sp-listing-toolbar select { padding-block:10px }
 .sp-listing .sp-filter-open { align-self:center; min-width:88px }
 .sp-listing .sp-product-card>a { padding:12px; gap:3px 12px }
 .sp-listing .sp-product-card h3 { line-height:1.35 }
 .sp-listing .sp-card-image { width:108px; max-width:100% }
 .sp-listing .sp-card-price { line-height:1.25 }
}
"""

LISTING_STYLE += r"""
/* Category roots read as destinations; deeper paths stay easy to scan. */
.sp-category-tree { align-items:start }
.sp-category-tree li { min-width:0 }
.sp-category-tree>li { padding:12px 20px 16px }
.sp-category-tree>li>a { font-size:19px;font-weight:700;line-height:1.4;padding:12px 0 }
.sp-category-tree>li>ul { margin:8px 0 0;padding-top:8px;border-top:1px solid var(--sp-line);border-left:0;padding-left:0 }
.sp-category-tree a { border-radius:6px; line-height:1.5; flex-wrap:wrap; row-gap:4px; scroll-margin-block:8px }
.sp-category-tree a>span { flex:1 1 min(100%,8em); min-width:0; overflow-wrap:anywhere }
.sp-category-tree small { font-size:.75rem; font-weight:400; max-width:100%; white-space:normal; overflow-wrap:anywhere }
.sp-category-tree a:hover { background:var(--sp-surface) }
.sp-category-tree a:focus-visible { outline:3px solid #177fc5;outline-offset:3px }
.sp-category-tree ul ul { margin:0 0 4px 4px }
@media(max-width:767px) { .sp-category-tree { gap:14px;margin-top:24px }.sp-category-tree>li { padding:10px 16px 14px }.sp-category-tree>li>a { font-size:18px } }
"""

LISTING_STYLE += r"""
.sp-listing .sp-facet-group { border:0;padding:0;margin:0;min-width:0 }
.sp-listing .sp-facet-group legend { padding:0;font-size:14px;font-weight:700;color:var(--sp-ink) }
.sp-listing .sp-facet-group>p { margin:4px 0 8px;font-size:12px;line-height:1.4;color:var(--sp-muted) }
.sp-listing .sp-facet-choice { display:flex;align-items:center;gap:10px;min-height:44px;font-size:14px;line-height:1.4;color:var(--sp-ink);cursor:pointer;border-radius:6px }
.sp-listing .sp-facet-choice:hover { background:var(--sp-surface) }
.sp-listing .sp-facet-choice input { width:20px;height:20px;min-height:20px;flex:0 0 20px;padding:0;margin:0;accent-color:var(--sp-green) }
.sp-listing .sp-facet-choice span { min-width:0;overflow-wrap:anywhere }
.sp-listing .sp-active-filters button { max-width:100%;overflow-wrap:anywhere;text-align:left }
.sp-listing #result-status[title] {
 display:-webkit-box; -webkit-box-orient:vertical; -webkit-line-clamp:2; overflow:hidden;
 line-height:1.5; overflow-wrap:anywhere;
}
"""

LISTING_STYLE += r"""
/* Many selected values must not push the mobile apply/close controls away. */
@media(max-height:480px) {
 .sp-listing #filter-dialog { padding:8px 12px max(8px,env(safe-area-inset-bottom)) }
 .sp-filter-heading { padding-bottom:4px }
 #filter-mobile-slot { padding-block:8px }
 #filter-mobile-slot .sp-listing-filters>div { gap:8px }
 .sp-listing #filter-mobile-slot .sp-filter-help { padding:6px 8px }
}
@media(min-width:768px) { .sp-listing-filters { max-height:calc(100dvh - 40px);overflow-y:auto;overscroll-behavior:contain;scroll-padding-block:8px } }
"""

# Responsive catalogue cards share the homepage card family. The filter
# column reduces the available space; grid track sizing handles that directly.
LISTING_STYLE += r"""
@media(min-width:768px) {
 .sp-listing .sp-product-grid {
  grid-template-columns:repeat(auto-fill,minmax(min(100%,clamp(210px,12.5vw,300px)),1fr));
 }
 .sp-listing .sp-card-image { height:clamp(155px,12.5vw,210px) }
 .sp-category-tree { grid-template-columns:repeat(auto-fill,minmax(min(100%,360px),1fr)) }
}
@media(max-width:767px) {
 .sp-listing .sp-product-grid { grid-template-columns:repeat(2,minmax(0,1fr)); gap:10px }
 .sp-listing .sp-product-card>a { display:flex; flex-direction:column; gap:4px; padding:10px }
 .sp-listing .sp-card-image { align-self:stretch; width:100%; aspect-ratio:auto; height:clamp(95px,30vw,150px); margin:0 0 8px; padding:4px }
 .sp-listing .sp-product-card h3 { font-size:14px; padding:0 0 6px; margin-bottom:auto }
 .sp-listing .sp-card-attributes { flex-wrap:wrap; margin:0 0 4px }
 .sp-listing .sp-card-price { font-size:20px }
 .sp-listing .sp-card-bottom { flex-wrap:wrap; gap:4px 8px; margin-top:6px; font-size:12px }
 .sp-listing .sp-card-no-price { font-size:14px }
}
"""

LISTING_STYLE += r"""
.sp-listing .sp-product-card>a { display:flex; flex-direction:column; gap:0 }
.sp-listing .sp-card-price-area { margin-top:auto }
.sp-listing .sp-stock-choice { display:flex; align-items:center; gap:9px; padding:6px 0; min-height:44px; cursor:pointer; color:var(--sp-ink) }
.sp-listing .sp-stock-choice input { width:20px; height:20px; min-height:20px; flex:0 0 20px; padding:0; margin:0; accent-color:var(--sp-green) }
.sp-more-results { text-align:center; padding:24px 0 }
.sp-more-results p { color:var(--sp-muted); margin-bottom:10px }
.sp-listing #listing-more { background:var(--sp-green); color:white; min-width:190px }
.sp-listing #listing-more:hover { background:#004c40 }
@media(max-width:767px) {
 .sp-listing .sp-product-card h3 { margin:0 0 6px; padding:0; font-size:14px }
 .sp-listing .sp-card-image { margin-bottom:10px }
 .sp-listing .sp-product-card .sp-card-price { font-size:20px }
}
"""

LISTING_STYLE += r"""
.sp-subcategory-group { margin:22px 0 0 }
.sp-subcategory-group h2 { font-size:18px; line-height:1.4; margin:0 0 10px; overflow-wrap:anywhere }
.sp-subcategory-group .sp-category-chips {
 display:grid; grid-template-columns:repeat(auto-fill,minmax(min(100%,13.5em),1fr));
 max-width:1440px; gap:10px; margin:0; font-size:.875rem; container-type:inline-size;
}
.sp-subcategory-group .sp-category-chips a { display:flex; flex-direction:column; align-items:flex-start; justify-content:center; gap:4px; background:white; min-height:64px; padding:11px 14px; border-radius:10px }
.sp-subcategory-group .sp-category-chips a { font-size:inherit; scroll-margin-block:8px }
.sp-subcategory-group .sp-category-chips span { font-size:.875em; overflow-wrap:anywhere; line-height:1.4 }
.sp-subcategory-group .sp-category-chips .sp-category-name { font-size:1em; font-weight:700; color:var(--sp-ink) }
.sp-subcategory-group .sp-category-chips a:hover { background:var(--sp-mint); border-color:var(--sp-green) }
.sp-subcategory-group .sp-category-chips a[data-show-all] span:last-child {
 color:var(--sp-green); font-weight:600; font-size:.93em;
}
.sp-listing #search-criteria button { background:#edf6f2; border-color:#c1ded3 }
@media(max-width:767px) {
 .sp-subcategory-group { margin-top:18px }
 .sp-subcategory-group .sp-category-chips { grid-template-columns:repeat(2,minmax(0,1fr)); gap:8px }
 .sp-subcategory-group .sp-category-chips a { padding:9px 10px; min-height:60px }
 @container (max-width:20em) {
  .sp-subcategory-group .sp-category-chips a { grid-column:1/-1 }
 }
}
"""
