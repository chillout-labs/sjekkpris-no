"""Synthetic site wiring tests; producer verifier integration is tested separately."""
import copy
import dataclasses
import hashlib
import json
import os
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

import test_catalogue_selection as selection_tests
from tools import daily_pages


@dataclasses.dataclass
class Scope:
    property_id: str
    environment: str
    locale: str
    product_ids: tuple


class SelectionBoundaryTests(unittest.TestCase):
    def setUp(self):
        fixture = selection_tests.SelectionTests(); fixture.setUp()
        self.upper, self.payload, self.metadata = fixture.upper, fixture.data, fixture.metadata()
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.upper['scope.json']['max_payload_bytes'] = 1024*1024
        self.upper['scope.json']['selection'] = dict(version='chillout.catalogue-selection.v1',
                                                    profile_sha256='a'*64)
        for name, value in self.upper.items():
            (self.root/name).write_text(json.dumps(value))
        self.scope_path = self.root/'scope.json'
        self.raw = json.dumps(self.payload).encode()
        from tools.catalogue_content import digest
        self.metadata['payload_sha256'] = hashlib.sha256(self.raw).hexdigest()
        self.metadata['selection_sha256'] = digest({k:self.metadata[k] for k in
            ('selection','scope','payload_sha256','manifest_sha256')})
        self.receive = Mock(return_value=('synthetic-path', self.metadata))
        self.channel = Mock(document=self.metadata, payload=self.raw)
        self.modules = {
            'chillout': types.ModuleType('chillout'),
            'chillout.catalogue_files': types.SimpleNamespace(Scope=Scope, receive=self.receive, read_json=json.loads),
            'chillout.http_catalogue': types.SimpleNamespace(HttpCatalogue=Mock(return_value=self.channel)),
        }

    def read(self):
        with patch.dict('sys.modules', self.modules), patch.dict(os.environ, {
                'CATALOGUE_HTTP_URL': 'https://synthetic.invalid/daily-catalogue',
                'CHILLOUT_READ_KEY': 'synthetic-not-a-real-credential'}):
            return daily_pages.channel_receiver(self.scope_path, self.root)()

    def test_opt_in_calls_existing_verifier_with_distinct_exact_upper_and_profile(self):
        self.read()
        self.channel.preflight.assert_called_once_with()
        self.channel.close.assert_called_once_with()
        args = self.receive.call_args.kwargs
        self.assertEqual(args['scope'].product_ids, ('synthetic-0','synthetic-1','synthetic-2'))
        self.assertEqual(args['authorized_scope'].product_ids, tuple(self.upper['scope.json']['product_ids']))
        self.assertEqual(args['profile_sha256'], 'a'*64)
        self.assertEqual(args['destination'], self.root/'catalogues')

    def test_legacy_keeps_exact_scope_and_does_not_pass_new_arguments(self):
        value = copy.deepcopy(self.upper['scope.json']); value.pop('selection')
        self.scope_path.write_text(json.dumps(value))
        self.read()
        self.assertNotIn('authorized_scope', self.receive.call_args.kwargs)
        self.assertNotIn('profile_sha256', self.receive.call_args.kwargs)
        self.assertEqual(self.receive.call_args.kwargs['scope'].product_ids, tuple(value['product_ids']))

    def test_wrong_binding_stops_before_verifier_and_always_closes_channel(self):
        self.channel.document = self.metadata | {'selection_sha256': '0'*64}
        with self.assertRaisesRegex(ValueError, 'selection_binding_mismatch'):
            self.read()
        self.receive.assert_not_called()
        self.channel.close.assert_called_once_with()

    def test_verifier_refusal_is_not_retried_or_rendered(self):
        self.receive.side_effect = ValueError('synthetic authority expired')
        with self.assertRaisesRegex(ValueError, 'authority expired'):
            self.read()
        self.receive.assert_called_once()
        self.channel.preflight.assert_called_once()
        self.channel.close.assert_called_once()

    def test_baseline_routes_are_required_before_map_projection(self):
        with patch.dict('sys.modules', self.modules), patch('tools.delivery_candidate.inspect',
                return_value=({}, {'/p/fixture-3/'}, {'/k/fixture/'})):
            with self.assertRaisesRegex(ValueError, 'public_product_retention_required'):
                daily_pages.selected_documents(self.scope_path, self.metadata, self.payload,
                                               baseline_path=self.root/'verified-baseline')
