"""Synthetic wire examples. No external reads, credentials or workflow execution."""
from contextlib import chdir
import copy
import hashlib
import io
import json
import os
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from test_delivery_candidate import fixture
from tools import daily_pages
from tools.catalogue_content import digest
from tools.catalogue_outcome import serialize_outcome
from tools.catalogue_ready_signal import REPO
from tools.daily_catalogue_job import inventory, publication_receipt, run_once

FIXTURES = Path(__file__).parent / 'fixtures'


def examples(root):
    # Reuse the actual content comparison, version keys and public receipt.
    scope = dict(property_id='sjekkpris-no', environment='test', locale='nb',
                 product_ids_sha256=digest(['synthetic-a', 'synthetic-b']))
    upper = dict(scope, product_ids_sha256=digest(['synthetic-a', 'synthetic-b', 'synthetic-c']))
    payload = root / 'synthetic.json'
    products = [{'identity': {'namespace': 'fixture', 'local_slug': slug}} for slug in ('old', 'new')]
    payload_data = {'locales': {'nb': {'products': products}}}
    payload.write_text(json.dumps(payload_data, sort_keys=True, separators=(',', ':')), encoding='utf-8')
    maps = root / 'maps'
    maps.mkdir()
    baseline_path = root / 'baseline'
    baseline_path.mkdir()
    fixture(baseline_path)
    def descriptor(number):
        data = dict(version='chillout.catalogue-files.v3', contract_version='chillout.catalogue-export.v1',
                    scope=scope, export_id='exp_'+str(number)*32, revision=number,
                    delivery_revision=number, manifest_sha256=str(number)*64,
                    payload_sha256=digest(payload_data), product_count=2, payload_product_count=2,
                    evaluated_at=f'2026-12-01T0{number}:00:00Z', expires_at='2026-12-02T00:00:00Z',
                    source_runs={'fixture': 'synthetic-run'},
                    selection=dict(version='chillout.catalogue-selection.v1', profile_sha256='a'*64,
                                   authorized_scope=upper))
        data['selection_sha256'] = digest({k:data[k] for k in
                                          ('selection','scope','payload_sha256','manifest_sha256')})
        return data

    def render(_source, out):
        out.mkdir()
        fixture(out)

    previous = publication_receipt(descriptor(1))
    for number, outcome in ((2, 'published'), (3, 'verified_noop')):
        data = descriptor(number)
        result = run_once(root=root/f'job-{number}', receiver=render,
                          receive_catalogue=lambda: (payload, data), published_receipt=lambda: previous,
                          expected_product_routes=lambda _: {'/p/new/', '/p/old/'},
                          semantic_baseline=baseline_path, presentation_root=maps,
                          renderer_fingerprint=lambda: 'd'*64)
        signal = dict(property_id='sjekkpris-no', environment='test', repository=REPO, workflow='pages.yml',
                      ref='main', export_id=data['export_id'], revision=number,
                      manifest_sha256=data['manifest_sha256'])
        inputs = dict(daily_catalogue='true', catalogue_property_id='sjekkpris-no',
                      catalogue_export_id=data['export_id'], catalogue_export_revision=str(number),
                      catalogue_manifest_sha256=data['manifest_sha256'], catalogue_signal_id=digest(signal))
        context = dict(GITHUB_REPOSITORY=REPO, GITHUB_REF='refs/heads/main', GITHUB_EVENT_NAME='workflow_dispatch',
                       GITHUB_RUN_ATTEMPT='1', GITHUB_WORKFLOW_REF=REPO+'/.github/workflows/pages.yml@refs/heads/main',
                       GITHUB_RUN_ID=str(10000+number), GITHUB_SHA='e'*40)
        binding = dict(deployment_id=7000+number-1, run_id=10000+number-1, artifact_id=8000+number-1,
                       artifact_sha256=str(number-1)*64, tree=inventory(baseline_path), served_receipt=previous)
        if outcome == 'published':
            baseline_path = root/f'job-{number}'/result['site']
            previous = json.loads((baseline_path/'catalogue-version.json').read_bytes())
        yield dict(inputs=inputs, context=context, descriptor=data, result=result, baseline=binding,
                   served_receipt=copy.deepcopy(previous), outcome=outcome,
                   pages_artifact_id=8000+number if outcome == 'published' else None)


class OutcomeTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.samples = list(examples(self.root))

    def test_baseline_artifact_binding_reuses_one_verified_download(self):
        receipt = self.samples[0]['baseline']['served_receipt']
        archive = io.BytesIO()
        with tarfile.open(fileobj=archive, mode='w') as tar:
            tar.add(self.root/'baseline', arcname='.')
            raw = json.dumps(receipt).encode()
            member = tarfile.TarInfo('catalogue-version.json')
            member.size = len(raw)
            tar.addfile(member, io.BytesIO(raw))
        package = io.BytesIO()
        with ZipFile(package, 'w') as zipped:
            zipped.writestr('artifact.tar', archive.getvalue())
        raw = package.getvalue()
        sha = hashlib.sha256(raw).hexdigest()
        artifact = dict(name='github-pages', expired=False, id=8001,
                        size_in_bytes=len(raw), digest='sha256:'+sha)
        root = self.root/'download'
        root.mkdir()
        def write_package(*args, stdout, **kwargs):
            stdout.write(raw)
            return download.return_value

        with (patch.object(daily_pages, 'deployment_history', return_value=iter([(7001, 10001, 'e'*40, 'github-pages-routine', 9)])),
              patch.object(daily_pages, '_deployment_evidence', return_value=(artifact, None)),
              patch.object(daily_pages, 'baseline'), patch.object(daily_pages, 'read_served_receipt', return_value=receipt),
              patch.object(daily_pages.subprocess, 'run') as download):
            download.side_effect = write_package
            download.return_value.returncode = 0
            binding = daily_pages.download_baseline(root)
        download.assert_called_once()
        self.assertEqual(binding['artifact_id'], 8001)
        self.assertEqual(binding['artifact_sha256'], sha)
        self.assertEqual(binding['tree'], inventory(root/'baseline'))

    def test_receiver_stages_only_verified_outcomes_outside_site(self):
        published, noop = self.samples
        root = self.root/'sjekkpris-daily'
        root.mkdir()
        (root/'release.json').write_text(json.dumps({'baseline': published['baseline'], 'result': published['result']}))
        site = (self.root/'job-2'/published['result']['site']).rename(self.root/'_site')
        wire = self.root/'catalogue-outcome.json'
        event = self.root/'event.json'
        event.write_text(json.dumps({'inputs': published['inputs']}))
        context = published['context'] | {'GITHUB_EVENT_PATH': str(event), 'GITHUB_OUTPUT': str(self.root/'output')}
        with (chdir(self.root), patch.dict(os.environ, context, clear=True),
              patch.object(daily_pages, 'received_catalogue', return_value=(None, published['descriptor'])),
              patch.object(daily_pages, 'read_served_receipt') as read):
            read.return_value = {}
            with self.assertRaisesRegex(ValueError, 'published_receipt_not_observed'):
                daily_pages.verify_publication(root, pages_artifact_id=8002)
            self.assertFalse(wire.exists())
            read.return_value = published['served_receipt']
            daily_pages.verify_publication(root)
            self.assertFalse(wire.exists())
            daily_pages.verify_publication(root, pages_artifact_id=8002)
            self.assertEqual(wire.read_bytes(), serialize_outcome(**published))
            wire.unlink()
            event.write_text(json.dumps({'inputs': noop['inputs']}))
            os.environ.update(noop['context'])
            daily_pages.stage_verified_noop(root, noop['descriptor'], noop['result'], noop['baseline'])
            self.assertEqual(wire.read_bytes(), serialize_outcome(**noop))
            self.assertEqual(read.call_count, 3)
            self.assertFalse((site/wire.name).exists())
            wire.unlink()
            (site/'index.html').write_text('changed')
            with self.assertRaisesRegex(ValueError, 'public_baseline_changed'):
                daily_pages.stage_verified_noop(root, noop['descriptor'], noop['result'], noop['baseline'])
            self.assertFalse(wire.exists())

    def test_schedule_uses_verified_descriptor_and_preserves_wire_bytes(self):
        root = self.root/'sjekkpris-daily'
        root.mkdir()
        published, noop = self.samples
        (root/'release.json').write_text(json.dumps({'baseline': published['baseline'], 'result': published['result']}))
        (self.root/'job-2'/published['result']['site']).rename(self.root/'_site')
        output = self.root/'output'
        wire = self.root/'catalogue-outcome.json'
        context = published['context'] | {'GITHUB_EVENT_NAME': 'schedule', 'GITHUB_OUTPUT': str(output)}
        with (chdir(self.root), patch.dict(os.environ, context, clear=True),
              patch.object(daily_pages, 'received_catalogue', return_value=(None, published['descriptor'])),
              patch.object(daily_pages, 'read_served_receipt', return_value=published['served_receipt'])):
            daily_pages.verify_publication(root, pages_artifact_id=8002)
            self.assertEqual(wire.read_bytes(), serialize_outcome(**published))
            wire.unlink()
            os.environ['GITHUB_RUN_ID'] = noop['context']['GITHUB_RUN_ID']
            daily_pages.stage_verified_noop(root, noop['descriptor'], noop['result'], noop['baseline'])
            self.assertEqual(wire.read_bytes(), serialize_outcome(**noop))
            self.assertEqual(output.read_text().splitlines(),
                             ['outcome_signal_id='+sample['inputs']['catalogue_signal_id'] for sample in self.samples])

    def test_schedule_rejects_unbound_evidence(self):
        for original in self.samples:
            sample = copy.deepcopy(original)
            sample['inputs'] = {}
            sample['context']['GITHUB_EVENT_NAME'] = 'schedule'
            for field in ('GITHUB_EVENT_NAME', 'GITHUB_REPOSITORY', 'GITHUB_REF',
                          'GITHUB_RUN_ATTEMPT', 'GITHUB_WORKFLOW_REF'):
                with self.subTest(outcome=sample['outcome'], field=field), self.assertRaises(ValueError):
                    serialize_outcome(**dict(sample, context=sample['context'] | {field: 'wrong'}))
            with self.assertRaises(ValueError):
                serialize_outcome(**dict(sample, inputs=original['inputs']))
            for key, wrong in (('revision', 999), ('export_id', 'exp_'+'9'*32),
                               ('manifest_sha256', 'f'*64), ('payload_sha256', '0'*64),
                               ('scope', sample['descriptor']['selection']['authorized_scope'])):
                with self.subTest(outcome=sample['outcome'], field=key), self.assertRaises(ValueError):
                    serialize_outcome(**dict(sample, descriptor=sample['descriptor'] | {key: wrong}))

    def test_exact_wire_bytes_and_delivered_scope(self):
        for sample in self.samples:
            wire = serialize_outcome(**sample)
            self.assertEqual(wire, (FIXTURES / ('catalogue-outcome-'+sample['outcome']+'.json')).read_bytes())
            value = json.loads(wire)
            self.assertEqual(value['version'], 'chillout.catalogue-outcome.v1')
            self.assertEqual(value['scope_sha256'], digest(sample['descriptor']['scope']))
            self.assertNotEqual(value['scope_sha256'], digest(sample['descriptor']['selection']['authorized_scope']))
            self.assertEqual(value['served_receipt_sha256'], digest(sample['served_receipt']))
            self.assertEqual(value['baseline_receipt_sha256'], digest(sample['baseline']['served_receipt']))
            self.assertNotIn(b'synthetic-', wire)
            self.assertNotIn(b'product_ids', wire)
            self.assertNotIn(b'export_id', wire)
            self.assertNotIn(b'authorized_scope', wire)
            self.assertEqual(wire, serialize_outcome(**sample))

    def test_noop_preserves_prior_version_even_when_received_version_differs(self):
        published, noop = (json.loads(serialize_outcome(**s)) for s in self.samples)
        self.assertEqual(published['pages_artifact_id'], 8002)
        self.assertIsNone(noop['pages_artifact_id'])
        self.assertEqual(noop['baseline_artifact_id'], published['pages_artifact_id'])
        self.assertEqual(published['received_catalogue_version_sha256'], published['served_catalogue_version_sha256'])
        self.assertEqual(noop['served_catalogue_version_sha256'], published['served_catalogue_version_sha256'])
        self.assertNotEqual(noop['received_catalogue_version_sha256'], noop['served_catalogue_version_sha256'])
        self.assertEqual(noop['baseline_receipt_sha256'], noop['served_receipt_sha256'])

    def test_pages_artifact_id_must_match_outcome(self):
        published, noop = self.samples
        for sample, invalid_id in ((published, None), (published, 0), (published, True),
                                   (noop, 8003), (noop, noop['baseline']['artifact_id'])):
            with self.subTest(outcome=sample['outcome'], pages_artifact_id=invalid_id):
                with self.assertRaises(ValueError):
                    serialize_outcome(**dict(sample, pages_artifact_id=invalid_id))

    def test_noop_rejects_foreign_payload_even_if_both_receipt_objects_match(self):
        sample = copy.deepcopy(self.samples[1])
        for receipt in (sample['served_receipt'], sample['baseline']['served_receipt']):
            receipt['payload_sha256'] = '0'*64
        with self.assertRaises(ValueError):
            serialize_outcome(**sample)

    def test_conflicting_evidence_never_serializes(self):
        for sample in self.samples:
            for where, key, wrong in (
                ('inputs', 'catalogue_signal_id', '0'*64),
                ('context', 'GITHUB_RUN_ATTEMPT', '2'),
                ('descriptor', 'manifest_sha256', '0'*64),
                ('descriptor', 'payload_sha256', '0'*64),
                ('descriptor', 'revision', 99),
                ('descriptor', 'scope', sample['descriptor']['selection']['authorized_scope']),
                ('result', 'status', 'failed'),
                ('result', 'catalogue_version_sha256', '0'*64),
                ('served_receipt', 'payload_sha256', '0'*64),
                ('baseline', 'tree', 'bad'),
                ('baseline', 'artifact_id', 0),
            ):
                with self.subTest(outcome=sample['outcome'], where=where, key=key):
                    changed = copy.deepcopy(sample)
                    changed[where][key] = wrong
                    with self.assertRaises(ValueError):
                        serialize_outcome(**changed)
            with self.assertRaises(ValueError):
                serialize_outcome(**dict(sample, outcome='unknown'))
        with self.assertRaises(ValueError):
            serialize_outcome(**dict(self.samples[0], outcome='verified_noop'))
        with self.assertRaises(ValueError):
            serialize_outcome(**dict(self.samples[1], outcome='published'))


