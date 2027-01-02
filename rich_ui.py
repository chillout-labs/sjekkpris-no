"""Optional presentation components. Callers supply validated display data.

No API fields or publication decisions are inferred here. The complete-state
fixtures live exclusively in tools/preview_design.py until a data adapter exists.
"""
from html import escape as e
import json
from catalogue_media import PRODUCT_IMAGE_SIZES, image_markup
from gold_presentation import render_sources


def attributes(items):
    return '<dl class="sp-key-attributes">'+''.join(f'<div><dt>{e(k)}</dt><dd>{e(v)}</dd></div>' for k,v in items)+'</dl>' if items else ''


def variants(items):
    if not items:return ''
    return '<nav class="sp-variants" aria-label="Velg variant"><strong>Velg variant</strong><div>'+''.join(f'<a href="{e(url,quote=True)}"'+(' aria-current="page"' if selected else '')+f'>{e(label)}</a>' for label,url,selected in items)+'</div></nav>'


def gallery(images):
    slides, controls = [], []
    for image, label in images:
        markup = image_markup(image, label, sizes=PRODUCT_IMAGE_SIZES, eager=not slides)
        if not markup:
            continue
        index = len(slides)
        hidden = ' hidden' if index else ''
        slides.append(f'<div class="sp-image" data-gallery-slide{hidden}>{markup}</div>')
        thumb = image_markup(image, '', sizes='64px')
        controls.append(f'<button type="button" data-gallery-index="{index}" '
                        f'aria-label="Vis bilde {index+1}: {e(label, quote=True)}" '
                        f'aria-pressed="{str(index == 0).lower()}">{thumb}</button>')
    if not slides:
        return ''
    if len(slides) == 1:
        return slides[0]
    return (f'<div class="sp-gallery-view">{"".join(slides)}'
            f'<div class="sp-thumbnails" role="group" aria-label="Velg produktbilde">{"".join(controls)}</div>'
            f'<p class="sp-gallery-position" role="status" aria-atomic="true" data-gallery-status>Bilde 1 av {len(slides)}</p></div>')


def use_cases(items):
    if not items:return ''
    return '<section class="sp-panel sp-use-case-panel"><h2>Passer spesielt godt til</h2><div class="sp-use-cases">'+''.join(f'<article><h3>{e(title)}</h3><p>{e(text)}</p></article>' for title,text in items)+'</div></section>'


def knowledge(data):
    sections=[]
    for key,title in [('alternatives','Hva får jeg for pengene?'),('accessories','Passer til dette produktet')]:
        if data.get(key):
            sections.append(f'<section class="sp-panel" id="{key}" tabindex="-1" aria-labelledby="{key}-heading"><h2 id="{key}-heading">{title}</h2><div class="sp-value-grid">'+''.join(f'<article><h3>{e(label)}</h3><p>{e(text)}</p><a href="{e(url,quote=True)}">{e(link)} <span aria-hidden="true">→</span></a></article>' for label,text,link,url in data[key])+'</div></section>')
    if data.get('faq'):
        sections.append('<section class="sp-panel sp-faq"><h2>Vanlige spørsmål</h2>'+''.join(f'<details><summary>{e(q)}</summary><p>{e(a)}</p></details>' for q,a in data['faq'])+'</section>')
    return '<div class="sp-rich-content">'+''.join(sections)+'</div>' if sections else ''


def history(points):
    if not points:
        return ''
    if len(points) == 1:
        date, value = points[0]
        amount = format(value, ',').replace(',', ' ')
        return (f'<div class="sp-history-single"><p>Varepris uten frakt · {e(date)}</p>'
                f'<strong>{amount} kr</strong><p>Én observasjon. Prisutvikling krever flere målinger.</p></div>')
    values = [v for _, v in points]
    low, high = min(values), max(values)
    span = high - low
    coords = [(20+i*280/(len(points)-1), 130-(v-low)*100/span if span else 80)
              for i, (_, v) in enumerate(points)]
    line=' '.join(f'{x:.1f},{y:.1f}' for x,y in coords)
    # The plot spans 280 SVG units. Beyond 35 points, eight-unit markers
    # overlap. Keep the entire line and render one movable selection marker.
    dense = len(coords) > 35
    if dense:
        x, y = coords[-1]
        dots = f'<circle class="sp-point-selected" cx="{x:.1f}" cy="{y:.1f}" r="6"><title></title></circle>'
    else:
        dots = ''.join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4"><title>{e(date)}: {format(v, ",").replace(",", " ")} kr</title></circle>'
                       for (x, y), (date, v) in zip(coords, points))
    table=''.join(f'<tr><th scope="row">{e(date)}</th><td>{format(v, ',').replace(',', ' ')} kr</td></tr>' for date,v in points)
    return _history_html(low, line, dots, points, table, dense)


