"""Ordinary Pages job integration. Read current inputs, build once, verify before deploy.

GitHub performs publication through the existing pinned Pages action/environment.
No new scheduler, credentials, Core issuing, feed import or catalogue export.
"""
import base64
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import zipfile
import zlib
from pathlib import Path, PurePosixPath

from tools.daily_catalogue_job import read_served_receipt, run_once, inventory, checkpoint, publication_receipt
from tools.daily_catalogue_receiver import render_catalogue, expected_product_routes, product_scope_count, select_presentation, selection_scope
from tools.owner_release import api, baseline
from tools.catalogue_ready_signal import expected_signal, bind_scope, bind_descriptor, event_inputs, validate
from tools.catalogue_outcome import serialize_outcome

REPO = 'chillout-labs/sjekkpris-no'
MAX = 576 * 1024 * 1024


def failed_before_publication(run):
    """Only complete first-attempt evidence with both publishers unstarted is safe."""
    if (run.get('status') != 'completed' or run.get('conclusion') != 'failure'
            or run.get('run_attempt') != 1):
        return False
    result = api(f"repos/{REPO}/actions/runs/{run['id']}/jobs?filter=all&per_page=100")
    jobs = result.get('jobs', [])
    if result.get('total_count') != len(jobs) or not jobs:
        return False
    publishers = [j for j in jobs if j.get('name') in {'daily-catalogue', 'publish-approved'}]
    if len(publishers) != 2 or {j['name'] for j in publishers} != {'daily-catalogue', 'publish-approved'}:
        return False
    for job in publishers:
        if job.get('status') != 'completed':
            return False
        if job.get('conclusion') == 'skipped':
            continue
        if job.get('conclusion') != 'failure':
            return False
        name = ('Publish fixed-scope catalogue through ordinary Pages'
                if job['name'] == 'daily-catalogue' else 'Publish exactly the approved artifact')
        steps = [s for s in job.get('steps', []) if s.get('name') == name]
        if len(steps) != 1 or steps[0].get('status') != 'completed' or steps[0].get('conclusion') != 'skipped':
            return False
    return True


def unpack_presentation(encoded, expected, destination):
    raw = base64.b64decode(encoded, validate=True)
    if len(raw) > 128 * 1024 or not re.fullmatch('[a-f0-9]{64}', expected):
        raise ValueError('presentation_budget')
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError('presentation_hash')
    decompressor = zlib.decompressobj()
    data = decompressor.decompress(raw, 1024 * 1024 + 1)
    if len(data) > 1024 * 1024 or not decompressor.eof or decompressor.unused_data:
        raise ValueError('presentation_budget')
    document = json.loads(data)
    if set(document) != {'products.json', 'categories.json', 'scope.json'}:
        raise ValueError('presentation_files')
    for name, value in document.items():
        if (value.get('property_id'), value.get('environment'), value.get('locale')) != (
                'sjekkpris-no', 'test', 'nb'):
            raise ValueError('presentation_scope')
    scope = document['scope.json']
    product_scope_count(document['products.json']['products'], scope['product_ids'])
    destination.mkdir(mode=0o700)
    for name, value in document.items():
        p = destination / name
        p.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')
        p.chmod(0o600)


def reconcile_runs(rows, current_id, reconciled_id=''):
    prior = [r for r in rows if r['id'] != current_id and
             r['event'] in {'schedule', 'workflow_dispatch'} and r['head_branch'] == 'main']
    if not prior:
        return
    # A successful manual verification with both publishers skipped is not
    # evidence that an earlier daily attempt was reconciled.
    latest = None
    for candidate in sorted(prior, key=lambda r: r['id'], reverse=True):
        if candidate.get('status') != 'completed':
            raise ValueError('previous_pages_run_active_or_unknown')
        if str(candidate['id']) != reconciled_id and failed_before_publication(candidate):
            continue
        if candidate['event'] == 'workflow_dispatch' and candidate['status'] == 'completed' and candidate['conclusion'] == 'success':
            result = api(f"repos/{REPO}/actions/runs/{candidate['id']}/jobs?filter=latest&per_page=100")
            jobs = result.get('jobs', [])
            publishers = [j for j in jobs if j.get('name') in {'daily-catalogue', 'publish-approved'}]
            if (result.get('total_count') != len(jobs) or
                    {j.get('name') for j in publishers} != {'daily-catalogue', 'publish-approved'} or
                    len(publishers) != 2 or
                    any(j.get('status') != 'completed' for j in publishers)):
                raise ValueError('previous_pages_run_active_or_unknown')
            if all(j.get('conclusion') == 'skipped' for j in publishers):
                continue
        latest = candidate
        break
    if latest is None:
        if len(rows) >= 100:
            raise ValueError('previous_pages_history_incomplete')
        return
    if latest['status'] != 'completed':
        raise ValueError('previous_pages_run_active_or_unknown')
    if latest['conclusion'] != 'success' and str(latest['id']) != reconciled_id:
        raise ValueError('previous_pages_run_needs_reconciliation')