class PublicationChain(unittest.TestCase):
    def setUp(self):
        self.root = TemporaryDirectory()
        self.addCleanup(self.root.cleanup)
        self.path = Path(self.root.name)
        with TemporaryDirectory() as directory:
            self.publication = next(examples(Path(directory)))
        self.receipt = self.publication['baseline']['served_receipt']
        content = json.dumps(self.receipt).encode()
        tar = io.BytesIO()
        with tarfile.open(fileobj=tar, mode='w') as bundle:
            for key, data in [('index.html', b'fixture'), ('catalogue-version.json', content)]:
                member = tarfile.TarInfo(key)
                member.size = len(data)
                bundle.addfile(member, io.BytesIO(data))
        (self.path/'index.html').write_bytes(b'fixture')
        (self.path/'catalogue-version.json').write_bytes(content)
        self.tree = inventory(self.path)
        self.site = tar.getvalue()
        self.raw = {}
        self.data = {}

    def artifact(self, run, aid, name, filename, data):
        buf = io.BytesIO()
        with ZipFile(buf, 'w') as archive:
            archive.writestr(filename, data)
        raw = self.raw[aid] = buf.getvalue()
        return dict(name=name, id=aid, expired=False, size_in_bytes=len(raw),
                    digest='sha256:'+hashlib.sha256(raw).hexdigest(),
                    workflow_run=dict(id=run, head_sha='e'*40))

    def chain(self, length, **changes):
        prefix = f'repos/{REPO}/'
        rows = []
        for i in range(1, length+1):
            dep, run, job = 100+i, 200+i, 300+i
            rows.append(dict(id=dep, sha='e'*40, environment='github-pages-routine'))
            self.data[prefix+f'deployments/{dep}/statuses?per_page=1'] = [
                dict(state='success' if i == length else 'inactive',
                     log_url=f'https://github.com/{REPO}/actions/runs/{run}/job/{job}')]
            base = prefix+f'actions/runs/{run}'
            self.data[base] = dict(id=run, head_sha='e'*40, head_branch='main', status='completed',
                conclusion='success', run_attempt=1, event='schedule', path='.github/workflows/pages.yml',
                repository=dict(full_name=REPO), head_repository=dict(full_name=REPO))
            result = 'success' if i == 1 else 'skipped'
            steps = [dict(name=name, conclusion=conclusion, status='completed') for name, conclusion in [
                ('Run actions/upload-pages-artifact@fc324d3547104276b827a68afc52ff2a11cc49c9','success'),
                ('Publish fixed-scope catalogue through ordinary Pages',result),
                ('Verify served catalogue version',result), ('Retain verified catalogue outcome','success')]]
            self.data[base+'/jobs?filter=all&per_page=100'] = dict(total_count=2, jobs=[
                dict(id=job, run_id=run, run_attempt=1, name='daily-catalogue',
                     status='completed', conclusion='success', steps=steps),
                dict(id=job+100, run_id=run, run_attempt=1, name='publish-approved',
                     status='completed', conclusion='skipped', steps=[])])
            pages = self.artifact(run, 400+i, 'github-pages', 'artifact.tar', self.site)
            artifacts = [pages]
            if i == 1:
                self.origin = pages
            else:
                doc = json.loads((FIXTURES/'catalogue-outcome-verified_noop.json').read_bytes())
                doc.update(run_id=run, baseline_deployment_id=101, baseline_run_id=201,
                           baseline_artifact_id=401, baseline_artifact_sha256=self.origin['digest'][7:],
                           baseline_tree_sha256=self.tree, payload_sha256=self.receipt['payload_sha256'],
                           served_catalogue_version_sha256=self.receipt['catalogue_version_sha256'],
                           served_receipt_sha256=digest(self.receipt), baseline_receipt_sha256=digest(self.receipt))
                if i == length:
                    doc.update(changes)
                wire = json.dumps(doc, sort_keys=True, separators=(',', ':')).encode()
                artifacts.append(self.artifact(run, 500+i, f"catalogue-outcome-{doc['signal_id']}-1",
                                               'catalogue-outcome.json', wire))
            self.data[base+'/artifacts?per_page=100'] = dict(total_count=len(artifacts), artifacts=artifacts)
        self.data[prefix+'deployments?environment=github-pages-routine&per_page=30'] = rows
        self.data[prefix+'deployments?environment=github-pages&per_page=30'] = []

    def read(self):
        from types import SimpleNamespace
        def get(cmd, **kw):
            raw = self.raw[int(cmd[-1].split('/')[-2])]
            if 'stdout' in kw:
                kw['stdout'].write(raw)
            return SimpleNamespace(returncode=0, stdout=raw)
        with (patch('tools.owner_release.api', side_effect=self.data.__getitem__),
              patch.object(daily_pages, 'api', side_effect=self.data.__getitem__),
              patch.object(daily_pages.subprocess, 'run', side_effect=get),
              patch.object(daily_pages, 'read_served_receipt', return_value=self.receipt)):
            root = self.path/'test'
            root.mkdir()
            return daily_pages.download_baseline(root)

    def test_published(self):
        self.chain(1)
        self.assertEqual(self.read()['artifact_id'], 401)

    def test_noop_then_publish(self):
        self.chain(2)
        binding = self.read()
        self.assertEqual((binding['deployment_id'], binding['run_id'], binding['artifact_id']), (101,201,401))
        self.assertEqual(binding['latest_deployment_id'], 102)
        self.assertEqual(binding['artifact_sha256'], self.origin['digest'][7:])
        self.publication['baseline'] = binding
        doc = json.loads(serialize_outcome(**self.publication))
        self.assertEqual(doc['outcome'], 'published')
        self.assertEqual((doc['baseline_deployment_id'], doc['baseline_run_id'],
                          doc['baseline_artifact_id']), (101,201,401))
        self.assertEqual(doc['baseline_artifact_sha256'], self.origin['digest'][7:])
        self.assertEqual(doc['baseline_receipt_sha256'], digest(self.receipt))

    def test_multiple_noops(self):
        self.chain(3)
        self.assertEqual(self.read()['artifact_id'], 401)

    def test_missing_proof(self):
        self.chain(2)
        row = self.data[f'repos/{REPO}/actions/runs/202/artifacts?per_page=100']
        row['artifacts'].pop()
        row['total_count'] = 1
        with self.assertRaisesRegex(ValueError, 'baseline_outcome_missing'):
            self.read()

    def test_contradictory_binding(self):
        self.chain(3, baseline_artifact_id=402)
        with self.assertRaisesRegex(ValueError, 'baseline_origin_mismatch'):
            self.read()

    def test_tree_mismatch(self):
        self.chain(2, baseline_tree_sha256='f'*64)
        with self.assertRaisesRegex(ValueError, 'baseline_outcome_mismatch'):
            self.read()

    def test_bad_digest(self):
        self.chain(2)
        self.raw[502] += b'x'
        with self.assertRaisesRegex(ValueError, 'baseline_outcome_digest'):
            self.read()

    def test_unexpected_pages_id(self):
        self.chain(2, pages_artifact_id=402)
        with self.assertRaisesRegex(ValueError, 'baseline_outcome_invalid'):
            self.read()

    def test_changed_latest_guard(self):
        self.chain(2)
        with patch.object(daily_pages, 'baseline', side_effect=ValueError('public_baseline_changed')) as verify:
            with self.assertRaisesRegex(ValueError, 'public_baseline_changed'):
                self.read()
        verify.assert_called_once_with(REPO, 102)

    def test_inconsistent_steps(self):
        self.chain(2)
        job = self.data[f'repos/{REPO}/actions/runs/202/jobs?filter=all&per_page=100']['jobs'][0]
        job['steps'][2]['conclusion'] = 'success'
        with self.assertRaisesRegex(ValueError, 'baseline_job_unverified'):
            self.read()

    def test_incomplete_history(self):
        self.chain(2)
        self.data[f'repos/{REPO}/deployments?environment=github-pages-routine&per_page=30'].pop(0)
        with self.assertRaisesRegex(ValueError, 'baseline_origin_missing'):
            self.read()