def _history_html(low, line, dots, points, table, dense):
    observations=e(json.dumps([[date,format(value, ',').replace(',', ' ')+' kr'] for date,value in points]),quote=True)
    latest=format(points[-1][1], ',').replace(',', ' ')
    high = max(value for _, value in points)
    if low == high:
        summary = f'<div><p>Uendret varepris i perioden</p><strong>{latest} kr</strong></div>'
        scale = ''
    else:
        lowest = format(low, ',').replace(',', ' ')
        highest = format(high, ',').replace(',', ' ')
        summary = (f'<div><p>Siste observasjon</p><strong>{latest} kr</strong></div>'
                   f'<div><p>Lavest i perioden</p><strong>{lowest} kr</strong></div>')
        scale = f'<div class="sp-chart-scale"><span>Høyest: {highest} kr</span><span>Lavest: {lowest} kr</span></div>'
    readout = (f'<output aria-live="polite"><span>{e(points[-1][0])}:</span> '
               f'<span>{latest} kr</span></output>')
    if dense:
        readout = ('<button type="button" aria-label="Forrige prisobservasjon">←</button>'
                   + readout +
                   '<button type="button" aria-label="Neste prisobservasjon">→</button>')
    table_html = f'<table><caption class="sp-sr">Varepris uten frakt per dato</caption>{table}</table>'
    if dense:
        table_html = (f'<div class="sp-history-scroll" tabindex="0" role="region" '
                      f'aria-label="Prisobservasjoner, varepris uten frakt per dato">{table_html}</div>')
    return f'''<div class="sp-history-chart" data-observations="{observations}">
<div class="sp-history-summary">{summary}</div>
<p class="sp-history-basis">Varepris uten frakt · {len(points)} observasjoner</p>
{scale}
<svg viewBox="0 0 320 155" role="img" aria-label="Prisutvikling. Velg et punkt i grafen eller bruk prisvelgeren nedenfor."><polyline points="{line}"/>{dots}</svg>
<div class="sp-history-readout" hidden>{readout}</div>
<div class="sp-chart-dates"><span>{e(points[0][0])}</span><span>{e(points[-1][0])}</span></div>
<div class="sp-history-control" hidden><label>Utforsk prisene<input type="range" min="0" max="{len(points)-1}" value="{len(points)-1}" step="1" aria-label="Velg prisobservasjon"></label></div>
<details><summary>Se alle prisobservasjoner</summary>{table_html}</details></div>'''


def product_parts(data):
    return {'summary':f'<p class="sp-product-summary">{e(data.get("summary",""))}</p>' if data.get('summary') else '',
            'attributes':attributes(data.get('attributes',[])), 'variants':variants(data.get('variants',[])),
            'gallery':gallery(data.get('gallery',[])), 'history':history(data.get('history',[])),
            'about':f'<p>{e(data["about"])}</p>' if data.get('about') else '',
            'specs': '<dl class="sp-specs">'+''.join(f'<div><dt>{e(k)}</dt><dd>{e(v)}</dd></div>' for k,v in data['specs'])+'</dl>' if data.get('specs') else '',
            'use_cases':use_cases(data.get('use_cases',[])), 'extra':knowledge(data),
            'sources':render_sources(data.get('source_notes',()))}


def product_rail(title,cards,href):
    return f'<section class="sp-discovery"><div class="sp-catalogue-heading"><h2>{e(title)}</h2><a href="{e(href,quote=True)}">Se alle</a></div><ul class="sp-product-grid sp-product-rail">'+''.join(cards)+'</ul></section>'