def deployment_history():
    rows = []
    for environment in ('github-pages','github-pages-routine'):
        rows.extend(api(f'repos/{REPO}/deployments?environment={environment}&per_page=30'))
    found = False
    for dep in sorted(rows,key=lambda row:row['id'],reverse=True):
        statuses = api(f"repos/{REPO}/deployments/{dep['id']}/statuses?per_page=1")
        if not statuses:
            raise ValueError('deployment_state_unknown')
        current_log = statuses[0].get('log_url', '')
        if re.fullmatch(r'https://github.com/chillout-labs/sjekkpris-no/actions/runs/' + re.escape(os.environ.get('GITHUB_RUN_ID','none')) + r'(?:/job/[0-9]+)?', current_log):
            continue
        state = statuses[0]['state']
        if state in {'queued', 'pending', 'in_progress'}:
            raise ValueError('deployment_active')
        if state in {'failure', 'error'}:
            continue
        if state == 'success' or (found and state == 'inactive'):
            match = re.fullmatch(r'https://github.com/chillout-labs/sjekkpris-no/actions/runs/([0-9]+)/job/([0-9]+)', statuses[0].get('log_url', ''))
            if not match:
                raise ValueError('baseline_run_binding_missing')
            found = True
            yield dep['id'], int(match[1]), dep['sha'], dep['environment'], int(match[2])
        else:
            raise ValueError('deployment_state_unknown')
    if not found:
        raise ValueError('baseline_deployment_missing')


def extract_site(tar_bytes, destination):
    destination.mkdir()
    total, seen = 0, set()
    with tarfile.open(fileobj=io.BytesIO(tar_bytes), mode='r:') as archive:
        for member in archive:
            name = member.name.removeprefix('./').rstrip('/')
            if member.isdir() and name in {'', '.'}:
                continue
            pure = PurePosixPath(name)
            if (pure.is_absolute() or name != pure.as_posix() or
                    any(p in {'.', '..'} or p.endswith('.') for p in pure.parts) or
                    re.search(r'[\\:\x00-\x20\x7f]', name) or
                    not (member.isfile() or member.isdir())):
                raise ValueError('baseline_archive_member')
            if member.isdir():
                continue
            if name.casefold() in seen or len(seen) >= 100000:
                raise ValueError('baseline_archive_duplicate')
            seen.add(name.casefold()); total += member.size
            if total > MAX:
                raise ValueError('baseline_archive_budget')
            target = destination / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.extractfile(member) as source, target.open('xb') as output:
                shutil.copyfileobj(source, output)
    if not (destination / 'index.html').is_file():
        raise ValueError('baseline_incomplete')


