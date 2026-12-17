"""Synthetic, offline enrichment tests. No approval or real product evidence."""
import copy
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import build
from gold_presentation import identity_hash, prepare
from test_build import INDEX, COMPARISONS


def document(slug='fixture-lamp'):
    return {
        'identity_sha256': identity_hash(COMPARISONS[slug]['identity']),
        'sources': [{'id': 'manual', 'label': 'Synthetic manufacturer manual',
                     'url': 'https://example.org/manual', 'checked_on': '2026-12-01'}],
        'summary': {'text': 'Syntetisk lampe for skrivebord.', 'source_ids': ['manual']},
        'about': {'text': 'En <syntetisk> beskrivelse, ikke produktdata.', 'source_ids': ['manual']},
        'attributes': [{'label': 'Bruksområde', 'value': 'Skrivebord', 'source_ids': ['manual']}],
        'specs': [{'label': 'Effekt', 'value': '8 W', 'source_ids': ['manual']}],
    }


class GoldPresentationTests(unittest.TestCase):
    def render(self, destination, presentations=None):
        with patch.object(build, 'catalogue', return_value=copy.deepcopy(INDEX['products'])), \
             patch.object(build, 'comparison', side_effect=lambda client, ns, slug: copy.deepcopy(COMPARISONS[slug])), \
             patch('socket.create_connection', side_effect=AssertionError('network forbidden')):
            return build.build(object(), destination, base='/', noindex=True,
                               presentations=presentations)

    def test_real_build_renders_cited_content_and_preserves_offer_and_other_pages(self):
        with tempfile.TemporaryDirectory() as tmp:
            plain, rich = Path(tmp)/'plain', Path(tmp)/'rich'
            self.render(plain)
            self.assertEqual(self.render(rich, {('catalogue', 'fixture-lamp'): document()}), 2)
            route = 'p/catalogue/fixture-lamp/index.html'
            before, after = (plain/route).read_text(), (rich/route).read_text()
            self.assertIn('Syntetisk lampe for skrivebord. [1]', after)
            self.assertIn('&lt;syntetisk&gt;', after)
            self.assertNotIn('<syntetisk>', after)
            self.assertIn('8 W [1]', after)
            self.assertIn('href="https://example.org/manual"', after)
            self.assertIn('<time datetime="2026-12-01">', after)
            self.assertIn('name="robots" content="noindex"', after)
            self.assertIn('data-price-basis="item"', after)
            for pattern in (r'<div class="sp-winner".*?</section>',
                            r'<table class="sp-offers.*?</table>'):
                self.assertEqual(re.search(pattern, before, re.S).group(),
                                 re.search(pattern, after, re.S).group())
            for p in plain.rglob('*'):
                if p.is_file() and p.relative_to(plain).as_posix() != route:
                    self.assertEqual(p.read_bytes(), (rich/p.relative_to(plain)).read_bytes(), p.name)

    def test_missing_enrichment_is_byte_identical_to_empty_mapping(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp)/'a', Path(tmp)/'b'
            self.render(a)
            self.render(b, {})
            for p in a.rglob('*'):
                if p.is_file():
                    self.assertEqual(p.read_bytes(), (b/p.relative_to(a)).read_bytes())

    def test_unenriched_build_preserves_preview_wrapper_call_contract(self):
        original = build.product_body

        def preview_product(product, body, **kwargs):
            self.assertNotIn('presentation', kwargs)
            return original(product, body, **kwargs, presentation={'summary': 'Preview fixture'})

        with tempfile.TemporaryDirectory() as tmp, patch.object(build, 'product_body', preview_product):
            for presentations in (None, {}):
                out = Path(tmp) / 'preview'
                self.assertEqual(self.render(out, presentations), 2)
                self.assertIn('Preview fixture', (out / 'p/catalogue/fixture-lamp/index.html').read_text())

    def test_no_offer_product_cannot_gain_purchase_link_from_enrichment(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'site'
            self.render(out, {('catalogue', 'fixture-empty'): document('fixture-empty')})
            text=(out/'p/catalogue/fixture-empty/index.html').read_text()
            self.assertIn('Syntetisk lampe', text)
            self.assertNotIn('Gå til butikken', text)
            self.assertNotIn('href="/go/', text)

    def test_binding_and_scope_fail_before_existing_output_is_touched(self):
        for documents in ({('catalogue', 'not-in-scope'): document()},
                          {('catalogue', 'fixture-empty'): document()}):
            with self.subTest(documents=list(documents)), tempfile.TemporaryDirectory() as tmp:
                out=Path(tmp)/'site';out.mkdir();marker=out/'preserve.txt';marker.write_text('previous candidate')
                with self.assertRaises(ValueError):self.render(out, documents)
                self.assertEqual(marker.read_text(), 'previous candidate')

    def test_unknown_fields_cannot_supply_price_route_history_or_identity(self):
        for field in ('price', 'offers', 'clickout_url', 'registered_url', 'variants', 'history', 'gallery', 'local_name'):
            with self.subTest(field=field):
                d=document();d[field]='not accepted'
                with self.assertRaises(ValueError):prepare(d, COMPARISONS['fixture-lamp']['identity'])

    def test_all_facts_require_known_unique_source_references(self):
        for refs in ([], ['missing'], ['manual', 'manual'], 'manual', [None]):
            with self.subTest(refs=refs):
                d=document();d['summary']['source_ids']=refs
                with self.assertRaises(ValueError):prepare(d, COMPARISONS['fixture-lamp']['identity'])

    def test_duplicate_unused_and_missing_sources_rejected(self):
        docs=[]
        d=document();d['sources']=[];docs.append(d)
        d=document();d['sources']*=2;docs.append(d)
        d=document();d['sources'].append(dict(d['sources'][0], id='unused'));docs.append(d)
        for d in docs:
            with self.assertRaises(ValueError):prepare(d, COMPARISONS['fixture-lamp']['identity'])

    def test_source_urls_reject_script_credentials_queries_and_private_hosts(self):
        for url in ('javascript:alert(1)', '//example.org/manual', 'http://example.org/manual',
                    'https://user:pass@example.org/manual', 'https://example.org/manual?key=x',
                    'https://127.0.0.1/manual', 'https://localhost/manual',
                    'https://control.internal/manual', 'https://example.org/go/target',
                    'https://example.org/%61fk_fixture', 'https://example.org/line%0Abreak'):
            with self.subTest(url=url):
                d=document();d['sources'][0]['url']=url
                with self.assertRaises(ValueError):prepare(d, COMPARISONS['fixture-lamp']['identity'])

    def test_sensitive_prefixes_rejected_without_echoing_values(self):
        for value in ('afk_SYNTHETIC_SECRET', 'apk_SYNTHETIC_SECRET', 'prd_SYNTHETIC_PRIVATE', '/go/synthetic'):
            with self.subTest(prefix=value[:4]):
                d=document();d['about']['text']=value
                with self.assertRaises(ValueError) as error:prepare(d, COMPARISONS['fixture-lamp']['identity'])
                self.assertNotIn(value, str(error.exception))

    def test_malformed_dates_duplicate_labels_and_oversized_fields_rejected(self):
        docs=[]
        d=document();d['sources'][0]['checked_on']='2026-02-30';docs.append(d)
        d=document();d['attributes']*=2;docs.append(d)
        d=document();d['summary']['text']='x'*401;docs.append(d)
        d=document();d['specs'][0]['value']=None;docs.append(d)
        for d in docs:
            with self.assertRaises(ValueError):prepare(d, COMPARISONS['fixture-lamp']['identity'])

    def test_validation_does_not_mutate_input_or_identity(self):
        d=document();before=copy.deepcopy(d);identity=copy.deepcopy(COMPARISONS['fixture-lamp']['identity'])
        result=prepare(d, identity)
        result['attributes'].append(('Injected', 'local result only'))
        self.assertEqual(d, before)
        self.assertEqual(identity, COMPARISONS['fixture-lamp']['identity'])

    def test_sourced_specs_do_not_remove_catalogue_identity_metadata(self):
        body=copy.deepcopy(COMPARISONS['fixture-lamp'])
        body['identity']['local_brand']='Synthetic Brand'
        d=document();d['identity_sha256']=identity_hash(body['identity'])
        text=build.product_body(INDEX['products'][0], body, base='/',
                                presentation=prepare(d, body['identity']))
        specs=text.split('id="specifications"', 1)[1].split('</section>', 1)[0]
        self.assertIn('Synthetic Brand', specs)
        self.assertIn('8 W [1]', specs)


if __name__ == '__main__':
    unittest.main()