RICH_STYLE=r"""
.sp-image[hidden] { display:none }
.sp-gallery-view .sp-image { touch-action:pan-y pinch-zoom }
.sp-image img[hidden],.sp-image-dialog img[hidden],.sp-image-unavailable[hidden] { display:none }
.sp-image-unavailable { display:block; padding:12px; color:var(--sp-muted); font-size:14px; text-align:center }
.sp-thumbnails .sp-image-unavailable { padding:0; font-size:12px; line-height:1.25 }
.sp-image-dialog .sp-image-unavailable { grid-column:1; grid-row:1 / -1; touch-action:pan-y pinch-zoom }
.sp-product-heading { grid-column:2;grid-row:1;min-width:0 }
.sp-product-options:empty { display:none }
@media(min-width:768px) and (max-width:999px) { .sp-product-heading { grid-column:1/-1;grid-row:1 } }
@media(max-width:767px) { .sp-product-heading { display:contents }.sp-product-options { order:2; width:100% }.sp-hero .sp-winner { order:3 } }
.sp-product-summary { margin-top:16px!important; line-height:1.6 }
.sp-key-attributes {
 display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,9em),1fr));
 gap:8px; margin-top:20px!important; font-size:.875rem;
}
.sp-key-attributes>div { padding:10px 8px; border:1px solid var(--sp-line); border-radius:8px; text-align:center }
.sp-key-attributes dt { color:var(--sp-muted); font-size:.875em }
.sp-key-attributes dd { margin:4px 0 0; font-weight:700; font-variant-numeric:tabular-nums }
.sp-key-attributes dt,.sp-key-attributes dd { line-height:1.4; text-wrap:balance }
.sp-variants { margin-top:20px }.sp-variants strong { font-size:13px }.sp-variants>div { display:flex; gap:8px; flex-wrap:wrap; margin-top:8px }
.sp-variants a { padding:10px 16px; min-width:44px; min-height:44px; scroll-margin-block:10px; border:1px solid var(--sp-line); border-radius:8px; color:var(--sp-ink); text-decoration:none }
.sp-variants a[aria-current] { color:white; background:var(--sp-green); border-color:var(--sp-green) }
.sp-thumbnails { display:flex; gap:8px; margin-top:12px; overflow-x:auto }
.sp-thumbnails button { background:white; border:1px solid var(--sp-line); border-radius:8px; width:70px; height:60px; padding:5px; flex-shrink:0; cursor:pointer }
.sp-thumbnails button[aria-pressed=true] { border:2px solid var(--sp-green) }
.sp-gallery-tools { display:flex; align-items:center; justify-content:space-between; gap:8px; margin-top:12px }
.sp-gallery-tools .sp-gallery-position { color:var(--sp-muted); font-size:13px }
.sp-gallery-tools:has([data-gallery-status]) { min-height:44px }
.sp-thumbnails img { width:100%;height:100%;object-fit:contain }
.sp-rich-content { display:grid; gap:20px; margin-top:20px }.sp-use-cases,.sp-value-grid { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:20px; margin-top:20px }
.sp-use-cases article,.sp-value-grid article { padding:18px; background:var(--sp-surface); border-radius:10px; min-width:0 }
.sp-use-cases p,.sp-value-grid p { margin-top:8px!important; color:var(--sp-muted) }.sp-value-grid a { display:inline-flex; align-items:center; min-height:44px; color:var(--sp-green); margin-top:12px }
.sp-faq details { border-bottom:1px solid var(--sp-line); padding:10px 0 }.sp-faq summary { min-height:44px; padding:10px 0; cursor:pointer }.sp-faq details p { padding:0 0 16px; color:var(--sp-muted) }
.sp-history-chart { margin-top:20px }.sp-history-chart strong { font-size:26px }.sp-history-chart svg { width:100%; height:auto; margin-top:16px; overflow:visible }.sp-history-chart polyline { fill:none;stroke:var(--sp-green);stroke-width:3 }.sp-history-chart circle { fill:var(--sp-green) }
.sp-chart-dates { display:flex; justify-content:space-between; gap:8px; font-size:12px; color:var(--sp-muted); overflow-wrap:anywhere }
.sp-chart-dates span:last-child { text-align:right }.sp-history-chart summary { min-height:44px;padding:12px 0;cursor:pointer }
.sp-history-chart table { display:table; width:100%; font-size:15px; font-variant-numeric:tabular-nums }
.sp-history-chart tbody { display:table-row-group }
.sp-history-chart tbody tr { display:table-row; border:0; padding:0; background:transparent }
.sp-history-chart tbody th, .sp-history-chart tbody td {
 display:table-cell; padding:10px 8px; border-bottom:1px solid var(--sp-line);
 background:transparent; color:var(--sp-ink); overflow-wrap:anywhere;
}
.sp-history-chart tbody th { text-align:left; font-weight:400; text-wrap:balance }
.sp-history-chart tbody td { width:50%; text-align:right; font-weight:600; text-wrap:balance }
.sp-history-chart tbody td:before { display:none }
.sp-history-chart details { scroll-margin-block:8px }
.sp-history-scroll { position:relative; margin-top:8px; max-height:min(360px,55dvh); overflow-y:auto; border:1px solid var(--sp-line); border-radius:8px }
.sp-history-scroll:focus-visible { outline:3px solid #177fc5; outline-offset:2px }
.sp-history-scroll tr[aria-current] th, .sp-history-scroll tr[aria-current] td { background:var(--sp-surface); color:var(--sp-green); font-weight:700 }
.sp-history-scroll tr[aria-current] th { box-shadow:inset 3px 0 var(--sp-green) }
.sp-discovery { margin:32px 0 }.sp-catalogue-heading a { color:var(--sp-green);min-height:44px;display:inline-flex;align-items:center;white-space:nowrap }
.sp-product-rail { grid-template-columns:none!important;grid-auto-flow:column;grid-auto-columns:calc((100% - 48px)/4);overflow-x:auto;scroll-snap-type:x proximity;padding-bottom:12px }
.sp-product-rail>li { scroll-snap-align:start }.sp-editorial { display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px }.sp-editorial a { display:block;padding:24px;border:1px solid var(--sp-line);border-radius:12px;text-decoration:none;color:var(--sp-ink);background:var(--sp-surface) }.sp-editorial p { margin-top:10px!important;color:var(--sp-muted) }
@media(max-width:767px) { .sp-use-cases,.sp-value-grid,.sp-editorial { grid-template-columns:1fr }.sp-product-rail { grid-auto-columns:calc((100% - 10px)/2) }.sp-discovery .sp-catalogue-heading h2 { font-size:22px }.sp-product-summary { font-size:14px } }
"""


def search_highlights(title, explanation, cards, criteria):
    chips=''.join(f'<a href="{e(url,quote=True)}">{e(label)} <span aria-hidden="true">↗</span></a>' for label,url in criteria)
    return f'<section class="sp-home sp-search-highlights"><div><h1>{e(title)}</h1><p>{e(explanation)}</p></div><ul class="sp-product-grid">'+''.join(cards)+f'</ul><nav class="sp-category-chips" aria-label="Forståtte søkekriterier">{chips}</nav></section>'


def loading_state():
    return '<section class="sp-loading" aria-busy="true" aria-label="Laster produkter"><p role="status">Henter produkter …</p><div class="sp-skeleton-grid" aria-hidden="true">'+''.join('<div class="sp-skeleton"><span></span><i></i><i></i></div>' for _ in range(3))+'</div></section>'