def _read_outcome(artifacts, run, steps):
    from tools.catalogue_outcome import VERSION
    from tools.catalogue_content import digest
    candidates = [a for a in artifacts if a['name'].startswith('catalogue-outcome-')]
    if len(candidates) != 1 or steps.get('Retain verified catalogue outcome') != 'success':
        raise ValueError('baseline_outcome_missing')
    artifact = candidates[0]
    if (artifact['expired'] or not 0 < artifact['size_in_bytes'] <= 65536
            or artifact['workflow_run']['id'] != run['id']
            or artifact['workflow_run']['head_sha'] != run['head_sha']):
        raise ValueError('baseline_outcome_binding')
    result = subprocess.run(['gh', 'api', f"repos/{REPO}/actions/artifacts/{artifact['id']}/zip"],
                            capture_output=True, timeout=30)
    raw = result.stdout
    if (result.returncode or len(raw) != artifact['size_in_bytes']
            or 'sha256:'+hashlib.sha256(raw).hexdigest() != artifact['digest']):
        raise ValueError('baseline_outcome_digest')
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        if (archive.namelist() != ['catalogue-outcome.json']
                or archive.getinfo('catalogue-outcome.json').file_size > 16384):
            raise ValueError('baseline_outcome_layout')
        wire = archive.read('catalogue-outcome.json')
    doc = json.loads(wire)
    hashes = {'signal_id', 'manifest_sha256', 'scope_sha256', 'payload_sha256',
              'received_catalogue_version_sha256', 'served_catalogue_version_sha256',
              'served_receipt_sha256', 'baseline_artifact_sha256', 'baseline_tree_sha256',
              'baseline_receipt_sha256'}
    ids = {'run_id', 'run_attempt', 'delivery_revision', 'baseline_deployment_id',
           'baseline_run_id', 'baseline_artifact_id'}
    if (set(doc) != hashes | ids | {'version', 'head_sha', 'pages_artifact_id', 'outcome'}
            or any(not re.fullmatch('[0-9a-f]{64}', doc[k]) for k in hashes)
            or any(type(doc[k]) is not int or doc[k] < 1 for k in ids)
            or hashlib.sha256(wire).hexdigest() != digest(doc)
            or doc['version'] != VERSION or doc['outcome'] != 'verified_noop'
            or doc['pages_artifact_id'] is not None or doc['run_attempt'] != 1
            or doc['run_id'] != run['id'] or doc['head_sha'] != run['head_sha']
            or artifact['name'] != f"catalogue-outcome-{doc['signal_id']}-1"):
        raise ValueError('baseline_outcome_invalid')
    return doc


def _deployment_evidence(entry):
    dep, run_id, sha, environment, job_id = entry
    prefix = f'repos/{REPO}/actions/runs/{run_id}'
    run = api(prefix)
    if (run['status'] != 'completed' or run['conclusion'] != 'success'
            or run['repository']['full_name'] != REPO or run['head_repository']['full_name'] != REPO
            or run['id'] != run_id or run['head_sha'] != sha or run['head_branch'] != 'main'
            or run['run_attempt'] != 1 or run['path'] != '.github/workflows/pages.yml'
            or run['event'] not in ('schedule', 'workflow_dispatch')):
        raise ValueError('baseline_run_unverified')
    response = api(prefix+'/jobs?filter=all&per_page=100')
    jobs = response['jobs']
    publishers = [j for j in jobs if j['name'] in ('daily-catalogue', 'publish-approved')]
    daily = environment == 'github-pages-routine'
    job_name = 'daily-catalogue' if daily else 'publish-approved'
    if (response['total_count'] != len(jobs) or len(publishers) != 2
            or {j['name'] for j in publishers} != {'daily-catalogue', 'publish-approved'}
            or any(j['status'] != 'completed' or j['run_attempt'] != 1 or j['run_id'] != run_id
                   or j['conclusion'] != ('success' if j['name'] == job_name else 'skipped')
                   for j in publishers)):
        raise ValueError('baseline_job_unverified')
    job = next(j for j in publishers if j['name'] == job_name)
    name = ('Publish fixed-scope catalogue through ordinary Pages' if daily
            else 'Publish exactly the approved artifact')
    steps = {s['name']: s['conclusion'] for s in job['steps']}
    upload = 'Run actions/upload-pages-artifact@fc324d3547104276b827a68afc52ff2a11cc49c9'
    if (environment not in ('github-pages-routine', 'github-pages')
            or job['id'] != job_id or steps.get(upload) != 'success'
            or any(sum(s['name'] == key for s in job['steps']) != 1 for key in (name, upload))
            or any(s['status'] != 'completed' for s in job['steps'])
            or steps.get(name) not in ('success', 'skipped')):
        raise ValueError('baseline_job_unverified')
    result = api(prefix+'/artifacts?per_page=100')
    rows = result['artifacts']
    matching = [a for a in rows if a['name'] == 'github-pages' and not a['expired']]
    if result['total_count'] != len(rows) or len(matching) != 1:
        raise ValueError('baseline_artifact_missing_or_ambiguous')
    artifact = matching[0]
    if (not 0 < artifact['size_in_bytes'] <= MAX or
            not re.fullmatch(r'sha256:[a-f0-9]{64}', artifact.get('digest') or '')
            or artifact['workflow_run']['id'] != run_id or artifact['workflow_run']['head_sha'] != sha):
        raise ValueError('baseline_artifact_digest_missing')
    if daily and sum(s['name'] == 'Verify served catalogue version' for s in job['steps']) != 1:
        raise ValueError('baseline_job_unverified')
    if steps[name] == 'success':
        if daily and steps.get('Verify served catalogue version') != 'success':
            raise ValueError('baseline_job_unverified')
        return artifact, None
    if not daily or steps.get('Verify served catalogue version') != 'skipped':
        raise ValueError('baseline_job_unverified')
    return artifact, _read_outcome(rows, run, steps)


