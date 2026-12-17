"""Optional, source-bound view data for the existing product renderer.

This is a local caller contract, NOT a Chillout API or publication approval.
Only callers with approved enrichment may supply it. Daily catalogue reception
does not use this input. Prices, routes, images and variant decisions stay with
the existing catalogue contract.
"""
from datetime import date
from hashlib import sha256
from html import escape
import ipaddress
import json
import re
from urllib.parse import unquote, urlsplit


def identity_hash(identity):
    return sha256(json.dumps(identity, ensure_ascii=False, sort_keys=True,
                             separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def _text(value, limit=2000):
    if (not isinstance(value, str) or not value.strip() or len(value) > limit
            or any(ord(c) < 32 and c not in '\n\t' for c in value)
            or re.search(r'apk_|afk_|prd_|/go/', value, re.I)):
        raise ValueError('invalid Gold display text')
    return value


def _source_url(value):
    _text(value, 1000)
    decoded = unquote(value)
    _text(decoded, 1000)
    u = urlsplit(decoded)
    host = u.hostname or ''
    if (u.scheme != 'https' or not host or u.username or u.password
            or u.query or u.fragment or u.port not in (None, 443)
            or '\\' in decoded or any(c.isspace() for c in decoded)
            or host == 'localhost' or host.endswith(('.local', '.internal', '.localhost'))
            or '.' not in host):
        raise ValueError('invalid Gold source URL')
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise ValueError('Gold source URL must use a public document hostname')
    return value


def _date(value):
    _text(value, 10)
    try:
        if date.fromisoformat(value).isoformat() != value:
            raise ValueError
    except ValueError:
        raise ValueError('invalid Gold source date') from None
    return value


def _sources(items):
    if not isinstance(items, list) or not 1 <= len(items) <= 12:
        raise ValueError('Gold sources required')
    result = {}
    for item in items:
        if not isinstance(item, dict) or set(item) != {'id', 'label', 'url', 'checked_on'}:
            raise ValueError('invalid Gold source fields')
        key = _text(item['id'], 40)
        if not re.fullmatch(r'[a-z][a-z0-9-]*', key) or key in result:
            raise ValueError('invalid or duplicate Gold source ID')
        checked = _date(item['checked_on'])
        result[key] = (_text(item['label'], 120), _source_url(item['url']), checked)
    return result


def prepare(document, identity):
    """Validate all fields and return a fresh rich_ui-compatible presentation.

    Hash binding is equality/integrity only; it does not establish approval or
    freshness. Unknown fields fail closed, rather than becoming renderer input.
    """
    required = {'identity_sha256', 'sources'}
    optional = {'summary', 'about', 'attributes', 'specs'}
    if (not isinstance(document, dict) or not required <= set(document)
            or set(document) - required - optional):
        raise ValueError('invalid Gold presentation fields')
    if document['identity_sha256'] != identity_hash(identity):
        raise ValueError('Gold identity binding mismatch')
    sources = _sources(document['sources'])
    numbers = {key: i + 1 for i, key in enumerate(sources)}
    used = set()

    def citations(refs):
        if (not isinstance(refs, list) or not refs
                or any(not isinstance(r, str) or r not in sources for r in refs)
                or len(set(refs)) != len(refs)):
            raise ValueError('invalid Gold fact source references')
        used.update(refs)
        return ' [' + ', '.join(str(numbers[r]) for r in refs) + ']'

    result = {}
    for field in ('summary', 'about'):
        if field in document:
            fact = document[field]
            if not isinstance(fact, dict) or set(fact) != {'text', 'source_ids'}:
                raise ValueError('invalid Gold narrative fields')
            result[field] = _text(fact['text'], 400 if field == 'summary' else 4000) + citations(fact['source_ids'])
    for field, limit in (('attributes', 5), ('specs', 40)):
        if field not in document:
            continue
        facts = document[field]
        if not isinstance(facts, list) or not 1 <= len(facts) <= limit:
            raise ValueError('invalid Gold fact count')
        rows, labels = [], set()
        for fact in facts:
            if not isinstance(fact, dict) or set(fact) != {'label', 'value', 'source_ids'}:
                raise ValueError('invalid Gold attribute fields')
            label = _text(fact['label'], 80)
            if label.strip().casefold() in labels:
                raise ValueError('duplicate Gold attribute label')
            labels.add(label.strip().casefold())
            rows.append((label, _text(fact['value'], 300) + citations(fact['source_ids'])))
        result[field] = rows
    if used != set(sources):
        raise ValueError('Gold sources must support displayed facts')
    # This key is private to the validated renderer call, not a catalogue field.
    result['source_notes'] = tuple(sources.values())
    return result


def render_sources(items):
    """Escaped, server-readable source notes; no source fetch or client script."""
    if not items:
        return ''
    rows = []
    for label, url, checked in items:
        _text(label, 120)
        _source_url(url)
        checked = _date(checked)
        rows.append(f'<li><a href="{escape(url, quote=True)}" rel="noopener noreferrer">'
                    f'{escape(label)}</a> · Kilde kontrollert <time datetime="{checked}">{checked}</time></li>')
    return '<section class="sp-panel sp-source-notes" aria-label="Kilder til produktinformasjonen"><h2>Kilder til produktinformasjonen</h2><ol>' + ''.join(rows) + '</ol></section>'