def error_state(retry_url):
    return f'<section class="sp-home-empty"><h2>Vi kunne ikke hente produktene</h2><p>Prøv igjen om litt. Du kan også gå tilbake og utforske kategoriene.</p><a class="sp-cta" href="{e(retry_url,quote=True)}">Prøv igjen</a> <a href="/kategori/">Utforsk kategorier</a></section>'


RICH_STYLE += r'''
.sp-search-highlights { margin:24px 0;padding:28px;background:#f0f8f7;border-radius:16px;display:grid;grid-template-columns:minmax(180px,1fr) 3fr;gap:24px }
.sp-search-highlights h1 { font-size:30px;line-height:1.2;letter-spacing:-.8px }.sp-search-highlights>div>p { color:var(--sp-muted);line-height:1.6;margin-top:12px }.sp-search-highlights>.sp-product-grid { grid-template-columns:repeat(3,minmax(0,1fr));margin:0 }.sp-search-highlights nav { grid-column:1/-1 }
.sp-skeleton-grid { display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;margin:20px 0 }.sp-skeleton { border:1px solid var(--sp-line);padding:16px;border-radius:12px }.sp-skeleton span,.sp-skeleton i { display:block;background:#e8edf1;border-radius:8px;aspect-ratio:1.4 }.sp-skeleton i { height:16px;aspect-ratio:auto;margin-top:14px;width:85% }.sp-skeleton i:last-child { width:50% }
@media(max-width:767px) { .sp-search-highlights { display:block;padding:20px 16px }.sp-search-highlights>.sp-product-grid { display:grid;grid-template-columns:none;grid-auto-flow:column;grid-auto-columns:80%;overflow-x:auto;margin:20px 0 }.sp-search-highlights h1 { font-size:28px }.sp-skeleton-grid { grid-template-columns:repeat(2,minmax(0,1fr)) }.sp-skeleton:last-child { display:none } }
'''

RICH_STYLE += '.sp-state-gallery { padding:28px 0 }.sp-state-gallery>section { margin-top:24px }.sp-state-gallery h1 { overflow-wrap:anywhere }.sp-state-gallery a:not(.sp-cta) { color:var(--sp-green);display:inline-flex;align-items:center;min-height:44px }'

RICH_STYLE += r"""
.sp-thumbnails button:focus-visible,.sp-variants a:focus-visible,.sp-faq summary:focus-visible,.sp-history-chart summary:focus-visible,.sp-value-grid a:focus-visible,.sp-editorial a:focus-visible { outline:3px solid #177fc5;outline-offset:3px }
.sp-thumbnails { padding:8px;margin-left:-8px;scroll-padding-inline:8px }.sp-thumbnails button:hover { border-color:var(--sp-green) }.sp-variants a:hover { box-shadow:0 0 0 1px var(--sp-green) }.sp-faq summary:hover { color:var(--sp-green) }
@media(hover:hover) { .sp-editorial a:hover { border-color:var(--sp-green) } }
"""

