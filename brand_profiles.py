"""Private brand profile presentation using an explicit, reviewed route map.

No identity derivation, slug guessing, merchant logos or publication authority.
Only exact supplied catalogue brand labels are used until Core supplies the
stable identity/membership contract. The ordinary build remains disabled.
"""
from html import escape
import re


def prepare(profiles, products, *, noindex):
    if profiles is None:
        return []
    if not noindex or not isinstance(profiles, dict):
        raise ValueError('Brand profiles require an explicit private route map')
    result, seen = [], set()
    for slug, name in profiles.items():
        if not isinstance(slug, str) or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', slug):
            raise ValueError('Invalid explicit brand slug')
        if not isinstance(name, str) or not name.strip() or name.casefold() in seen:
            raise ValueError('Invalid or ambiguous brand label')
        seen.add(name.casefold())
        members = [p for p in products if p.get('local_brand') == name]
        if not members:
            raise ValueError('Brand not present in scoped catalogue')
        result.append((slug, name, members))
    return sorted(result, key=lambda item: (-len(item[2]), item[1].casefold(), item[0]))


def grid(profiles, base):
    return '<ul class="sp-brand-grid">' + ''.join(
        f'<li><a href="{escape(base+"merke/"+slug+"/", quote=True)}">'
        f'<strong>{escape(name)}</strong><small>{len(members)} '
        f'{"produkt" if len(members)==1 else "produkter"}</small></a></li>'
        for slug, name, members in profiles) + '</ul>'


def discovery(profiles, base):
    if not profiles:
        return ''
    return ('<section class="sp-brand-discovery" aria-labelledby="home-brands-title">'
            '<div class="sp-catalogue-heading"><h2 id="home-brands-title">Utforsk merker</h2>'
            f'<a class="sp-see-all" href="{escape(base+"merke/", quote=True)}">Se alle merker</a></div>'
            + grid(profiles[:8], base) + '</section>')


def summary(members, choices, base):
    return ('<div class="sp-brand-summary">'
            f'<p><strong>{len(members)}</strong> {"produkt" if len(members)==1 else "produkter"} fra merket totalt</p>'
            + (f'<p><strong>{len(choices)}</strong> kategorier og underkategorier</p>' if choices else '')
            + f'<a href="{escape(base+"search/", quote=True)}">Søk i alle produkter</a></div>')
