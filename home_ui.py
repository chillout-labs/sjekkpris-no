"""Data-supported homepage, following the locked homepage v1 reference.

No popularity, deal, editorial, account or AI capabilities are implied.
"""
from html import escape

from product_ui import ui_icon
from catalogue_media import image_markup, category_markup


def card_image(product):
    """Optional presentation image; catalogue enrichment remains an API concern."""
    image = image_markup(product.get('image'), product.get('local_name') or 'Produktbilde',
                         sizes='(max-width: 767px) 46vw, (max-width: 1024px) 30vw, (max-width: 1599px) 240px, 320px')
    if image:
        return f'<div class="sp-card-image sp-card-photo">{image}</div>'
    return f'<div class="sp-card-image">{ui_icon("image")}<span>Bilde mangler</span></div>'


def by_store_count(products):
    """Stable browsing order. Unknown coverage follows all known counts, including zero."""
    def rank(product):
        count = product.get('_qualified_store_count')
        return -count if count is not None else 1
    return sorted(products, key=rank)


def render_product_card(product, *, base, money, day, segment, attributes=()):
    slug = segment(product['local_slug'])
    namespace = segment(product['namespace'])
    name = product.get('local_name') or product['local_slug']
    href = escape(f'{base}p/{namespace}/{slug}/', quote=True)
    price = money(product.get('lowest_item_price'))
    confirmed = day(product.get('lowest_item_price_confirmed_at'))
    qualified = product.get('_qualified_offer_count')
    count = int(product.get('offer_count') or 0) if qualified is None else qualified
    stock = product.get('_in_stock') is True
    attribute_html = ''.join(f'<div><dt class="sp-sr">{escape(label)}</dt><dd>{escape(value)}</dd></div>' for label,value in attributes if label and value)
    attribute_html = f'<dl class="sp-card-attributes">{attribute_html}</dl>' if attribute_html else ''
    offer_text = ('1 tilbud' if count == 1 else f'{count} tilbud') if count else ('Ingen kvalifiserte tilbud' if qualified is not None else 'Ingen registrerte tilbud')
    offer_label = (('1 kvalifisert tilbud' if count == 1 else f'{count} kvalifiserte tilbud') if qualified is not None
                   else ('1 registrert tilbud' if count == 1 else f'{count} registrerte tilbud'))
    stores = product.get('_qualified_store_count')
    store_data = ''
    if stores is not None:
        store_data = f' data-store-count="{stores}"'
        if stores:
            offer_text = '1 butikk' if stores == 1 else f'{stores} butikker'
            offer_label = '1 kvalifisert butikk' if stores == 1 else f'{stores} kvalifiserte butikker'
        else:
            offer_text = offer_label = 'Ingen kjøpbare tilbud'
    brand = product.get('local_brand') or ''
    return (
        f'<li data-result{store_data} data-name="{escape(name, quote=True)}" data-price="{product.get("lowest_item_price", {}).get("minor", "") if product.get("lowest_item_price") else ""}" data-brand="{escape(brand, quote=True)}" data-currency="{escape(str((product.get("lowest_item_price") or {}).get("currency") or ""), quote=True)}" data-in-stock="{str(stock).lower()}"><article class="sp-product-card"><a href="{href}">'
        f'{card_image(product)}'
        f'<h3 title="{escape(name, quote=True)}">{escape(name)}</h3>'
        + category_markup(product.get("categories"))
        + (f'<p class="sp-product-brand" title="{escape(brand, quote=True)}">{escape(brand)}</p>' if brand else '')
        + attribute_html
        + '<div class="sp-card-price-area">'
        + (f'<p class="sp-card-price-label">Laveste varepris</p><p class="sp-card-price">{escape(price)}</p><p class="sp-card-shipping">Frakt kan komme i tillegg</p>'
           if price else '<p class="sp-card-no-price">Ingen pris tilgjengelig</p>')
        + '</div>'
        + f'<div class="sp-card-bottom"><span title="{offer_label}" aria-label="{offer_label}">{offer_text}</span><span class="sp-card-action">Se produkt</span></div>'
        + (f'<p class="sp-card-confirmed">Pris bekreftet {escape(confirmed)}</p>' if price and confirmed else '')
        + '</a></article></li>'
    )