RICH_SCRIPT = r"""
(()=>{document.querySelectorAll('[data-observations]').forEach(root=>{
const points=JSON.parse(root.dataset.observations);
const control=root.querySelector('.sp-history-control');
const readout=root.querySelector('.sp-history-readout');
const input=control.querySelector('input'), output=readout.querySelector('output');
const [previous,next]=readout.querySelectorAll('button');
const graph=root.querySelector('svg'), dots=Array.from(graph.querySelectorAll('circle'));
const line=graph.querySelector('polyline').points;
const scroll=root.querySelector('.sp-history-scroll');
const details=root.querySelector('details');
let selectedRow;
function select(){
  const index=Number(input.value), text=points[index][0]+': '+points[index][1];
  output.firstElementChild.textContent=points[index][0]+':';
  output.lastElementChild.textContent=points[index][1];
  input.setAttribute('aria-valuetext',text);
  if (dots.length===1) {
    selectedRow?.removeAttribute('aria-current');
    selectedRow=scroll.querySelector('table').rows[index];
    selectedRow.setAttribute('aria-current','true');
    previous.setAttribute('aria-disabled',String(index===0));
    next.setAttribute('aria-disabled',String(index===points.length-1));
    const point=line.getItem(index);
    dots[0].setAttribute('cx',point.x);
    dots[0].setAttribute('cy',point.y);
    dots[0].querySelector('title').textContent=text;
    return;
  }
  dots.forEach((dot,i)=>{
    dot.classList.toggle('sp-point-selected',i===index);
    dot.setAttribute('r',i===index?'6':'4');
  });
}
graph.addEventListener('click',event=>{
  // Project the tap into the SVG, including any scaling of the graph.
  const position=new DOMPoint(event.clientX,event.clientY).matrixTransform(graph.getScreenCTM().inverse());
  const first=line.getItem(0).x, last=line.getItem(points.length-1).x;
  input.value=String(Math.round((position.x-first)/(last-first)*(points.length-1)));
  select();
  readout.scrollIntoView({block:'nearest',behavior:'instant'});
});
control.hidden=false;
readout.hidden=false;
if (scroll) {
  details.addEventListener('toggle',()=>{
    if (!details.open) return;
    scroll.scrollTop=selectedRow.offsetTop-(scroll.clientHeight-selectedRow.offsetHeight)/2;
    details.scrollIntoView({block:'nearest',behavior:'instant'});
  });
  scroll.addEventListener('keydown',event=>{
    if (event.key!=='Escape') return;
    details.open=false;
    details.querySelector('summary').focus();
  });
  previous.addEventListener('click',()=>{ if (input.value!==input.min) { input.stepDown(); select(); } });
  next.addEventListener('click',()=>{ if (input.value!==input.max) { input.stepUp(); select(); } });
}
input.addEventListener('input',()=>{
  select();
  // Keep the chosen value and the active slider in view without moving focus.
  requestAnimationFrame(()=>{
    const top=readout.getBoundingClientRect().top;
    const bottom=input.getBoundingClientRect().bottom;
    if (top<0 && bottom-top<=innerHeight) {
      window.scrollBy({top:Math.floor(top),behavior:'instant'});
    } else if (bottom>innerHeight) {
      window.scrollBy({top:Math.ceil(bottom-innerHeight),behavior:'instant'});
    }
  });
});
// The browser can restore the range after the initial render on Back/Forward.
window.addEventListener('pageshow',()=>requestAnimationFrame(select));
select();
});})();
"""
RICH_STYLE += r"""
.sp-history-single { margin-top:16px; color:var(--sp-muted); font-size:14px; overflow-wrap:anywhere }
.sp-history-single strong { display:block; margin:6px 0 12px; color:var(--sp-ink); font-size:23px }
.sp-history-summary { display:flex; flex-wrap:wrap; gap:12px 16px; font-variant-numeric:tabular-nums }
.sp-history-summary>div { flex:1 1 auto; max-width:100%; overflow-wrap:anywhere }
.sp-history-summary p { font-size:12px;color:var(--sp-muted) }.sp-history-summary strong { display:block; margin-top:6px; font-size:23px; text-wrap:balance }.sp-history-basis { font-size:12px;color:var(--sp-muted);margin-top:12px!important }
.sp-history-chart { position:relative }.sp-chart-scale { display:flex; justify-content:space-between; gap:8px; margin-top:20px; font-size:11px; color:var(--sp-muted); overflow-wrap:anywhere; font-variant-numeric:tabular-nums }
.sp-chart-scale span:last-child { text-align:right }.sp-history-chart svg { margin-top:4px; cursor:pointer; touch-action:manipulation }.sp-history-chart circle.sp-point-selected { stroke:#fff;stroke-width:3;paint-order:stroke;fill:var(--sp-green) }
.sp-history-control { background:var(--sp-surface);padding:12px;border-radius:8px;margin-top:16px }.sp-history-control[hidden] { display:none }.sp-history-control label { display:block;font-size:12px;color:var(--sp-muted) }.sp-history-control input { display:block;width:100%;height:44px;margin:0;accent-color:var(--sp-green);cursor:pointer }.sp-history-control input:focus-visible { outline:3px solid #177fc5;outline-offset:2px }
.sp-history-readout:not([hidden]) {
 display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:6px;
 font-size:.875rem; container-type:inline-size;
}
.sp-history-readout output { flex:1; min-width:0; font-weight:700; font-size:inherit; min-height:20px; text-align:center; overflow-wrap:anywhere; font-variant-numeric:tabular-nums }
.sp-history-readout output span { display:inline-block; max-width:100%; text-wrap:balance }
.sp-history-readout button { flex:0 0 44px; height:44px; border:1px solid var(--sp-green); border-radius:8px; background:var(--sp-surface); color:var(--sp-green); font-size:22px; cursor:pointer }
.sp-history-readout button[aria-disabled="true"] { color:var(--sp-muted); border-color:currentColor; cursor:default }
.sp-history-readout button:focus-visible { outline:3px solid #177fc5; outline-offset:2px }
@container (max-width:17em) {
 .sp-history-readout output { order:-1; flex-basis:100%; line-height:1.1 }
}
@media(max-height:480px) {
 .sp-history-chart svg { max-height:54dvh }
 .sp-history-control { margin-top:0; padding:2px 8px }
 .sp-history-control label { line-height:1.2 }
 .sp-history-control input { scroll-margin-block-start:100px }
}
@media(max-height:260px) {
 .sp-history-control label { display:flex; align-items:center; gap:8px }
 .sp-history-control input { flex:1; min-width:0 }
}
"""