def download_baseline(root):
    history = deployment_history()
    entry = next(history)
    dep, run_id = entry[:2]
    artifact, proof = _deployment_evidence(entry)
    local = root / 'baseline.zip'
    with local.open('xb') as output:
        result = subprocess.run(['gh','api',f"repos/{REPO}/actions/artifacts/{artifact['id']}/zip"],
                                stdout=output, stderr=subprocess.PIPE, timeout=120)
    if result.returncode or local.stat().st_size > MAX:
        raise ValueError('baseline_download_failed')
    if 'sha256:'+hashlib.sha256(local.read_bytes()).hexdigest() != artifact['digest']:
        raise ValueError('baseline_download_hash')
    with zipfile.ZipFile(local) as archive:
        if archive.namelist() != ['artifact.tar'] or archive.getinfo('artifact.tar').file_size > MAX:
            raise ValueError('baseline_artifact_layout')
        extract_site(archive.read('artifact.tar'), root / 'baseline')
    print('daily_pages_phase=baseline_receipt', flush=True)
    served = read_served_receipt()
    receipt = root / 'baseline/catalogue-version.json'
    if (json.loads(receipt.read_text()) if receipt.exists() else None) != served:
        raise ValueError('baseline_served_receipt_mismatch')
    print('daily_pages_phase=baseline_identity', flush=True)
    baseline(REPO, dep)
    print('daily_pages_phase=baseline_inventory', flush=True)
    from tools.catalogue_content import digest
    tree = inventory(root/'baseline')
    origin = dep
    proofs = []
    while proof is not None:
        if (not served or proof['served_receipt_sha256'] != digest(served)
                or proof['baseline_receipt_sha256'] != digest(served)
                or proof['served_catalogue_version_sha256'] != served['catalogue_version_sha256']
                or proof['payload_sha256'] != served['payload_sha256']
                or proof['delivery_revision'] < served['delivery_revision']
                or proof['baseline_tree_sha256'] != tree):
            raise ValueError('baseline_outcome_mismatch')
        proofs.append(proof)
        previous = next(history, None)
        if not previous or previous[0] >= origin:
            raise ValueError('baseline_origin_missing')
        origin, run_id = previous[:2]
        artifact, proof = _deployment_evidence(previous)
    sha = artifact['digest'].removeprefix('sha256:')
    for proof in proofs:
        if (proof['baseline_deployment_id'], proof['baseline_run_id'],
                proof['baseline_artifact_id'], proof['baseline_artifact_sha256']) != (
                origin, run_id, artifact['id'], sha):
            raise ValueError('baseline_origin_mismatch')
    return {'deployment_id': origin, 'run_id': run_id, 'artifact_id': artifact['id'],
            'artifact_sha256': sha, 'tree': tree, 'served_receipt': served,
            'latest_deployment_id': dep}


def presentation_documents(scope_path):
    return {name: json.loads((scope_path.parent/name).read_text())
            for name in ('scope.json', 'products.json', 'categories.json')}


def receiver_scope(scope_path, metadata=None, payload=None):
    """Existing exact Scope by default; separately configured selection opt-in."""
    from chillout.catalogue_files import Scope
    config = json.loads(scope_path.read_text())
    limit = config.pop('max_payload_bytes')
    selection = config.pop('selection', None)
    config['product_ids'] = tuple(config['product_ids'])
    upper = Scope(**config)
    if selection is None:
        return upper, limit, {}
    if (not isinstance(selection, dict) or set(selection) != {'version', 'profile_sha256'}
            or selection['version'] != 'chillout.catalogue-selection.v1'):
        raise ValueError('selection_configuration_invalid')
    if metadata is None or payload is None:
        # Preflight needs only the established byte limit, no inferred authority.
        return upper, limit, None
    exact = selection_scope(presentation_documents(scope_path), metadata, payload,
                            profile_sha256=selection['profile_sha256'])
    exact['product_ids'] = tuple(exact['product_ids'])
    return Scope(**exact), limit, dict(authorized_scope=upper,
                                      profile_sha256=selection['profile_sha256'])