def render_home(products, *, base, money, day, segment, category_links=(), brand_section=""):
    def category_card(entry):
        name, url, *count = entry
        count_html = f'<small>{count[0]} {"produkt" if count[0] == 1 else "produkter"}</small>' if count else ''
        return f'<a href="{escape(url, quote=True)}"><span>{escape(name)}{count_html}</span>{ui_icon("arrow")}</a>'

    category_section = ('<section class="sp-home-categories" aria-labelledby="home-categories-title"><div class="sp-catalogue-heading"><h2 id="home-categories-title">Utforsk kategorier</h2><a class="sp-see-all" href="' + escape(base, quote=True) + 'kategori/">Se alle' + ui_icon("arrow") + '</a></div><nav aria-label="Utforsk kategorier">' + ''.join(category_card(entry) for entry in category_links) + '</nav></section>') if category_links else ''
    # Rank before taking the homepage sample. Keep the source and search index intact.
    cards = [render_product_card(p, base=base, money=money, day=day, segment=segment)
             for p in by_store_count(products)[:18]]
    examples = []
    if products:
        indices = list(dict.fromkeys([0, len(products) // 2, len(products) - 1]))
        for i in indices:
            p = products[i]
            href = escape(f'{base}p/{segment(p["namespace"])}/{segment(p["local_slug"])}/', quote=True)
            examples.append(f'<a class="sp-example" href="{href}">{ui_icon("search")}<span>{escape(p.get("local_name") or p["local_slug"])}</span></a>')
    examples_html = ('<div class="sp-examples"><p>Prøv for eksempel</p><div>' + ''.join(examples) + '</div></div>') if examples else ''
    catalogue = ('<ul class="sp-product-grid">' + ''.join(cards) + '</ul>') if cards else '<p class="sp-home-empty">Ingen produkter er publisert ennå.</p>'
    return f'''<div class="sp-home sp-home-front">
<section class="sp-home-hero" aria-labelledby="home-title">
<img class="sp-home-art" src="{escape(base)}assets/sjekkpris-startside.webp" alt="" width="1774" height="887" fetchpriority="high">
<div class="sp-home-hero-content">
<h1 id="home-title">Hva vil du sammenligne?</h1>
<p class="sp-home-intro">Finn produktet du ønsker, og sammenlign priser fra butikkene.</p>
<div class="sp-home-search-wrap">
<form id="home-search-form" class="sp-home-search" role="search" action="{escape(base)}search/" method="get" data-index="{escape(base)}search-index.json">
{ui_icon('search')}<input id="home-query" name="q" type="search" required autocomplete="off" placeholder="Søk etter produktnavn …" aria-label="Søk etter produktnavn" aria-describedby="home-search-help" role="combobox" aria-autocomplete="list" aria-expanded="false" aria-controls="home-suggestions">
<button type="submit" aria-label="Søk">{ui_icon('arrow')}</button></form>
<ul id="home-suggestions" class="sp-suggestions" role="listbox" aria-label="Produktforslag" hidden></ul>
</div>
<p id="home-search-help" class="sp-home-help">Søk etter produktnavn, modell eller merke.</p>
<p id="home-search-status" class="sp-sr" role="status" aria-live="polite"></p>
{examples_html}</div></section>
<section class="sp-home-trust" aria-label="Om SjekkPris">
<div>{ui_icon('search')}<p>Sammenlign priser<span>fra butikkene</span></p></div>
<div>{ui_icon('truck')}<p>Totalpris<span>når frakt er kjent</span></p></div>
<div>{ui_icon('shield')}<p>Uavhengig sammenligning<span>Du handler hos butikken</span></p></div>
</section>
{category_section}
{brand_section}
<section class="sp-catalogue" id="products" aria-labelledby="catalogue-title">
<div class="sp-catalogue-heading"><h2 id="catalogue-title">Produkter</h2><a class="sp-see-all" href="{escape(base)}search/">Se alle <span class="sp-sr">{len(products)} {'produkt' if len(products) == 1 else 'produkter'}</span>{ui_icon('arrow')}</a></div>
{catalogue}</section>
<div class="sp-home-signoff">{ui_icon('shield')}<div><strong>Smartere valg. Mer for pengene.</strong><p>Uavhengig prissammenligning. Frakt vises når den er kjent.</p></div></div>
</div><script>{HOME_SEARCH_SCRIPT}</script>'''


# Shared deterministic name/brand scoring. No guessed attributes or AI inference.
SEARCH_MATCH_SCRIPT = r"""
  const spNormalize = value => String(value || '').normalize('NFKC').toLocaleLowerCase('nb').replace(/[^\p{L}\p{N}]+/gu,' ').trim();
  // Explicit, terminal NOK item-price clauses only. Unsupported prose stays literal.
  function spParseQuery(raw) {
    const value=String(raw||'').trim();
    const match=value.match(/(?:^|\s)(under|maks(?:imum)?|over|minst)\s+(\d{1,3}(?:[ .\u00a0\u202f]\d{3})+|\d{1,9})(?:,(\d{1,2}))?\s*(?:kr|nok)\s*$/i);
    if(!match)return {term:value,price:null};
    const amount=Number(match[2].replace(/[ .\u00a0\u202f]/g,''))*100+Number((match[3]||'').padEnd(2,'0'));
    if(!Number.isSafeInteger(amount)||amount<0)return {term:value,price:null};
    return {term:value.slice(0,match.index).trim(),price:{operator:match[1].toLowerCase(),minor:amount,label:match[0].trim()}};
  }
  function spPriceMatches(minor,currency,criterion) {
    if(!criterion)return true;
    if(minor==null||minor===''||currency!=='NOK'||!Number.isFinite(Number(minor)))return false;
    const amount=Number(minor), limit=criterion.minor;
    return criterion.operator==='under'?amount<limit:criterion.operator==='over'?amount>limit:criterion.operator==='minst'?amount>=limit:amount<=limit;
  }
  function spHasModel(tokens, model) {
    for (let i=0;i<tokens.length;i++) {
      let joined='';
      for(let j=i;j<tokens.length && joined.length<model.length;j++) {
        joined+=tokens[j];
        if(joined===model)return true;
      }
    }
    return false;
  }
  function spSearchScore(name, brand, query, categories='') {
    const q=spNormalize(query), n=spNormalize(name), b=spNormalize(brand);
    if (!q) return String(query || '').trim() ? -1 : 0;
    const compact = value => value.replace(/ /g,'');
    if (n===q) return 500;
    if (compact(n)===compact(q)) return 480;
    const words=q.split(' '), phrase=' '+n+' ', tokens=n.split(' ');
    // In a multiword query, retain the boundary of a model written with
    // punctuation. AB-12/34 must not match AB-12/340 via a partial final token.
    const parts=String(query||'').normalize('NFKC').split(/\s+/);
    if(parts.length>1){
      for(const part of parts){
        if(!/[.\/_\u2010-\u2014-]/u.test(part) || !/\p{L}/u.test(part) || !/\p{N}/u.test(part))continue;
        const code=compact(spNormalize(part));
        if(code.length>=4 && !spHasModel(tokens,code))return -1;
      }
    }
    if (phrase.includes(' '+q+' ')) return 420;
    const model=compact(q);
    if (model.length>=4) {
      if(spHasModel(tokens,model))return 410;
      if (compact(n).includes(model)) return 320;
    }
    if (n.includes(q)) return 300;
    // Match a compact model alongside other words, even when its printed
    // form contains separators. A longer model is not an exact token match.
    const text=n+' '+b;
    const matchesWord=word=>text.includes(word)||
      (word.length>=4 && /\p{L}/u.test(word) && /\p{N}/u.test(word) && spHasModel(tokens,word));
    if (words.every(matchesWord)) return 200;
    const context=spNormalize(categories);
    if(words.every(word=>matchesWord(word)||context.includes(word)))return 100;
    return -1;
  }
"""

HOME_SEARCH_SCRIPT = r"""
(() => {
""" + SEARCH_MATCH_SCRIPT + r"""
  document.querySelectorAll('.sp-home-categories nav, .sp-home-hero .sp-examples>div').forEach(row => {
    row.addEventListener('focusin', event => {
      const link = event.target.closest('a');
      if (link) link.scrollIntoView({block:'nearest', inline:'nearest', behavior:'instant'});
    });
  });
  const form = document.getElementById('home-search-form');
  const input = document.getElementById('home-query');
  const list = document.getElementById('home-suggestions');
  const status = document.getElementById('home-search-status');
  let items = [], selected = -1, index = null, pending = null, version = 0;
  function feedback(message = '', visible = false) {
    status.textContent = message;
    status.className = visible ? 'sp-search-feedback' : 'sp-sr';
    if (!visible) return;
    requestAnimationFrame(() => {
      if (document.activeElement !== input || !status.classList.contains('sp-search-feedback')) return;
      const viewport = window.visualViewport;
      const top = viewport?.offsetTop || 0;
      const bottom = top + (viewport?.height || innerHeight);
      const field = form.getBoundingClientRect();
      const message = status.getBoundingClientRect();
      // A shorter suggestion list can leave the empty message below the fold.
      const shift = Math.min(message.bottom - bottom + 8, field.top - top - 8);
      if (shift > 0) window.scrollBy({top:Math.ceil(shift), behavior:'instant'});
    });
  }
  function close() {
    feedback();
    input.removeAttribute('aria-busy');
    list.hidden = true; selected = -1;
    input.setAttribute('aria-expanded', 'false');
    input.removeAttribute('aria-activedescendant');
  }
  function fitSuggestions() {
    if (list.hidden) return;
    const viewport = window.visualViewport;
    const top = viewport?.offsetTop || 0;
    const height = viewport?.height || innerHeight;
    const panel = list.getBoundingClientRect();
    const field = form.getBoundingClientRect();
    const minimum = Math.min(180, list.scrollHeight + 2, height - field.height - 24);
    const space = top + height - panel.top - 8;
    // Reveal the field and some suggestions together before scrolling inside the list.
    // A wider header can move the field above the viewport after rotation.
    const shift = Math.min(Math.max(0, minimum - space), field.top - top - 8);
    if (shift) window.scrollBy({top:shift, behavior:'instant'});
    const room = top + height - list.getBoundingClientRect().top - 8;
    list.style.setProperty('--suggestion-room', Math.max(44, Math.floor(room)) + 'px');
    if (selected >= 0) revealOption(list.children[selected]);
  }
  function revealOption(option) {
    const panel = list.getBoundingClientRect();
    const row = option.getBoundingClientRect();
    // If the whole option cannot fit, keep the start of its name visible.
    if (row.height > panel.height - 12 || row.top < panel.top + 6) list.scrollTop += row.top - panel.top - 6;
    else if (row.bottom > panel.bottom - 6) list.scrollTop += row.bottom - panel.bottom + 6;
  }
  function choose(i) {
    selected = i;
    Array.from(list.children).forEach((el, j) => el.setAttribute('aria-selected', String(i === j)));
    if (i < 0) input.removeAttribute('aria-activedescendant');
    else {
      input.setAttribute('aria-activedescendant', list.children[i].id);
      // The user may have scrolled the page since opening the suggestions.
      fitSuggestions();
    }
  }
  // A search page already has the filtered, sorted cards. Use their order and
  // prices directly, including when the separate autocomplete index is absent.
  const results = document.querySelector('.sp-listing[data-category="false"] #search-results,.sp-listing[data-brand-profile] #search-results');
  function listingSuggestions() {
    return Array.from(results.querySelectorAll('li[data-result]:not([hidden])')).slice(0,8).map(row => ({
      name: row.dataset.name,
      url: row.querySelector('a').getAttribute('href'),
      price: row.querySelector('.sp-card-price')?.textContent,
      image: row.querySelector('img')
    }));
  }
  function suggestionDetail(name, term) {
    if (name.length <= 64) return '';
    const similar = items.filter(other => other.name !== name &&
        other.name.slice(0, 48) === name.slice(0, 48));
    const words = name.split(/\s+/);
    let index = -1;
    if (similar.length) {
      // Compare all aligned names so a second difference, such as size,
      // stays visible even when the first comparison only differs in color.
      const peers = similar.map(other => other.name.split(/\s+/));
      const aligned = peers.filter(peer => peer.length === words.length);
      if (aligned.length) {
        const differences = words.filter((word, i) => aligned.some(peer => peer[i] !== word));
        const detail = differences.join(' ');
        if (differences.length > 1 && detail.length <= 16) return detail;
      }
      index = words.findIndex((word, i) => word !== peers[0][i]);
    } else if (term.length >= 3 && term.length <= 16) {
      // Keep an exact two-word variant visible after narrowing the list.
      if (term.includes(' ')) {
        for (let i = 1; i < words.length; i++) {
          const pair = words.slice(i - 1, i + 1).join(' ');
          if (pair.length <= 16 && spNormalize(pair) === term) return pair;
        }
      }
      const model = term.replaceAll(' ', '');
      index = words.findIndex(word => spNormalize(word).replaceAll(' ', '') === model);
    }
    if (index > 0 && words[index].length <= 16) {
      const context = words.slice(index - 1, index + 1).join(' ');
      return context.length <= 16 ? context : words[index];
    }
    if (!similar.length && !(term.length >= 3 && term.length <= 16 && spNormalize(name).endsWith(term))) return '';
    const tail = [...name].slice(-16).join('');
    return tail.includes(' ') ? tail.slice(tail.indexOf(' ') + 1) : tail;
  }
  function openSuggestion(item) {
    // Only remember the selected link in this history entry. On result pages
    // the query is already in the URL, while the home field has no query URL.
    const state = {...history.state, suggestion:{url:item.url, query:results ? null : input.value}};
    if (state.listing) state.listing = {...state.listing, product:null};
    history.replaceState(state, '');
    window.location.href = item.url;
  }
  async function suggest(initial = null) {
    const request = ++version, query = input.value.trim().toLocaleLowerCase('nb');
    close(); list.replaceChildren(); items = [];
    if (!query) return;
    if (!results && !index) { feedback('Henter produktforslag …', true); input.setAttribute('aria-busy', 'true'); }
    try {
      const parsed = spParseQuery(query);
      if (results) {
        items = listingSuggestions();
      } else {
        if (!pending) pending = fetch(form.dataset.index).then(r => {
          if (!r.ok) throw new Error('Search index unavailable');
          return r.json();
        }).then(data => {
          if (!Array.isArray(data)) throw new Error('Invalid search index');
          return data;
        }).catch(error => { pending = null; throw error; });
        index = index || await pending;
        if (request !== version || document.activeElement !== input) return;
        input.removeAttribute('aria-busy');
        items = index.filter(p => typeof p.name === 'string' && typeof p.url === 'string' &&
          p.url.startsWith('/') && !p.url.startsWith('//') && !p.url.includes('\\'))
          .filter(p=>spPriceMatches(p.price_minor,p.currency,parsed.price))
          .map(p=>({p,score:spSearchScore(p.name,p.brand,parsed.term,p.category_terms)})).filter(x=>x.score>=0)
          .sort((a,b)=>b.score-a.score||a.p.name.localeCompare(b.p.name,'nb'))
          .slice(0,8).map(x=>x.p);
      }
      const term = spNormalize(parsed.term);
      items.forEach((p, i) => {
        const li = document.createElement('li');
        li.id = 'home-option-' + i; li.role = 'option';
        li.setAttribute('aria-selected', 'false');
        const picture=document.createElement('span');picture.className='sp-suggestion-image';picture.setAttribute('aria-hidden','true');
        const source=results ? p.image : Array.from(document.querySelectorAll('.sp-product-card>a')).find(a=>a.getAttribute('href')===p.url)?.querySelector('img');
        if(source){const img=document.createElement('img');img.src=source.currentSrc||source.src;img.alt='';img.referrerPolicy='no-referrer';img.addEventListener('error',()=>img.remove());picture.append(img);}
        const text=document.createElement('span');text.className='sp-suggestion-copy';
        const name=document.createElement('span');
        name.textContent=p.name;
        name.title=p.name;
        text.append(name);
        const detail = suggestionDetail(p.name, term);
        if (detail) {
          const ending = document.createElement('small');
          ending.setAttribute('aria-hidden', 'true');
          ending.dataset.nameEnding = detail;
          text.append(ending);
        }
        if(p.price){const price=document.createElement('strong');price.textContent=p.price; text.append(price);}
        li.append(picture,text);
        li.addEventListener('mousedown', e => e.preventDefault());
        li.addEventListener('click', () => openSuggestion(p));
        list.append(li);
      });
      list.hidden = !items.length;
      fitSuggestions();
      input.setAttribute('aria-expanded', String(items.length > 0));
      // The results page has its own live status and recovery controls.
      // A second visible message would move those controls when the field blurs.
      if (items.length) feedback(items.length + ' produktforslag. Bruk piltastene for å velge.');
      else if (!results) feedback('Ingen produktforslag. Prøv et annet produktnavn, eller trykk Søk.', true);
      if (items.length && initial !== null) {
        const position = initial === 'first' ? 0 : initial === 'last' ? items.length - 1 :
          items.findIndex(item => item.url === initial);
        if (position >= 0) choose(position);
      }
    } catch (_) {
      if (request === version) {
        input.removeAttribute('aria-busy');
        feedback('Produktforslag kunne ikke lastes. Trykk Søk for å se treffene, eller skriv videre for å prøve igjen.', true);
      }
    }
  }
  (window.visualViewport || window).addEventListener('resize', fitSuggestions);
  if (results) addEventListener('popstate', close);
  addEventListener('pageshow', event => {
    const saved = history.state?.suggestion;
    if (!saved || (!event.persisted && performance.getEntriesByType('navigation')[0]?.type !== 'back_forward')) return;
    if (!results && typeof saved.query === 'string') input.value = saved.query;
    if (!input.value.trim()) return;
    input.focus();
    suggest(saved.url);
  });
  function forgetSuggestion() {
    if (history.state?.suggestion) history.replaceState({...history.state, suggestion:null}, '');
  }
  input.addEventListener('compositionstart', () => {
    ++version;
    close();
    list.replaceChildren();
    items = [];
  });
  function updateSuggestions(event) {
    if (event.isComposing) return;
    forgetSuggestion();
    if (document.activeElement === input) suggest();
  }
  input.addEventListener('input', updateSuggestions);
  input.addEventListener('compositionend', updateSuggestions);
  input.addEventListener('focus', () => { if (input.value.trim()) suggest(); });
  input.addEventListener('blur', () => { ++version; close(); });
  input.addEventListener('keydown', e => {
    if (e.isComposing || e.ctrlKey || e.altKey || e.metaKey || e.shiftKey) return;
    if (e.key === 'Escape') {
      e.preventDefault();
      if (!list.hidden) e.stopPropagation();
      forgetSuggestion();
      ++version;
      close();
      return;
    }
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      if (!input.value.trim()) return;
      e.preventDefault();
      const down = e.key === 'ArrowDown';
      if (list.hidden) suggest(down ? 'first' : 'last');
      else if (!down && selected < 0) choose(items.length - 1);
      else choose(down ? Math.min(selected + 1, items.length - 1) : Math.max(selected - 1, -1));
      return;
    }
    if (list.hidden || !items.length) return;
    if (e.key === 'Enter' && selected >= 0) { e.preventDefault(); openSuggestion(items[selected]); }
  });
  form.addEventListener('submit', e => {
    if (!input.value.trim()) { e.preventDefault(); input.focus(); }
    else if (results) close();
  });
})();
"""


HOME_STYLE = r"""
.sp-home { color:var(--sp-ink); font:15px/1.55 Arial,Helvetica,sans-serif }
.sp-home h1,.sp-home h2,.sp-home h3,.sp-home p { margin:0 }
.sp-home-hero { position:relative; isolation:isolate; text-align:left; background:#f1f5f6; padding:56px 32px; margin:0 -28px; min-height:420px }
.sp-home-art { position:absolute; inset:0; width:100%; height:100%; object-fit:cover; object-position:center; z-index:-2 }
.sp-home-hero::before { content:""; position:absolute; inset:0; background:linear-gradient(90deg,#f3f7faed 0%,#f3f7fad9 33%,#f3f7fa00 62%); z-index:-1 }
.sp-home-hero-content { width:49%; max-width:570px }
.sp-home-hero .sp-examples>div { justify-content:flex-start }
.sp-home h1 { font-size:44px; line-height:1.13; letter-spacing:-1.5px; font-weight:750 }
.sp-home-intro { font-size:17px; margin-top:12px!important }
.sp-home-search-wrap { position:relative; max-width:800px; margin:26px auto 0; text-align:left }
.sp-home-search { display:flex; align-items:center; gap:14px; padding:7px 8px 7px 20px; border:1.5px solid var(--sp-green); border-radius:36px; background:#fff; box-shadow:0 3px 12px #00645412; min-height:66px }
.sp-home-search>svg { width:27px; height:27px; color:var(--sp-ink) }
.sp-home-search input { flex:1; width:100%; min-width:0; height:48px; padding:0; font:16px Arial,Helvetica,sans-serif; color:var(--sp-ink); background:none; border:0 }
.sp-home-search input:focus-visible { outline:0 }.sp-home-search:focus-within { outline:3px solid #177fc5; outline-offset:3px }
.sp-home-search button { display:flex; align-items:center; justify-content:center; flex-shrink:0; width:48px; height:48px; border-radius:50%; border:0; background:var(--sp-green); color:#fff; cursor:pointer }
.sp-home-search button:hover { background:#004c40 }
.sp-home .sp-home-help { margin-top:11px; font-size:12px; color:var(--sp-muted) }
.sp-examples { margin:18px auto 0; max-width:900px }.sp-examples>p { font-size:12px; color:var(--sp-muted); margin-bottom:8px }.sp-examples>div { display:flex; flex-wrap:wrap; justify-content:center; gap:8px }
a.sp-example { display:flex; align-items:center; gap:7px; min-height:44px; max-width:100%; padding:7px 13px; border:1px solid #dce9ef; border-radius:24px; background:#fff; color:var(--sp-ink); font-size:12px; text-decoration:none }
.sp-example span { overflow-wrap:anywhere }.sp-example svg { width:15px; height:15px }.sp-example:hover { border-color:var(--sp-green); background:var(--sp-mint) }
.sp-suggestions { position:absolute; top:calc(100% + 8px); left:0; right:0; z-index:20; max-height:min(360px,var(--suggestion-room,100dvh)); overflow-y:auto; background:#fff; border:1px solid var(--sp-line); border-radius:12px; padding:6px; margin:0; list-style:none; box-shadow:0 10px 30px #10203b14 }
.sp-search-feedback { margin:10px 0 0; padding:12px 16px; border:1px solid var(--sp-line); border-radius:12px; background:#fff; color:var(--sp-ink); font-size:14px; line-height:1.5; text-align:left; overflow-wrap:anywhere }
.sp-suggestions[hidden] { display:none }.sp-suggestions li { padding:13px 12px; min-height:44px; border-radius:7px; overflow-wrap:anywhere; cursor:pointer }.sp-suggestions li[aria-selected=true],.sp-suggestions li:hover { background:var(--sp-mint); color:var(--sp-green) }
.sp-home-trust { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:24px; padding:20px 26px; background:#f0faf8; border-radius:18px; margin:20px 0 32px }
.sp-home-trust>div { display:flex; align-items:center; gap:14px }.sp-home-trust svg { width:28px; height:28px; color:var(--sp-green) }.sp-home-trust p { font-size:13px }.sp-home-trust span { display:block; color:var(--sp-muted); font-size:12px }
.sp-catalogue-heading { display:flex; align-items:baseline; justify-content:space-between; gap:16px; margin-bottom:18px }.sp-catalogue-heading h2 { font-size:26px; letter-spacing:-.5px }.sp-catalogue-heading>span { font-size:13px; color:var(--sp-muted) }
.sp-product-grid { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:16px; list-style:none; margin:0; padding:0 }.sp-product-grid>li { min-width:0 }
.sp-product-card { height:100%; border:1px solid var(--sp-line); border-radius:12px; background:#fff; overflow:hidden; box-shadow:0 2px 5px #10203b03 }
.sp-product-card>a { display:flex; flex-direction:column; height:100%; padding:14px; color:var(--sp-ink); text-decoration:none }.sp-product-card:hover { border-color:#9bbeb5 }.sp-product-card>a:focus-visible { outline-offset:-4px }
.sp-card-image { aspect-ratio:1.45; background:var(--sp-surface); border-radius:8px; display:flex; align-items:center; justify-content:center; flex-direction:column; gap:8px; color:var(--sp-muted); font-size:11px; margin-bottom:14px }.sp-card-image svg { width:35px; height:35px; color:#91a1b5 }
.sp-product-card h3 { font-size:16px; line-height:1.35; overflow-wrap:anywhere; margin-bottom:auto; padding-bottom:16px }.sp-home .sp-card-price-label { font-size:11px; color:var(--sp-muted) }.sp-home .sp-card-price { font-size:23px; line-height:1.3; font-weight:700; font-variant-numeric:tabular-nums }.sp-home .sp-card-shipping { font-size:11px; color:var(--sp-muted); margin-top:3px }.sp-card-no-price { font-size:18px; color:var(--sp-muted) }
.sp-card-bottom { display:flex; align-items:center; justify-content:space-between; color:var(--sp-green); font-size:13px; margin-top:15px }.sp-card-bottom svg { width:18px; height:18px }.sp-home .sp-card-confirmed { color:var(--sp-muted); font-size:10px; margin-top:7px }
.sp-home-empty { border:1px solid var(--sp-line); border-radius:12px; padding:32px; color:var(--sp-muted) }
.sp-home-signoff { display:flex; align-items:center; gap:18px; padding:22px 26px; margin:32px 0 8px; background:var(--sp-mint); border-radius:12px; color:var(--sp-green) }.sp-home-signoff>svg { width:32px; height:32px }.sp-home-signoff strong { font-size:16px }.sp-home-signoff p { font-size:12px; color:var(--sp-muted); margin-top:4px }
.sp-home :focus-visible { outline:3px solid #177fc5; outline-offset:3px }
@media(min-width:768px) and (max-width:999px) { .sp-product-grid { grid-template-columns:repeat(3,minmax(0,1fr)) }.sp-home h1 { font-size:38px }.sp-home-trust { gap:16px; padding:18px } }
@media(max-width:767px) {
 .sp-home-hero { display:flex; flex-direction:column; margin:0 -16px; padding:28px 16px 24px; text-align:left; min-height:0; background:#f3f7fa }
 .sp-home-hero::before { display:none }.sp-home-hero-content { width:100%; max-width:none }.sp-home-art { display:none; position:static; order:2; z-index:auto; width:calc(100% + 32px); max-width:none; height:150px; margin:20px -16px 0; object-position:right center }.sp-home h1 { font-size:32px; line-height:1.1; letter-spacing:-.9px; max-width:310px }.sp-home .sp-home-intro { font-size:14px; margin-top:10px!important; max-width:330px }
 .sp-home-search-wrap { margin-top:20px }.sp-home-search { gap:8px; min-height:58px; padding:5px 5px 5px 13px }.sp-home-search input { font-size:16px; height:44px }.sp-home-search>svg { width:21px; height:21px }.sp-home-search button { width:44px; height:44px }.sp-home .sp-home-help { font-size:11px }
 .sp-examples { margin-top:16px }.sp-examples>div { justify-content:flex-start; gap:7px }.sp-example { font-size:11px!important; padding:6px 10px!important }
 .sp-home-trust { display:none }.sp-catalogue { margin-top:24px }.sp-catalogue-heading { margin-bottom:14px }.sp-catalogue-heading h2 { font-size:23px }.sp-catalogue-heading>span { font-size:12px }
 .sp-product-grid { grid-template-columns:repeat(2,minmax(0,1fr)); gap:10px }.sp-product-card>a { padding:10px }.sp-card-image { aspect-ratio:1.25; margin-bottom:11px }.sp-product-card h3 { font-size:14px; padding-bottom:12px }.sp-home .sp-card-price { font-size:20px }.sp-card-bottom { font-size:12px; margin-top:12px }
 .sp-home-signoff { padding:18px 14px; gap:12px; margin-top:24px }.sp-home-signoff strong { font-size:14px }.sp-home-signoff p { font-size:11px }
}
"""

HOME_STYLE += r"""
.sp-card-photo { background:white; padding:8px }
.sp-card-photo img { width:100%; height:100%; min-height:0; object-fit:contain }
.sp-product-grid>li[hidden] { display:none }
"""

HOME_STYLE += r"""
.sp-suggestions li { display:flex; gap:12px; align-items:center }
.sp-suggestion-image { width:48px; height:48px; flex-shrink:0; border-radius:6px; background:var(--sp-surface) }
.sp-suggestion-image img { width:100%; height:100%; object-fit:contain; background:white }
.sp-suggestion-copy { min-width:0; display:grid; gap:4px; font-size:.875rem; line-height:1.35 }
.sp-suggestion-copy>span {
 display:-webkit-box; -webkit-box-orient:vertical; -webkit-line-clamp:3;
 overflow:hidden; overflow-wrap:anywhere;
}
.sp-suggestion-copy:has([data-name-ending])>span { -webkit-line-clamp:1 }
.sp-suggestion-copy [data-name-ending] { font:inherit; font-weight:600; overflow-wrap:anywhere }
.sp-suggestion-copy [data-name-ending]::before { content:"… " attr(data-name-ending) }
.sp-suggestion-copy strong { font-size:.8125rem; color:var(--sp-green) }
.sp-home-categories { margin:36px 0 }
.sp-home-categories h2 { font-size:26px; letter-spacing:-.5px; margin-bottom:18px }
.sp-home-categories nav { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:12px }
.sp-home-categories nav a { display:flex; align-items:center; justify-content:space-between; gap:16px; min-height:64px; border:1px solid var(--sp-line); border-radius:10px; padding:16px; text-decoration:none; color:var(--sp-ink) }
.sp-home-categories nav a:hover { background:var(--sp-mint); border-color:var(--sp-green) }
.sp-home-categories svg { width:20px; height:20px; flex-shrink:0; color:var(--sp-green) }
@media(max-width:767px) { .sp-home-categories nav { grid-template-columns:1fr }.sp-home-categories h2 { font-size:23px } }
"""


def render_header_search(base, *, profile_url=None):
    base=escape(base,quote=True)
    action=escape(profile_url,quote=True) if profile_url else base+'search/'
    label='Søk i dette merket' if profile_url else 'Søk etter produktnavn'
    placeholder='Søk i dette merket …' if profile_url else 'Søk etter produkter …'
    return f'''<div class="sp-header-search-wrap"><form id="home-search-form" class="sp-search" role="search" action="{action}" method="get" data-index="{base}search-index.json">
{ui_icon('search')}<input id="home-query" name="q" type="search" autocomplete="off" aria-label="{label}" placeholder="{placeholder}" required role="combobox" aria-autocomplete="list" aria-expanded="false" aria-controls="home-suggestions">
<button type="submit" aria-label="Søk">{ui_icon('arrow')}</button></form>
<ul id="home-suggestions" class="sp-suggestions" role="listbox" aria-label="Produktforslag" hidden></ul><p id="home-search-status" class="sp-sr" role="status" aria-live="polite"></p></div>'''


HOME_STYLE += r"""
.sp-header-search-wrap { position:relative;flex:1;min-width:0;max-width:580px;margin-left:auto }.sp-header-search-wrap .sp-search { max-width:none;margin:0;width:100% }.sp-header-search-wrap .sp-suggestions { color:var(--sp-ink);font:14px/1.4 Arial,Helvetica,sans-serif;max-height:min(420px,60vh,var(--suggestion-room,100dvh));overscroll-behavior:contain }.sp-header-search-wrap .sp-suggestion-copy strong { color:var(--sp-ink) }
.sp-suggestion-image:empty { display:flex;align-items:center;justify-content:center;color:var(--sp-muted) }.sp-suggestion-image:empty::after { content:'▧';font-size:22px }
@media(max-width:767px) { .sp-header-search-wrap { order:2;flex:0 0 100%;max-width:none;width:100%;margin:0 }.sp-header-search-wrap .sp-search { flex:auto }.sp-header-search-wrap .sp-suggestions { max-height:min(55vh,var(--suggestion-room,100dvh)) }.sp-header-search-wrap input { font-size:16px } }
@media(max-height:360px) {
 .sp-header-search-wrap .sp-suggestions { max-height:min(360px,var(--suggestion-room,100dvh)) }
 .sp-suggestions li { padding:8px;gap:8px }
 .sp-suggestion-image { width:32px;height:32px }
 .sp-suggestion-copy { font-size:.8125rem; gap:2px }
 .sp-suggestion-copy>span { -webkit-line-clamp:2; line-height:1.25 }
 .sp-suggestions li:has([data-name-ending]) { padding-block:6px }
 .sp-suggestion-copy [data-name-ending] { line-height:1.15 }
}
"""


SHELL_SCRIPT=r"""
(()=>{
 const rail=document.querySelector('.sp-category-nav');
 const sources={
   rail:'.sp-category-nav a',
   brands:'.sp-brand-discovery a,[data-brand-ancestor]',
   tree:'.sp-category-tree a',
   trail:'.sp-product .sp-breadcrumb a',
   category:'[data-category-ancestor],[data-child-slug],[data-sibling-controls]'
 };
 const current=rail?.querySelector('[aria-current]');
 if(current?.getClientRects().length){
   const row=current.parentElement;
   const box=current.getBoundingClientRect(), area=row.getBoundingClientRect();
   if(box.right>area.right)row.scrollLeft+=box.right-area.right+8;
   else if(box.left<area.left)row.scrollLeft-=area.left-box.left+8;
 }
 function rememberLink(event,navigationSource){
   const link=event.currentTarget;
   if(event.defaultPrevented||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
   const state={...history.state,navigationLink:link.getAttribute('href'),navigationSource,suggestion:null};
   if(state.listing)state.listing={...state.listing,product:null};
   history.replaceState(state,'');
 }
 for(const [source,selector] of Object.entries(sources)){
   document.querySelectorAll(selector).forEach(link=>{
     link.addEventListener('click',event=>rememberLink(event,source));
   });
 }
 addEventListener('pageshow',event=>{
   if(!event.persisted&&performance.getEntriesByType('navigation')[0]?.type!=='back_forward')return;
   const href=history.state?.navigationLink;
   if(!href)return;
   const source=history.state.navigationSource;
   history.replaceState({...history.state,navigationLink:null,navigationSource:null},'');
   const selector=Object.hasOwn(sources,source)?sources[source]:sources.rail+','+sources.brands;
   const links=document.querySelectorAll(selector);
   const link=Array.from(links).find(a=>a.getAttribute('href')===href);
   if(link?.getClientRects().length)requestAnimationFrame(()=>{
     link.focus({preventScroll:true});
     const box=link.getBoundingClientRect();
     if(box.top<6||box.bottom>innerHeight-6){
       link.scrollIntoView({block:box.height>innerHeight?'start':'center',inline:'nearest',behavior:'instant'});
     }
   });
 });
 if(!rail)return;
 const links=Array.from(rail.querySelectorAll('a'));
 rail.addEventListener('focusin',event=>{
   event.target.scrollIntoView({block:'nearest',inline:'nearest',behavior:'instant'});
 });
 rail.addEventListener('keydown',event=>{
   if(event.defaultPrevented||event.altKey||event.ctrlKey||event.metaKey||event.shiftKey)return;
   const index=links.indexOf(event.target);
   if(index<0)return;
   const destinations={ArrowLeft:Math.max(0,index-1),ArrowRight:Math.min(links.length-1,index+1),
                       Home:0,End:links.length-1};
   if(!Object.hasOwn(destinations,event.key))return;
   event.preventDefault();
   links[destinations[event.key]].focus();
 });
})();
(()=>{document.querySelectorAll('.sp-menu').forEach(menu=>{
const trigger=menu.querySelector('summary');
menu.addEventListener('keydown',event=>{if(event.key==='Escape'&&menu.open){event.preventDefault();menu.open=false;trigger.focus();}});
document.addEventListener('click',event=>{if(menu.open&&!menu.contains(event.target))menu.open=false;});
menu.addEventListener('focusout',()=>{setTimeout(()=>{if(!menu.contains(document.activeElement))menu.open=false;},0);});
});})();
"""
HOME_STYLE += '.sp-menu nav { z-index:40 }.sp-menu summary:focus-visible,.sp-menu nav a:focus-visible { outline:3px solid #177fc5;outline-offset:2px }.sp-menu nav a { text-decoration:none;min-height:44px }'

SHELL_SCRIPT += r"""
(()=>{
 const toggle=document.querySelector('.sp-mobile-search-toggle');
 const panel=document.getElementById('product-header-search');
 if(!toggle||!panel)return;
 const input=panel.querySelector('input');
 const mobile=matchMedia('(max-width:767px)');
 function setSearchOpen(open){
   document.body.classList.toggle('sp-search-open',open);
   toggle.setAttribute('aria-expanded',String(open));
   toggle.setAttribute('aria-label',open?'Lukk søk':'Åpne søk');
 }
 function closeSearch(){setSearchOpen(false);toggle.focus();}
 toggle.addEventListener('click',event=>{
   event.preventDefault();
   if(document.body.classList.contains('sp-search-open')){closeSearch();return;}
   setSearchOpen(true);
   input.focus();
 });
 panel.addEventListener('keydown',event=>{if(event.key==='Escape'&&mobile.matches)closeSearch();});
 // A breakpoint can hide a focused control before the media change fires.
 let focused=null;
 for(const control of [toggle,panel]){
   control.addEventListener('focusin',event=>{focused=event.target;});
   control.addEventListener('focusout',event=>{
     if(event.target.getClientRects().length)focused=null;
   });
 }
 mobile.addEventListener('change',()=>{
   if(mobile.matches&&panel.contains(focused)){
     setSearchOpen(true);
     focused.focus();
   }else if(!mobile.matches){
     setSearchOpen(false);
     if(focused===toggle)input.focus();
   }
 });
})();
"""

HOME_STYLE += r"""
/* Homepage discovery follows the compact horizontal rows in reference B002. */
.sp-home-front .sp-catalogue>.sp-product-grid,
.sp-home-front .sp-product-rail { display:grid; grid-auto-flow:column; grid-template-columns:none; grid-auto-columns:calc((100% - 48px)/4); gap:16px; overflow-x:auto; scroll-snap-type:x proximity; padding:4px 4px 12px; margin:0 -4px; scroll-padding:4px }
.sp-home-front .sp-product-grid>li { scroll-snap-align:start }
.sp-home-front .sp-product-card>a { padding:12px }
.sp-home-front .sp-card-image { height:140px; aspect-ratio:auto; flex-shrink:0; margin-bottom:12px }
.sp-home-front .sp-product-card h3 { font-size:14px; padding-bottom:8px; line-height:1.35 }
.sp-home-front .sp-product-category { display:none }
.sp-home-front .sp-product-brand { font-size:11px; margin-bottom:8px }
.sp-home-front .sp-card-price { font-size:21px }
.sp-home-front .sp-card-bottom { margin-top:10px }
.sp-home-front .sp-catalogue-heading a { display:inline-flex; align-items:center; justify-content:flex-end; gap:6px; min-height:44px; flex-shrink:0; font-size:13px; color:var(--sp-green); text-decoration:none }
.sp-home-front .sp-catalogue-heading a:hover { text-decoration:underline }
.sp-home-front .sp-catalogue-heading a svg { width:18px; height:18px }
.sp-home-front .sp-home-categories { margin-top:32px }
@media(max-width:767px) {
 .sp-home-front .sp-catalogue>.sp-product-grid,
 .sp-home-front .sp-product-rail { grid-auto-columns:calc((100% - 10px)/2); gap:10px }
 .sp-home-front .sp-card-image { height:110px; margin-bottom:10px }
 .sp-home-front .sp-product-card>a { padding:10px }
 .sp-home-front .sp-product-card h3 { font-size:13px; padding-bottom:6px }
 .sp-home-front .sp-card-price { font-size:20px }
 .sp-home-front .sp-product-brand { font-size:11px; margin-bottom:6px }
 .sp-home-front .sp-catalogue-heading { gap:10px; margin-bottom:10px }
 .sp-home-front .sp-catalogue-heading h2 { font-size:22px }
 .sp-home-front .sp-home-categories { margin-top:24px }
}
"""


HOME_STYLE += r"""
/* Compact discovery navigation follows the locked homepage proportions. */
.sp-home-categories .sp-catalogue-heading h2 { margin:0 }
.sp-home-categories nav { display:flex; gap:12px; overflow-x:auto; padding:4px 4px 12px; scroll-padding-inline:4px; overscroll-behavior-x:contain }
.sp-home-categories nav a { flex:0 0 auto; max-width:240px; min-height:48px; padding:12px 16px; border-radius:24px; background:var(--sp-mint); border-color:transparent; font-size:14px }
.sp-home-categories nav a span { overflow-wrap:anywhere }
.sp-home-categories nav a:hover { border-color:var(--sp-green) }
.sp-home-categories nav a:focus-visible { outline-offset:0 }
@media(max-width:767px) {
 .sp-home-hero .sp-examples>div { flex-wrap:nowrap; overflow-x:auto; padding:4px 4px 10px; scroll-padding-inline:4px; overscroll-behavior-x:contain }
 .sp-home-hero a.sp-example { flex:0 0 auto; max-width:250px; border-radius:16px }
 .sp-home-hero .sp-example svg { flex-shrink:0 }
 .sp-home-hero .sp-examples { margin-top:12px }
 .sp-home-categories nav { gap:8px }
 .sp-home-categories nav a { max-width:210px; font-size:13px; padding:10px 14px }
 .sp-home-categories .sp-catalogue-heading { align-items:center; gap:8px }
 .sp-home-categories .sp-catalogue-heading h2 { font-size:22px }
}
"""

HOME_STYLE += """
.sp-product-card>a>* { min-width:0 }
.sp-product-card .sp-product-brand,.sp-product-card .sp-product-category,.sp-product-card .sp-card-no-price,.sp-product-card .sp-card-confirmed { overflow-wrap:anywhere;line-height:1.5 }
.sp-product-card .sp-card-bottom { gap:12px }
.sp-product-card .sp-card-bottom svg { flex-shrink:0 }
.sp-product-card .sp-card-price { overflow-wrap:anywhere }
.sp-product-card .sp-card-no-price { font-size:15px }
"""


def render_not_found(base):
    return ('<section class="sp-not-found" aria-labelledby="not-found-title">'
            + ui_icon('search') + '<p class="sp-error-code">404 · Siden finnes ikke</p>'
            + '<h1 id="not-found-title">La oss finne veien videre</h1>'
            + '<p>Lenken kan være feil, eller siden kan ha blitt flyttet. Søk etter produktet eller utforsk kategoriene.</p>'
            + '<div class="sp-recovery-actions">'
            + f'<a class="sp-cta" href="{escape(base)}search/">Søk etter produkter {ui_icon("arrow")}</a>'
            + f'<a href="{escape(base)}kategori/">Utforsk kategorier</a></div>'
            + f'<a class="sp-recovery-home" href="{escape(base)}">← Til forsiden</a></section>')


HOME_STYLE += """
.sp-not-found { max-width:680px;margin:64px auto 80px;padding:36px;border:1px solid var(--sp-line);border-radius:16px;background:var(--sp-surface) }
.sp-not-found>svg { width:48px;height:48px;padding:12px;box-sizing:content-box;border-radius:16px;background:var(--sp-mint);color:var(--sp-green) }
.sp-not-found .sp-error-code { color:var(--sp-muted);font-size:13px;margin:24px 0 12px }
.sp-not-found h1 { font-size:36px;line-height:1.2;letter-spacing:-1px;margin:0 0 16px;overflow-wrap:anywhere }
.sp-not-found>p { font-size:16px;line-height:1.7;color:var(--sp-muted);max-width:560px }
.sp-recovery-actions { display:flex;align-items:center;flex-wrap:wrap;gap:12px 24px;margin-top:28px }
.sp-recovery-actions a,.sp-recovery-home { min-height:44px;display:inline-flex;align-items:center;color:var(--sp-green);font-size:15px }
.sp-recovery-actions a.sp-cta { color:white;font-size:15px;padding:12px 18px }.sp-recovery-home { margin-top:20px }
.sp-not-found a:focus-visible { outline:3px solid #177fc5;outline-offset:3px }
@media(max-width:767px) { .sp-not-found { padding:24px;margin:28px auto 40px }.sp-not-found h1 { font-size:29px }.sp-recovery-actions { align-items:stretch;flex-direction:column;gap:8px }.sp-recovery-actions>a { justify-content:center } }
"""

HOME_STYLE += r"""
/* Optional, caller-supplied key facts. No facts are inferred from product names. */
.sp-card-attributes { display:flex;flex-wrap:wrap;gap:4px 12px;margin:0 0 12px;font-size:12px;line-height:1.5;color:var(--sp-muted) }
.sp-card-attributes>div { display:flex;min-width:0;max-width:100% }
.sp-card-attributes>div+div { border-left:1px solid var(--sp-line);padding-left:12px }
.sp-card-attributes dd { margin:0;overflow-wrap:anywhere }
@media(max-width:767px) { .sp-listing .sp-card-attributes { grid-column:2;margin:0 0 4px;gap:3px 8px }.sp-listing .sp-card-attributes>div+div { padding-left:8px } }
"""

HOME_STYLE += r"""
/* Gold design refinement: shared presentation only; no ranking/data decisions. */
body { background:#fbfcfc }
.sp-home,.sp-product { font-size:16px; line-height:1.6 }
.sp-topbar { min-height:78px; gap:24px }
.sp-search input { font-size:16px }
.sp-search { background:var(--sp-surface); border-radius:12px }
.sp-menu summary { font-size:14px }
.sp-category-nav { background:#fff }
.sp-home-front .sp-home-hero { min-height:280px; padding:32px; margin:20px 0 0; border:1px solid var(--sp-line); border-radius:20px }
.sp-home-front .sp-home-hero::before { border-radius:20px; background:linear-gradient(90deg,#f3f7fa 0%,#f3f7faee 42%,#f3f7fa22 78%) }
.sp-home-front .sp-home-art { border-radius:20px }
.sp-home-front .sp-home-hero-content { width:60%; max-width:660px }
.sp-home-front h1 { font-size:40px; letter-spacing:-1.2px }
.sp-home-front .sp-home-search-wrap { margin-top:20px }
.sp-home-front .sp-home-search { min-height:58px; border-radius:12px }
.sp-home-front .sp-home-help { font-size:13px }
.sp-home-front .sp-examples { display:none }
.sp-home-front .sp-home-trust { padding:14px 20px; margin:16px 0 24px; border-radius:12px; border:1px solid #dcece6 }
.sp-home-front .sp-home-trust p { font-size:14px }
.sp-home-front .sp-home-trust span { font-size:13px }
.sp-home-front .sp-catalogue>.sp-product-grid { grid-auto-flow:row; grid-auto-columns:auto; grid-template-columns:repeat(5,minmax(0,1fr)); overflow:visible; margin:0; padding:0; gap:16px }
.sp-product-card { border-radius:14px; box-shadow:0 2px 6px #10203b06 }
.sp-product-card:hover { border-color:#7aa99d; box-shadow:0 6px 18px #10203b0c }
.sp-home-front .sp-product-card>a { padding:16px }
.sp-home-front .sp-card-image { height:150px; background:white; border-radius:10px }
.sp-home-front .sp-product-card h3 { font-size:15px; line-height:1.45; padding-bottom:10px }
.sp-home .sp-card-price-label,.sp-home .sp-card-shipping { font-size:13px; line-height:1.45 }
.sp-home .sp-card-confirmed { font-size:12px; line-height:1.5 }
.sp-home-front .sp-product-brand { font-size:13px }
.sp-home .sp-card-price { font-size:24px; letter-spacing:-.5px; color:var(--sp-ink) }
.sp-card-bottom { flex-wrap:wrap; gap:8px; font-size:14px }
.sp-card-action { font-weight:700; text-decoration:underline; text-underline-offset:3px }
.sp-home-categories nav a { background:white; border-color:var(--sp-line); border-radius:10px }
.sp-home-signoff { background:#edf6f2; border:1px solid #dcece6 }
.sp-home-signoff p { font-size:14px }
.sp-listing-layout { gap:24px }
.sp-listing-intro { font-size:16px }
.sp-listing-filters,.sp-category-tree>li { background:white; border-radius:14px }
.sp-listing label,.sp-listing-toolbar>p { font-size:14px }
.sp-listing input,.sp-listing select { font-size:16px }
.sp-listing .sp-product-card h3 { font-size:16px; line-height:1.45 }
.sp-listing .sp-product-card>a { padding:16px }
.sp-category-tree>li>a { font-weight:700; color:var(--sp-green); font-size:18px }
.sp-category-tree a:hover { text-decoration:underline; text-underline-offset:3px }
.sp-product .sp-hero { background:white; border:1px solid var(--sp-line); border-radius:18px; padding:24px; gap:24px }
.sp-product h1 { font-size:30px; line-height:1.25; letter-spacing:-.6px }
.sp-product .sp-price { border:1px solid #cde4da; border-radius:14px }
.sp-product .sp-panel { background:white; border-radius:14px }
.sp-product .sp-tabs { gap:24px; font-size:.875rem }
.sp-product .sp-tabs a { font-size:inherit; min-height:44px }
.sp-product .sp-offers .sp-cta { font-size:14px }
.sp-product .sp-switchable-offers .sp-unknown-total {
 font-size:14px; line-height:1.45; color:var(--sp-muted);
}
.sp-product .sp-switchable-offers .sp-item strong {
 color:var(--sp-ink); font-size:15px; font-variant-numeric:tabular-nums;
}
.sp-product .sp-meta,.sp-product .sp-breakdown,.sp-product .sp-shipping-switch { font-size:14px }
.sp-product .sp-note,.sp-product .sp-price-note { font-size:13px; line-height:1.6 }
footer.sp-footer { margin-top:40px; padding:32px 0; background:#edf3f1; font-size:14px; line-height:1.65 }
.sp-footer strong { font-size:24px }
.sp-footer p { max-width:720px }
.sp-footer a { display:inline-flex; align-items:center; min-height:44px; color:var(--sp-green) }
:where(.sp-home,.sp-header,.sp-footer,.sp-product) :focus-visible { outline:3px solid #177fc5; outline-offset:3px }
@media(min-width:768px) and (max-width:1099px) {
 .sp-home-front .sp-catalogue>.sp-product-grid { grid-template-columns:repeat(3,minmax(0,1fr)) }
 .sp-home-front .sp-home-hero-content { width:75% }
 .sp-product .sp-hero { gap:16px; padding:18px }
 .sp-product h1 { font-size:25px }
}
@media(max-width:767px) {
 .sp-topbar { min-height:0; gap:12px; padding-top:14px; padding-bottom:14px }
 .sp-home-front .sp-home-hero { padding:22px 18px; margin:12px 0 0; border-radius:14px; min-height:0 }
 .sp-home-front .sp-home-hero-content { width:100% }
 .sp-home-front h1 { font-size:29px; max-width:none; line-height:1.15 }
 .sp-home-front .sp-home-intro { font-size:16px; max-width:none }
 .sp-home-front .sp-home-search-wrap { margin-top:16px }
 .sp-home-front .sp-home-help { font-size:12px; line-height:1.5 }
 .sp-home-front .sp-catalogue>.sp-product-grid { grid-template-columns:repeat(2,minmax(0,1fr)); gap:12px }
 .sp-home-front .sp-product-card>a { padding:12px }
 .sp-home-front .sp-card-image { height:120px }
 .sp-home-front .sp-product-card h3 { font-size:14px }
 .sp-home .sp-card-price { font-size:22px }
 .sp-home .sp-card-shipping { font-size:12px }
 .sp-home .sp-card-bottom { font-size:13px; margin-top:10px }
 .sp-home-front .sp-home-categories { margin:24px 0 }
 .sp-listing .sp-product-card>a { padding:14px; gap:4px 12px }
 .sp-listing .sp-product-card h3 { font-size:16px }
 .sp-product .sp-hero { padding:0; border:0; background:transparent; gap:20px }
 .sp-product h1 { font-size:26px }
 .sp-product .sp-gallery { background:white; border-radius:14px }
 .sp-product .sp-offers tbody tr { border-radius:12px; padding:16px }
 .sp-product .sp-offers .sp-stock,.sp-product .sp-offers .sp-shipping { font-size:13px }
 .sp-product .sp-tabs {
  display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:8px; border:0;
  container-type:inline-size;
 }
 @container (max-width:20em) {
  .sp-product .sp-tabs a { grid-column:1/-1 }
 }
 .sp-product .sp-tabs a { justify-content:center; text-align:center; min-height:44px; padding:8px; border:1px solid var(--sp-line); border-radius:9px; background:white; overflow-wrap:anywhere }
 .sp-product .sp-tabs a[aria-current="location"] { border:1px solid var(--sp-green); background:var(--sp-mint); color:var(--sp-green) }
 .sp-product .sp-tabs a:last-child:nth-child(odd) { grid-column:1/-1 }
 footer.sp-footer { padding:24px 0; margin-top:28px }
}
@media(max-width:359px) {
 .sp-product .sp-offers tbody tr { padding:12px; column-gap:8px; }
 .sp-product .sp-offers tbody th { font-size:14px; }
 .sp-product .sp-offers .sp-cta { padding-inline:6px; gap:4px; }
}
@media(prefers-reduced-motion:reduce) {
 html { scroll-behavior:auto }
 .sp-product-card,.sp-product-card * { transition:none }
}
"""

# Adaptive Wide Desktop (§35). Use the actual available grid width; do not
# stretch a small number of products into oversized cards.
HOME_STYLE += r"""
@media(min-width:768px) {
 .sp-home-front .sp-catalogue>.sp-product-grid {
  grid-template-columns:repeat(auto-fill,minmax(min(100%,clamp(212px,14vw,320px)),1fr));
 }
 .sp-home-front .sp-card-image { height:clamp(150px,13vw,210px) }
 .sp-home-front .sp-home-hero { max-width:1920px; margin-inline:auto }
 .sp-home-front .sp-home-trust { max-width:1920px; margin-inline:auto }
 .sp-guide { max-width:1280px; margin-inline:auto }
}
@media(max-width:767px) {
 .sp-home-front .sp-product-card>a { padding:10px }
 .sp-home-front .sp-card-image { height:clamp(95px,30vw,150px) }
}
"""

# Shared Gold+ card hierarchy, kept in the existing stylesheet family.
HOME_STYLE += r"""
.sp-home .sp-product-card { border-radius:14px; border-color:#dbe5e6 }
.sp-home .sp-product-card>a { display:flex; flex-direction:column; gap:0; padding:14px; min-width:0 }
.sp-home .sp-product-card .sp-card-image { margin-bottom:12px; background:#f7f9fa; border-radius:9px }
.sp-home .sp-product-card .sp-card-photo { background:white; padding:6px }
.sp-home .sp-product-card h3 { font-size:15px; line-height:1.35; padding:0; margin:0 0 6px; display:-webkit-box; -webkit-box-orient:vertical; -webkit-line-clamp:3; overflow:hidden; overflow-wrap:anywhere; min-height:calc(3 * 1.35em) }
.sp-home .sp-product-card .sp-product-brand,.sp-home .sp-product-card .sp-product-category { font-size:12px; line-height:1.4; text-overflow:ellipsis; overflow:hidden; white-space:nowrap; margin:0 0 4px }
.sp-home .sp-card-price-area { margin-top:auto; padding-top:10px }
.sp-home .sp-card-price-label { font-size:12px; font-weight:400 }
.sp-home .sp-card-price { line-height:1.25; font-size:24px; letter-spacing:-.5px }
.sp-home .sp-card-shipping { font-size:12px; line-height:1.4; margin-top:3px }
.sp-home .sp-card-bottom { border-top:1px solid #eef2f3; padding-top:10px; margin-top:10px; font-size:13px; gap:6px; color:var(--sp-muted) }
.sp-home .sp-card-action { color:var(--sp-green); text-decoration:none }
.sp-home .sp-product-card>a:hover .sp-card-action { text-decoration:underline }
.sp-home .sp-card-confirmed { font-size:11px; color:var(--sp-muted); margin-top:6px }
.sp-home-front .sp-home-categories { margin:24px 0 28px }
.sp-home-front .sp-home-categories nav { display:grid; grid-template-columns:repeat(auto-fill,minmax(min(100%,185px),1fr)); overflow:visible; padding:4px 0; gap:10px }
.sp-home-front .sp-home-categories nav a { max-width:none; width:100%; min-height:54px; border-radius:10px; font-weight:600; padding:12px 14px }
.sp-home-front .sp-home-categories nav a:hover { background:var(--sp-mint) }
.sp-home-front .sp-home-categories nav a small { display:block; font-size:12px; color:var(--sp-muted); font-weight:400; margin-top:2px }
@media(max-width:767px) {
 .sp-home .sp-product-card>a { padding:10px }
 .sp-home .sp-product-card h3 { font-size:14px }
 .sp-home .sp-card-price { font-size:20px }
 .sp-home .sp-card-bottom { font-size:12px; padding-top:8px; margin-top:8px }
 .sp-home .sp-card-shipping { font-size:11px }
 .sp-home-front .sp-home-categories nav { grid-template-columns:repeat(2,minmax(0,1fr)); gap:8px }
 .sp-home-front .sp-home-categories nav a { padding:10px; font-size:13px; gap:6px }
}
"""


HOME_STYLE += r"""
/* B2: approved dark navigation; original four-colour mark, white lettering. */
header.sp-header { background:#17263b; border-bottom-color:#263c54; color:#fff }
header.sp-header .sp-tagline { color:#e0e9f3; border-left-color:#60748a }
header.sp-header .sp-menu summary,header.sp-header .sp-mobile-search-toggle { color:#fff }
header.sp-header .sp-category-nav { background:#22364d; border-top-color:#43556b }
header.sp-header .sp-category-nav a { color:#f4f7fb }
header.sp-header .sp-category-nav a[aria-current],header.sp-header .sp-category-nav a:hover { color:#fff; box-shadow:inset 0 -3px #e2ad28 }
header.sp-header .sp-category-nav .sp-all-categories { border-right-color:#60748a }
header.sp-header .sp-search { background:#fff; color:var(--sp-ink); border-color:#c9d7e5 }
header.sp-header .sp-search button { background:#205baf; color:#fff; border-radius:8px }
header.sp-header .sp-search:focus-within { outline-color:#e2ad28 }
header.sp-header :focus-visible { outline-color:#e2ad28 }
header.sp-header .sp-menu nav :focus-visible,header.sp-header .sp-header-search-wrap :focus-visible { outline-color:#205baf }
header.sp-header .sp-search button:focus-visible { outline-color:#17263b }
@media(min-width:1200px) { header.sp-header .sp-header-search-wrap { max-width:min(1050px,56vw) } }
@media(forced-colors:active) { header.sp-header .sp-brand { background:#17263b; forced-color-adjust:none } }
/* Brand discovery: restrained typographic cards; no unlicensed marks. */
.sp-brand-discovery { margin:24px 0 32px; min-width:0 }
.sp-brand-grid { list-style:none; display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:10px; padding:0; margin:0 }
.sp-brand-grid li { min-width:0 }
.sp-brand-grid a { display:flex; flex-direction:column; justify-content:center; gap:6px; min-height:100px; height:100%; padding:14px; background:#fff; border:1px solid var(--sp-line); border-radius:14px; color:var(--sp-ink); text-decoration:none; overflow-wrap:anywhere }
.sp-brand-grid a:hover { border-color:#3175d5; background:#f0f5fa }
.sp-brand-grid strong { font-size:18px; line-height:1.25 }
.sp-brand-grid small { color:var(--sp-muted); font-size:13px }
.sp-brand-summary { display:flex; align-items:center; flex-wrap:wrap; gap:12px 24px; padding:16px 20px; margin:16px 0 22px; background:#edf3f8; border:1px solid var(--sp-line); border-radius:14px }
.sp-brand-summary p { margin:0; overflow-wrap:anywhere }
.sp-brand-summary a { display:inline-flex;align-items:center;min-height:44px;color:var(--sp-green);font-size:14px }
.sp-brand-summary strong { font-size:20px; color:var(--sp-ink) }
@media(min-width:768px) { .sp-brand-grid { grid-template-columns:repeat(auto-fill,minmax(165px,1fr)); gap:16px } }
@media(min-width:1920px) { .sp-brand-grid { grid-template-columns:repeat(8,minmax(0,1fr)) } }
"""