RICH_SCRIPT += r"""
(()=>{
 document.querySelectorAll('.sp-variants, .sp-tabs').forEach(nav=>{
   nav.addEventListener('focusin',event=>{
     if (event.target.matches('a:focus-visible')) {
       event.target.scrollIntoView({block:'nearest', behavior:'instant'});
     }
   });
 });
 document.querySelectorAll('.sp-tabs').forEach(nav=>{
 const links=Array.from(nav.querySelectorAll('a[href^="#"]'));
 function sync() {
   const active = links.find(link=>link.hash===location.hash);
   for (const link of links) {
     if (link === active || (!location.hash && link === links[0])) link.setAttribute('aria-current','location');
     else link.removeAttribute('aria-current');
   }
   // Native fragment navigation handles scrolling. Restore the destination
   // for direct links and history traversal without moving the viewport twice.
   if (!active) return;
   const panel = document.getElementById(active.hash.slice(1));
   panel?.focus({preventScroll:true});
   // A tall panel can be partly visible even when its heading is off screen.
   requestAnimationFrame(() => {
     if (document.activeElement !== panel) return;
     const heading = panel.querySelector('h2').getBoundingClientRect();
     const first = panel.querySelector('#price-rows tr');
     if (heading.top < 0 || heading.bottom > innerHeight ||
         (first && first.getBoundingClientRect().top >= innerHeight)) {
       panel.scrollIntoView({block:'start', behavior:'instant'});
     }
   });
 }
 window.addEventListener('hashchange',sync);
 sync();
 });
 function listenForTap(button, activate) {
   // A touch release after a swipe can arrive without a click. Prefer the
   // native click and consume a late duplicate only for the same gesture.
   let start=null, pending=0, handled=false;
   button.addEventListener('pointerdown',event=>{
     handled=false;
     start=event.pointerType==='touch' && event.isPrimary ? event : null;
   });
   button.addEventListener('pointercancel',()=>{start=null;});
   button.addEventListener('pointerup',event=>{
     if (!start || start.pointerId!==event.pointerId) return;
     const distance=Math.hypot(event.clientX-start.clientX,event.clientY-start.clientY);
     start=null;
     if (distance>12 || !button.contains(document.elementFromPoint(event.clientX,event.clientY))) return;
     pending=requestAnimationFrame(()=>{
       handled=true;
       activate();
     });
   });
   button.addEventListener('click',event=>{
     cancelAnimationFrame(pending);
     if (handled && event.detail>0) return;
     activate();
   });
 }
 function listenForSwipe(element, change) {
   // Keep vertical scrolling and pinch zoom under browser control.
   let start = null;
   element.addEventListener('pointerdown',event=>{
     start = event.pointerType==='touch' && event.isPrimary ? event : null;
   });
   element.addEventListener('pointercancel',()=>{start=null;});
   element.addEventListener('pointerup',event=>{
     if (!start || event.pointerId!==start.pointerId) return;
     const dx=event.clientX-start.clientX, dy=event.clientY-start.clientY;
     start=null;
     if (Math.abs(dx)>=48 && Math.abs(dx)>Math.abs(dy)*1.5) change(dx<0?1:-1);
   });
 }
 document.querySelectorAll('.sp-gallery-view').forEach(root=>{
   const strip=root.querySelector('.sp-thumbnails');
   const buttons=Array.from(strip.querySelectorAll('[data-gallery-index]'));
   const slides=Array.from(root.querySelectorAll('[data-gallery-slide]'));
   const position=root.querySelector('[data-gallery-status]');
   buttons.forEach((button,index)=>{
     listenForSwipe(slides[index], delta => buttons[(index+delta+buttons.length)%buttons.length].click());
     button.addEventListener('keydown',event=>{
       const targets={ArrowRight:(index+1)%buttons.length, ArrowLeft:(index+buttons.length-1)%buttons.length,
                      Home:0, End:buttons.length-1};
       if (event.altKey||event.ctrlKey||event.metaKey||!Object.hasOwn(targets,event.key)) return;
       event.preventDefault();
       const next=buttons[targets[event.key]];
       next.focus();
       next.click();
     });
     button.addEventListener('click',()=>{
       slides.forEach((slide,i)=>slide.hidden=i!==index);
       buttons.forEach((item,i)=>item.setAttribute('aria-pressed',String(i===index)));
       position.textContent='Bilde '+(index+1)+' av '+slides.length;
       // The enlarged view can change the selected thumbnail without focusing it.
       // Scroll only the strip, keeping the page behind the dialog in place.
       const bounds=strip.getBoundingClientRect();
       const thumb=button.getBoundingClientRect();
       const inset=parseFloat(getComputedStyle(strip).paddingInlineStart);
       const left=thumb.left-bounds.left-inset;
       const right=thumb.right-bounds.right+inset;
       if (left<0 || right>0) strip.scrollBy({left:left<0?left:right,behavior:'instant'});
     });
   });
 });
 document.querySelectorAll('.sp-gallery').forEach(gallery=>{
 if(!gallery.querySelector('.sp-image img'))return;
 const button=document.createElement('button');button.type='button';button.className='sp-image-expand';button.textContent='Se større bilde';
 button.setAttribute('aria-haspopup','dialog');
 const tools=document.createElement('div');
 tools.className='sp-gallery-tools';
 tools.append(button);
 const position=gallery.querySelector('[data-gallery-status]');
 if (position) tools.append(position);
 gallery.append(tools);
 const dialog=document.createElement('dialog');dialog.className='sp-image-dialog';dialog.setAttribute('aria-label','Forstørret produktbilde');
 const close=document.createElement('button');close.type='button';close.textContent='Lukk bilde';close.className='sp-image-close';
 const image=document.createElement('img'), sources=Array.from(gallery.querySelectorAll('.sp-image img'));
 function updateExpand() {
   const active=sources.find(img=>!img.parentElement.hidden);
   button.hidden=Boolean(active?.hidden);
 }
 function watchImage(img, thumbnail=false) {
   const message=document.createElement('span');
   message.className='sp-image-unavailable';
   message.textContent=thumbnail?'Bilde mangler':'Bilde kunne ikke lastes';
   if (!thumbnail) message.setAttribute('role','status');
   img.after(message);
   function setFailed(failed) {
     img.hidden=failed;
     message.hidden=!failed;
     updateExpand();
   }
   img.addEventListener('error',()=>setFailed(true));
   img.addEventListener('load',()=>setFailed(false));
   setFailed(img.complete && img.naturalWidth===0 && Boolean(img.src));
   return message;
 }
 sources.forEach(img=>watchImage(img));
 gallery.querySelectorAll('.sp-thumbnails img').forEach(img=>watchImage(img,true));
 gallery.addEventListener('click',updateExpand);
 image.referrerPolicy='no-referrer';
 image.decoding='async';
 const controls=document.createElement('div');controls.className='sp-image-controls';
 const previous=document.createElement('button'),next=document.createElement('button'),status=document.createElement('p');
 previous.type=next.type='button';previous.textContent='Forrige';next.textContent='Neste';previous.setAttribute('aria-label','Forrige bilde');next.setAttribute('aria-label','Neste bilde');
 status.setAttribute('role','status');status.setAttribute('aria-live','polite');
 controls.append(previous,status,next);controls.hidden=sources.length<2;
 let index=0;
 function show(nextIndex) {
   index=(nextIndex+sources.length)%sources.length;
   const source=sources[index];
   image.hidden=source.hidden;
   failure.hidden=!source.hidden;
   // Let the browser choose from the validated candidates for the larger view.
   image.sizes='(max-width: 767px) calc(100vw - 16px), (max-width: 1032px) calc(100vw - 66px), 966px';
   image.srcset=source.srcset;
   image.src=source.src;
   image.alt=source.alt;
   status.textContent='Bilde '+(index+1)+' av '+sources.length;
   const thumb=gallery.querySelector('[data-gallery-index="'+index+'"]');
   if(thumb)thumb.click();
 }
 listenForTap(previous,()=>show(index-1));
 listenForTap(next,()=>show(index+1));
 if (sources.length > 1) {
   dialog.addEventListener('keydown',event=>{
     const destinations = {ArrowLeft:index-1, ArrowRight:index+1, Home:0, End:sources.length-1};
     if (event.altKey||event.ctrlKey||event.metaKey||!Object.hasOwn(destinations,event.key)) return;
     event.preventDefault();
     show(destinations[event.key]);
   });
   listenForSwipe(image, delta => show(index+delta));
 }
 dialog.append(close,image,controls);document.body.append(dialog);
 const failure=watchImage(image);
 if (sources.length>1) listenForSwipe(failure, delta => show(index+delta));
 function openImage() {
   if (dialog.open || button.hidden) return;
   const active=sources.findIndex(img=>!img.closest('[hidden]'));
   show(Math.max(0,active));
   // A touch without a native click may leave focus on a previous control.
   button.focus({preventScroll:true});
   dialog.showModal();
 }
 listenForTap(button,openImage);
 listenForTap(close,()=>dialog.close());
 dialog.addEventListener('click',event=>{if(event.target===dialog){const box=dialog.getBoundingClientRect();if(event.clientX<box.left||event.clientX>box.right||event.clientY<box.top||event.clientY>box.bottom)dialog.close();}});
 dialog.addEventListener('close',()=>{
   // Native close restores focus. Only recover it if the browser left it
   // on the dialog or body, and never steal a subsequent keyboard action.
   if (document.activeElement===document.body || dialog.contains(document.activeElement)) {
     const target=button.hidden ? gallery.querySelector('[aria-pressed="true"]') : button;
     target?.focus();
   }
 });
 });
})();
"""
RICH_STYLE += r"""
.sp-product .sp-panel[id] { scroll-margin-top:20px }.sp-product .sp-panel[id]:focus { outline:none }.sp-product .sp-panel[id]:focus-visible { outline:3px solid #177fc5;outline-offset:4px }
.sp-key-attributes dt,.sp-key-attributes dd,.sp-specs dt,.sp-use-cases h3,.sp-value-grid h3 { overflow-wrap:anywhere;min-width:0 }.sp-specs div { grid-template-columns:minmax(0,1fr) minmax(0,1fr) }
.sp-image-expand,.sp-image-close { min-height:44px;padding:10px 16px;border:1px solid var(--sp-line);border-radius:8px;background:white;color:var(--sp-green);font:600 13px Arial,Helvetica,sans-serif;cursor:pointer }.sp-image-expand:focus-visible,.sp-image-close:focus-visible { outline:3px solid #177fc5;outline-offset:3px }
.sp-image-dialog { width:min(1000px,calc(100vw - 32px));max-height:calc(100dvh - 32px);padding:16px;border:1px solid var(--sp-line);border-radius:12px;background:white;color:var(--sp-ink) }.sp-image-dialog::backdrop { background:#10203bb3 }.sp-image-dialog img { display:block;width:100%;height:auto;max-height:calc(100dvh - 140px);object-fit:contain }.sp-image-close { display:block;margin-left:auto }.sp-image-expand:hover,.sp-image-close:hover { background:var(--sp-mint) }
"""