def selected_documents(scope_path, metadata, payload, *, baseline_path=None):
    scope, _, options = receiver_scope(scope_path, metadata, payload)
    if not options:
        return None
    products, categories = set(), set()
    if baseline_path is not None:
        from tools.delivery_candidate import inspect
        _, products, categories = inspect(baseline_path)
    return select_presentation(presentation_documents(scope_path),
        {k: getattr(scope, k) for k in ('property_id', 'environment', 'locale', 'product_ids')},
        payload, published_product_routes=products, published_category_routes=categories)


def channel_receiver(scope_path, root):
    print('daily_pages_phase=receiver_import', flush=True)
    from chillout.catalogue_files import Scope, receive
    from chillout.http_catalogue import HttpCatalogue
    scope, limit, _ = receiver_scope(scope_path)
    expected = expected_signal()
    bind_scope(expected, scope)
    def read():
        print('daily_pages_phase=catalogue_read', flush=True)
        channel = HttpCatalogue(os.environ['CATALOGUE_HTTP_URL'],os.environ['CHILLOUT_READ_KEY'],limit=limit)
        try:
            # Fit reads inside the existing 20-minute job, including build/recheck.
            import httpx
            channel.client.timeout = httpx.Timeout(180, connect=5)
            channel.preflight()
            bind_descriptor(expected, channel.document)
            from chillout.catalogue_files import read_json
            exact, _, options = receiver_scope(scope_path, channel.document, read_json(channel.payload))
            # The existing verifier checks descriptor, payload checksum, expiry
            # and exact/upper binding before committing its private checkpoint.
            result = receive(channel,scope=exact,destination=root/'catalogues',limit=limit, **options)
            bind_descriptor(expected, result[1])
            return result
        finally:
            channel.close()
    return read


def received_catalogue(root):
    """Revalidate private per-run checkpoint; never refetch to paper over a failure."""
    from datetime import UTC, datetime
    from chillout.catalogue_files import Scope, descriptor_check, payload_check
    from chillout.catalogue_files import read_json
    from chillout.product_plan import private_read
    scope_path = root/'presentation/scope.json'
    _, limit, _ = receiver_scope(scope_path)
    raw_metadata = private_read(root/'catalogues/current.json', 32*1024)
    unverified = read_json(raw_metadata)
    export_id = unverified.get('export_id')
    if not isinstance(export_id, str) or not re.fullmatch('exp_[a-f0-9]{32}', export_id):
        raise ValueError('received_catalogue_identity_invalid')
    path = root/'catalogues'/export_id/'catalogue.json'
    raw = private_read(path, limit)
    payload = read_json(raw)
    scope, _, options = receiver_scope(scope_path, unverified, payload)
    metadata = descriptor_check(raw_metadata, scope, now=datetime.now(UTC), limit=limit, **options)
    if len(raw) != metadata['payload_bytes'] or hashlib.sha256(raw).hexdigest() != metadata['payload_sha256']:
        raise ValueError('received_catalogue_changed')
    payload_check(raw, scope, limit=limit, expected_count=metadata['payload_product_count'])
    if options:
        selected_documents(scope_path, metadata, payload)
    else:
        expected_product_routes(payload)
    bind_descriptor(expected_signal(), metadata)
    return path, metadata


