import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from tools import catalogue_ready_signal as signal
from tools import daily_pages


class ReadySignalTests(unittest.TestCase):
    def setUp(self):
        self.scope = dict(property_id='sjekkpris-no', environment='test',
            export_id='exp_'+'1'*32, revision=3, manifest_sha256='a'*64,
            repository=signal.REPO, workflow='pages.yml', ref='main')
        self.descriptor = {k:self.scope[k] for k in ('export_id','revision','manifest_sha256')}
        self.descriptor['scope'] = {k:self.scope[k] for k in ('property_id','environment')}
        self.inputs = dict(daily_catalogue='true', catalogue_property_id='sjekkpris-no',
            catalogue_export_id=self.scope['export_id'], catalogue_export_revision='3',
            catalogue_manifest_sha256='a'*64,
            catalogue_signal_id=hashlib.sha256(json.dumps(self.scope,sort_keys=True,
                separators=(',',':')).encode()).hexdigest())
        self.context = dict(GITHUB_REPOSITORY=signal.REPO,GITHUB_REF='refs/heads/main',
            GITHUB_EVENT_NAME='workflow_dispatch',GITHUB_RUN_ATTEMPT='1',
            GITHUB_WORKFLOW_REF=signal.REPO+'/.github/workflows/pages.yml@refs/heads/main')

    def test_canonical_scope_and_integer_revision(self):
        self.assertEqual(signal.validate(self.inputs,self.context),self.scope)
        for key,value in [('catalogue_export_revision','03'),('catalogue_property_id','other'),
                          ('catalogue_signal_id','0'*64),('catalogue_export_id','exp_'+'2'*32),
                          ('catalogue_manifest_sha256','b'*64)]:
            with self.subTest(key=key),self.assertRaises(ValueError):
                signal.validate(self.inputs|{key:value},self.context)

    def test_empty_legacy_and_every_partial_shape(self):
        self.assertIsNone(signal.validate({},{}))
        for mask in range(1,31):
            row={k:self.inputs[k] for i,k in enumerate(signal.FIELDS) if mask&(1<<i)}
            with self.subTest(mask=mask),self.assertRaises(ValueError):
                signal.validate(row,self.context)

    def test_context_and_mixed_modes_rejected(self):
        for key in self.context:
            with self.subTest(key=key),self.assertRaises(ValueError):
                signal.validate(self.inputs,self.context|{key:'wrong'})
        for key in ('source_feed_probe','catalogue_receive_only','indexable_candidate',
                    'owner_release_plan','delivery_run_id','result_sha256','baseline_sha256',
                    'retirement_sha256','candidate_tree_sha256'):
            with self.subTest(key=key),self.assertRaises(ValueError):
                signal.validate(self.inputs|{key:'true'},self.context)

    def test_exact_descriptor_never_substitutes_newer_export(self):
        signal.bind_descriptor(self.scope,self.descriptor)
        for key in ('property_id','environment','export_id','revision','manifest_sha256'):
            with self.subTest(key=key),self.assertRaises(ValueError):
                signal.bind_descriptor(self.scope, self.descriptor | ({'scope':self.descriptor['scope']|{key:'other'}} if key in ('property_id','environment') else {key:4 if key=='revision' else 'other'}))
        with self.assertRaises(ValueError):
            signal.bind_scope(self.scope,SimpleNamespace(property_id='other',environment='test'))

    def test_real_event_file_and_schedule_legacy(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'event.json';p.write_text(json.dumps({'inputs':self.inputs}))
            with patch.dict(os.environ,self.context|{'GITHUB_EVENT_PATH':str(p)},clear=True):
                self.assertEqual(signal.expected_signal(),self.scope)
            with patch.dict(os.environ,{'GITHUB_EVENT_NAME':'schedule'},clear=True):
                self.assertIsNone(signal.expected_signal())

    def test_channel_checks_each_read_and_closes_on_mismatch(self):
        channel=MagicMock();channel.document=self.descriptor;channel.payload=b'{}'
        receiver=MagicMock(return_value=(Path('private'),self.descriptor))
        modules={'chillout':MagicMock(), 'chillout.catalogue_files':MagicMock(receive=receiver),
                 'chillout.http_catalogue':MagicMock(HttpCatalogue=MagicMock(return_value=channel))}
        scope=SimpleNamespace(property_id='sjekkpris-no',environment='test')
        with patch.dict('sys.modules',modules),patch.dict(os.environ,{'CATALOGUE_HTTP_URL':'https://example.invalid','CHILLOUT_READ_KEY':'synthetic'}),patch.object(daily_pages,'receiver_scope',return_value=(scope,1024,{})),patch.object(daily_pages,'expected_signal',return_value=self.scope):
            read=daily_pages.channel_receiver(Path('scope'),Path('private'))
            self.assertEqual(read()[1],self.descriptor)
            receiver.return_value=(Path('private'),self.descriptor|{'revision':4})
            with self.assertRaisesRegex(ValueError,'descriptor'):
                read()
            self.assertEqual(channel.close.call_count,2)
            receiver.side_effect=ValueError('expired_or_revoked')
            with self.assertRaisesRegex(ValueError,'expired_or_revoked'):
                read()
            self.assertEqual(channel.close.call_count,3)

    def test_preflight_mismatch_preserves_private_checkpoint_before_receive(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            current=root/'catalogues/current.json'
            current.parent.mkdir()
            current.write_bytes(b'{"previous":"checkpoint"}')
            delivery=current.parent/'previous/catalogue.json'
            delivery.parent.mkdir()
            delivery.write_bytes(b'{"previous":"private delivery"}')
            before={p.relative_to(root):p.read_bytes() for p in root.rglob('*') if p.is_file()}
            def commit_checkpoint(*args, **kwargs):
                current.write_bytes(b'{"unexpected":"replacement"}')
                delivery.write_bytes(b'{"unexpected":"delivery mutation"}')
                return delivery,self.descriptor
            receiver=MagicMock(side_effect=commit_checkpoint)
            channel=MagicMock()
            channel.document=self.descriptor|{'revision':4}
            channel.payload=b'{}'
            modules={'chillout':MagicMock(),
                     'chillout.catalogue_files':MagicMock(receive=receiver),
                     'chillout.http_catalogue':MagicMock(HttpCatalogue=MagicMock(return_value=channel))}
            scope=SimpleNamespace(property_id='sjekkpris-no',environment='test')
            with patch.dict('sys.modules',modules),patch.dict(os.environ,{'CATALOGUE_HTTP_URL':'https://example.invalid','CHILLOUT_READ_KEY':'synthetic'}),patch.object(daily_pages,'receiver_scope',return_value=(scope,1024,{})),patch.object(daily_pages,'expected_signal',return_value=self.scope):
                read=daily_pages.channel_receiver(Path('scope'),root)
                # Both initial receive and a subsequent current read fail before commit.
                for intermediate in (False, True):
                    if intermediate:
                        channel.document=self.descriptor
                        read()  # Establish a verified checkpoint before the later mismatch.
                        receiver.assert_called_once()
                        receiver.reset_mock()
                        before={p.relative_to(root):p.read_bytes()
                                for p in root.rglob('*') if p.is_file()}
                        channel.document=self.descriptor|{'revision':4}
                    with self.assertRaisesRegex(ValueError,'catalogue_signal_descriptor'):
                        read()
                    receiver.assert_not_called()
                    self.assertEqual(before,{p.relative_to(root):p.read_bytes()
                                             for p in root.rglob('*') if p.is_file()})
                self.assertEqual(channel.preflight.call_count,3)
                self.assertEqual(channel.close.call_count,3)

    def test_bad_signal_stops_before_http(self):
        modules={'chillout':MagicMock(), 'chillout.catalogue_files':MagicMock(),
                 'chillout.http_catalogue':MagicMock()}
        with patch.dict('sys.modules',modules),patch.object(daily_pages,'receiver_scope',return_value=(None,1024,{})),patch.object(daily_pages,'expected_signal',side_effect=ValueError('bad_signal')):
            with self.assertRaises(ValueError):
                daily_pages.channel_receiver(Path('scope'),Path('private'))
            modules['chillout.http_catalogue'].HttpCatalogue.assert_not_called()

    def test_signal_bound_noop_and_cron_currentness_race(self):
        from test_catalogue_content import ContentTests
        case=ContentTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.metadata |= self.descriptor
        case.publish_fixture()
        renderer=MagicMock(side_effect=AssertionError('must not render'))
        def receive():
            signal.bind_descriptor(self.scope,case.metadata)
            return case.path,case.metadata
        result=case.run_job(receive=receive,receiver=renderer)
        self.assertEqual(result['status'],'content_unchanged')
        renderer.assert_not_called()
        # A cron/producer advance between the two reads cannot publish a substitute.
        count=0
        def changed():
            nonlocal count
            count+=1
            metadata=case.metadata if count==1 else case.metadata|{'revision':4}
            signal.bind_descriptor(self.scope,metadata)
            return case.path,metadata
        with self.assertRaisesRegex(ValueError,'catalogue_signal_descriptor'):
            case.run_job(receive=changed,receiver=renderer)
        renderer.assert_not_called()

    def test_workflow_keeps_serialization_and_defaults(self):
        text=Path('.github/workflows/pages.yml').read_text()
        self.assertIn('30 7,11,15,19 * * 0-6',text)
        self.assertIn('cancel-in-progress: false',text)
        self.assertIn("|| 'pages'",text)
        self.assertIn("format('catalogue-ready:{0}', inputs.catalogue_signal_id)",text)
        self.assertEqual(text.count('run: python -m tools.catalogue_ready_signal'),2)
        self.assertIn('ref: 58a549b75113efe4e9494fee0f576cff1dc7482e',text)