RICH_STYLE += '@media(max-width:767px) { .sp-image-dialog { width:calc(100vw - 8px);max-width:none;padding:0 }.sp-image-close { margin:8px 8px 8px auto }.sp-image-dialog img { padding:0 0 8px } }'


RICH_STYLE += r"""
.sp-image-controls { display:flex;align-items:center;justify-content:space-between;gap:16px;padding:12px 0 0 }
.sp-image-controls[hidden] { display:none }
.sp-image-controls button { min-height:44px;min-width:80px;padding:10px 16px;border:1px solid var(--sp-line);border-radius:8px;background:white;color:var(--sp-green);font:600 14px Arial,sans-serif;cursor:pointer }
.sp-image-controls button:hover { background:var(--sp-mint) }.sp-image-controls button:focus-visible { outline:3px solid #177fc5;outline-offset:2px }
.sp-image-controls p { margin:0;font:14px Arial,sans-serif;color:var(--sp-muted) }
.sp-image-dialog img { max-height:calc(100dvh - 204px); touch-action:pan-y pinch-zoom }
.sp-image-dialog:has(.sp-image-controls[hidden]) img { max-height:calc(100dvh - 132px) }
@media(max-height:450px) {
 .sp-image-dialog { padding:8px }
 .sp-image-dialog .sp-image-close { margin:0 0 4px auto }
 .sp-image-dialog img { max-height:calc(100dvh - 160px); padding:0 }
 .sp-image-dialog .sp-image-controls { padding:4px 0 0; gap:8px }
}
@media(max-height:260px) {
 .sp-image-dialog[open]:has(.sp-image-controls:not([hidden])) {
  display:grid; grid-template-columns:minmax(0,1fr) 110px; grid-template-rows:auto 1fr;
  gap:4px 8px; align-items:center; max-height:calc(100dvh - 8px); padding:4px;
 }
 .sp-image-dialog[open]:has(.sp-image-controls:not([hidden])) .sp-image-close { grid-column:2; margin:0; padding-inline:8px }
 .sp-image-dialog[open]:has(.sp-image-controls:not([hidden])) img { grid-column:1; grid-row:1 / -1; max-height:calc(100dvh - 24px) }
 .sp-image-dialog[open] .sp-image-controls { grid-column:2; flex-direction:column; gap:4px; padding:0 }
 .sp-image-dialog[open] .sp-image-controls button { width:100% }
 .sp-image-dialog[open] button:focus-visible { outline-offset:1px }
}
.sp-use-case-panel .sp-use-cases { grid-template-columns:1fr;gap:12px;margin-top:16px }
.sp-use-case-panel .sp-use-cases article { padding:14px }
.sp-value-grid { grid-template-columns:repeat(auto-fit,minmax(min(100%,240px),1fr)) }
.sp-value-grid p,.sp-use-cases p { overflow-wrap:anywhere }
.sp-value-grid article { display:flex;flex-direction:column }.sp-value-grid a { margin-top:auto;padding-top:12px }
@media(min-width:1100px) { .sp-details:has(.sp-use-case-panel) { grid-template-columns:repeat(3,minmax(0,1fr)) } }
@media(min-width:768px) and (max-width:1099px) { .sp-details>.sp-use-case-panel { grid-column:1/-1 }.sp-use-case-panel .sp-use-cases { grid-template-columns:repeat(3,minmax(0,1fr)) } }
@media(max-width:767px) { .sp-image-controls { padding:8px 12px 12px }.sp-use-case-panel .sp-use-cases { margin-top:14px }.sp-value-grid { gap:12px;margin-top:16px } }
"""