def receive_current(root):
    root.mkdir(mode=0o700)
    print('daily_pages_phase=presentation', flush=True)
    unpack_presentation(os.environ['CATALOGUE_PRESENTATION_B64'],os.environ['CATALOGUE_PRESENTATION_SHA256'],root/'presentation')
    os.environ['CATALOGUE_PRESENTATION_ROOT'] = str(root/'presentation')
    channel_receiver(root/'presentation/scope.json', root)()
    path, metadata = received_catalogue(root)
    products = json.loads(path.read_bytes())['locales']['nb']['products']
    offers = [offer for product in products for offer in product['offers']]
    # Digest binds exact price/stock/freshness observations without logging raw offers.
    observations = [{k: offer[k] for k in ('item_price', 'availability', 'last_confirmed_at', 'stale')}
                    for offer in offers]
    report = publication_receipt(metadata) | {
        'status': 'catalogue_received', 'published': False,
        'products': len(products), 'offers': len(offers),
        'priced_offers': sum(o['item_price'] is not None for o in offers),
        'stale_offers': sum(o['stale'] is True for o in offers),
        'stock_counts': {status: sum(o['availability']['status'] == status for o in offers)
                         for status in ('in_stock', 'out_of_stock', 'backorder', 'preorder', 'unknown')},
        'revision': metadata['revision'], 'expires_at': metadata['expires_at'],
        'observations_sha256': hashlib.sha256(json.dumps(observations, sort_keys=True,
                                               separators=(',', ':')).encode()).hexdigest(),
    }
    checkpoint(root/'receipt.json', report)
    print(json.dumps(report, sort_keys=True), flush=True)


def reuse_received_once(received, read_current):
    first = True
    def read():
        nonlocal first
        if first:
            first = False
            return received
        return read_current()
    return read


def _stage_outcome(root, *, inputs, descriptor, result, binding, served, outcome, pages_artifact_id):
    wire = serialize_outcome(inputs=inputs, context=os.environ, descriptor=descriptor,
                             result=result, baseline=binding, served_receipt=served,
                             outcome=outcome, pages_artifact_id=pages_artifact_id)
    # Keep one canonical member outside the public site and private input tree.
    destination = root.parent / 'catalogue-outcome.json'
    with destination.open('xb') as stream:
        stream.write(wire)
    # The name and member must refer to the same checked signal, even on schedule.
    with open(os.environ['GITHUB_OUTPUT'], 'a') as output:
        output.write('outcome_signal_id=' + json.loads(wire)['signal_id'] + '\n')


def stage_verified_noop(root, descriptor, result, binding):
    inputs = event_inputs()
    if os.environ.get('GITHUB_EVENT_NAME') != 'schedule' and not validate(inputs, os.environ):
        return
    # run_once already verified the served receipt and rechecked the inputs.
    if inventory(Path('_site')) != binding['tree']:
        raise ValueError('public_baseline_changed')
    _stage_outcome(root, inputs=inputs, descriptor=descriptor, result=result, binding=binding,
                   served=binding['served_receipt'], outcome='verified_noop', pages_artifact_id=None)


def verify_publication(root, *, pages_artifact_id=None):
    saved = json.loads((root/'release.json').read_text())
    expected = json.loads(Path('_site/catalogue-version.json').read_text())
    served = read_served_receipt()
    if served != expected:
        raise ValueError('published_receipt_not_observed_no_automatic_retry')
    # Existing verification also runs without a supplied Pages artifact ID.
    if pages_artifact_id is None:
        return
    inputs = event_inputs()
    if os.environ.get('GITHUB_EVENT_NAME') != 'schedule' and not validate(inputs, os.environ):
        return
    if inventory(Path('_site')) != saved['result']['site_tree_sha256']:
        raise ValueError('candidate_changed_before_publication')
    _, descriptor = received_catalogue(root)
    _stage_outcome(root, inputs=inputs, descriptor=descriptor, result=saved['result'],
                   binding=saved['baseline'], served=served, outcome='published',
                   pages_artifact_id=pages_artifact_id)


