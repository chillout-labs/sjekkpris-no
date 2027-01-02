"""Owner-approved F wordmark and browser icons shared by the site renderer."""
from html import escape
import json
from pathlib import Path
import shutil

SOURCE = Path(__file__).resolve().parent / 'assets' / 'brand'
WORDMARK = 'sjekkpris-logo-f.svg'
DARK_WORDMARK = 'sjekkpris-logo-f-white.svg'
ROOT_ICONS = ('favicon.ico', 'favicon.svg', 'favicon-32x32.png',
              'favicon-16x16.png', 'apple-touch-icon.png',
              'android-chrome-192x192.png', 'android-chrome-512x512.png')


def brand_link(base):
    base = escape(base, quote=True)
    return (f'<a class="sp-brand" href="{base}" aria-label="SjekkPris – forsiden">'
            f'<img src="{base}assets/{DARK_WORDMARK}" width="174" height="43" alt="SjekkPris">'
            '</a>')


def brand_head(base):
    base = escape(base, quote=True)
    return (f'<link rel="icon" href="{base}favicon.ico?v=f1" sizes="any">'
            f'<link rel="icon" href="{base}favicon.svg?v=f1" type="image/svg+xml">'
            f'<link rel="icon" href="{base}favicon-32x32.png?v=f1" type="image/png" sizes="32x32">'
            f'<link rel="icon" href="{base}favicon-16x16.png?v=f1" type="image/png" sizes="16x16">'
            f'<link rel="apple-touch-icon" href="{base}apple-touch-icon.png?v=f1" sizes="180x180">'
            f'<link rel="manifest" href="{base}site.webmanifest?v=f1">'
            '<meta name="theme-color" content="#17263b">')


def write_brand_assets(out, base):
    out = Path(out)
    (out / 'assets').mkdir(parents=True, exist_ok=True)
    for name in (WORDMARK, 'sjekkpris-logo-f.png'):
        shutil.copyfile(SOURCE / name, out / 'assets' / name)
    # Derive the owner-approved negative wordmark from the original geometry.
    # The sole navy fill belongs to the lettering; do not recolour the icon.
    original = (SOURCE / WORDMARK).read_bytes()
    if original.count(b'fill="#17263b"') != 1:
        raise ValueError('Unexpected original wordmark; review negative variant')
    (out / 'assets' / DARK_WORDMARK).write_bytes(
        original.replace(b'fill="#17263b"', b'fill="#ffffff"', 1))
    for name in ROOT_ICONS:
        shutil.copyfile(SOURCE / name, out / name)
    manifest = SOURCE / 'site.webmanifest'
    if base == '/':
        shutil.copyfile(manifest, out / manifest.name)
    else:
        # The actual market is at the domain root. Preserve preview paths too.
        data = json.loads(manifest.read_text(encoding='utf-8'))
        for icon in data['icons']:
            icon['src'] = base + icon['src'].lstrip('/')
        (out / manifest.name).write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