# Product readability: preserve the existing semantic offer table and price logic.
RICH_STYLE += r'''
.sp-product .sp-tabs { flex-wrap:wrap; overflow:visible; font-size:.875rem }
.sp-product .sp-tabs a {
 white-space:normal; min-height:44px; max-width:100%; display:inline-flex; align-items:center;
 font-size:inherit; line-height:1.35; overflow-wrap:anywhere; hyphens:auto; text-wrap:balance;
}
.sp-product .sp-tabs a:focus-visible { outline-offset:2px; scroll-margin-block:8px }
.sp-product .sp-offers td { overflow-wrap:anywhere; }
.sp-product .sp-offers .sp-total { font-size:20px; font-weight:750; font-variant-numeric:tabular-nums; }
.sp-product .sp-offers .sp-cta { min-height:44px; font-size:14px; padding:12px; }
.sp-product .sp-specs { container-type:inline-size }
.sp-product .sp-specs>div { padding:12px 0; border-bottom:1px solid var(--sp-line); }
.sp-product .sp-specs dt { color:var(--sp-muted); }
.sp-product .sp-specs dd { margin:0; overflow-wrap:anywhere; }
.sp-product .sp-product-summary { line-height:1.65; max-width:62ch; }
@media(max-width:700px) {
 .sp-product .sp-offers tbody tr { padding:16px; gap:12px; border-radius:14px; }
 .sp-product .sp-offers tbody th { font-size:15px; font-weight:650; }
 .sp-product .sp-offers .sp-item,.sp-product .sp-offers .sp-shipping,.sp-product .sp-offers .sp-stock { font-size:13px; line-height:1.5; }
 .sp-product .sp-offers .sp-total .sp-mobile-label { font-size:12px; }
 .sp-product .sp-note,.sp-product .sp-price-note { font-size:12px; line-height:1.5; }
 .sp-product .sp-key-attributes { gap:8px; }
 .sp-product .sp-specs>div { display:grid; grid-template-columns:1fr 1fr; gap:12px; }
}
@container (max-width:18em) {
 .sp-product .sp-specs>div { grid-template-columns:minmax(0,1fr); gap:4px }
 .sp-product .sp-specs dd { font-weight:600 }
}
'''