def main():
    root = Path(os.environ['RUNNER_TEMP'])/'sjekkpris-daily'
    if (os.environ['GITHUB_REPOSITORY'] != REPO or os.environ['GITHUB_REF'] != 'refs/heads/main'
            or os.environ['GITHUB_RUN_ATTEMPT'] != '1' or os.environ['CATALOGUE_DAILY_ENABLED'] != 'true'):
        raise ValueError('routine_main_activation_required')
    if sys.argv[1:] == ['receive']:
        receive_current(root)
        return
    if sys.argv[1:] == ['recheck']:
        print('daily_pages_phase=recheck', flush=True)
        saved = json.loads((root/'release.json').read_text())
        baseline(REPO,saved['baseline']['latest_deployment_id'])
        if read_served_receipt() != saved['baseline']['served_receipt']:
            raise ValueError('public_baseline_changed')
        _, meta = channel_receiver(root/'presentation/scope.json',root)()
        from tools.daily_catalogue_job import version_key
        if version_key(meta) != saved['result']['catalogue_version_sha256']:
            raise ValueError('catalogue_changed_before_publication')
        if 'received_metadata_sha256' in saved['result']:
            from tools.catalogue_content import digest
            if digest(meta) != saved['result']['received_metadata_sha256']:
                raise ValueError('catalogue_changed_before_publication')
        if inventory(Path('_site')) != saved['result']['site_tree_sha256']:
            raise ValueError('candidate_changed_before_publication')
        return
    if sys.argv[1:] == ['verify']:
        print('daily_pages_phase=verify', flush=True)
        artifact_id = os.environ.get('PAGES_EXPECTED_ARTIFACT_ID')
        verify_publication(root, pages_artifact_id=int(artifact_id) if artifact_id else None)
        print('Published catalogue version verified.')
        return
    if sys.argv[1:]:
        raise ValueError('job_arguments')
    print('daily_pages_phase=reconcile', flush=True)
    rows = api(f'repos/{REPO}/actions/workflows/pages.yml/runs?branch=main&per_page=100')['workflow_runs']
    reconcile_runs(rows,int(os.environ['GITHUB_RUN_ID']),os.environ.get('CATALOGUE_RECONCILED_RUN_ID',''))
    os.environ['CATALOGUE_PRESENTATION_ROOT']=str(root/'presentation')
    os.environ['CATALOGUE_BASELINE_ROOT']=str(root/'baseline')
    received = received_catalogue(root)
    print('daily_pages_phase=baseline', flush=True)
    binding=download_baseline(root)
    print('daily_pages_phase=selection', flush=True)
    documents = selected_documents(root/'presentation/scope.json', received[1],
                                   json.loads(received[0].read_bytes()), baseline_path=root/'baseline')
    render_maps = root/'presentation'
    if documents is not None:
        render_maps = root/'selected-presentation'
        render_maps.mkdir(mode=0o700)
        for name, value in documents.items():
            target = render_maps/name
            target.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')
            target.chmod(0o600)
        os.environ['CATALOGUE_PRESENTATION_ROOT'] = str(render_maps)
    os.environ['CATALOGUE_AUTHORIZED_PRESENTATION_ROOT'] = str(root/'presentation')
    print('daily_pages_phase=receive_render', flush=True)
    from tools.catalogue_content import renderer_inputs
    result=run_once(root=root/'job',receiver=render_catalogue,
                    receive_catalogue=reuse_received_once(received, channel_receiver(root/'presentation/scope.json', root)),
                    published_receipt=read_served_receipt,expected_product_routes=expected_product_routes,
                    semantic_baseline=root/'baseline',presentation_root=render_maps,
                    renderer_fingerprint=renderer_inputs)
    ready=result['status']=='candidate_ready'
    if ready:
        shutil.copytree(root/'job'/result['site'],'_site')
        (root/'release.json').write_text(json.dumps({'baseline':binding,'result':result}))
    else:
        # Retain exact served baseline artifact even for a successful no-op run.
        shutil.copytree(root/'baseline','_site')
        stage_verified_noop(root, received[1], result, binding)
    with open(os.environ['GITHUB_OUTPUT'],'a') as output:
        output.write('ready='+str(ready).lower()+'\n')
    print(json.dumps({'status':result['status'],'seconds':result['seconds']}))


# Only these fixed, site-owned guard codes may cross into public CI logs.
# Never print arbitrary verifier/HTTP/subprocess exception text or arguments.
PUBLIC_STOP_REASONS = frozenset({
    'catalogue_publication_receipt_unavailable',
    'catalogue_publication_receipt_invalid',
    'baseline_served_receipt_mismatch',
    'public_baseline_changed',
    'public_baseline_unverified',
    'selection_public_product_retention_required',
    'selection_public_category_retention_required',
})


def cli():
    try:
        main()
    except Exception as error:
        # Public CI logs never contain catalogue/scope, subprocess output or credentials.
        reason = 'unclassified'
        if (type(error) is ValueError and len(error.args) == 1
                and type(error.args[0]) is str and error.args[0] in PUBLIC_STOP_REASONS):
            reason = error.args[0]
        print('daily_pages_stop_reason=' + reason, flush=True)
        sys.exit('daily_pages_stopped; reconcile publication outcome before retry')


if __name__=='__main__':
    cli()
