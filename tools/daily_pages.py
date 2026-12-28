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
from tools.daily_catalogue_receiver import render_catalogue, expected_product_routes, product_scope_count
from tools.owner_release import api, baseline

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


def deployment_binding():
    rows = []
    for environment in ('github-pages','github-pages-routine'):
        rows.extend(api(f'repos/{REPO}/deployments?environment={environment}&per_page=30'))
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
        if state == 'success':
            match = re.fullmatch(r'https://github.com/chillout-labs/sjekkpris-no/actions/runs/([0-9]+)(?:/job/[0-9]+)?', statuses[0].get('log_url', ''))
            if not match:
                raise ValueError('baseline_run_binding_missing')
            return dep['id'], int(match[1]), dep['sha']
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


def download_baseline(root):
    dep, run_id, sha = deployment_binding()
    run = api(f'repos/{REPO}/actions/runs/{run_id}')
    if (run['status'] != 'completed' or run['conclusion'] != 'success'
            or run['head_sha'] != sha or run['head_branch'] != 'main'):
        raise ValueError('baseline_run_unverified')
    rows = api(f'repos/{REPO}/actions/runs/{run_id}/artifacts?per_page=100')['artifacts']
    matching = [a for a in rows if a['name'] == 'github-pages' and not a['expired']]
    if len(matching) != 1:
        raise ValueError('baseline_artifact_missing_or_ambiguous')
    artifact = matching[0]
    if (not 0 < artifact['size_in_bytes'] <= MAX or
            not re.fullmatch(r'sha256:[a-f0-9]{64}', artifact.get('digest') or '')):
        raise ValueError('baseline_artifact_digest_missing')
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
    baseline(REPO, dep)
    return {'deployment_id': dep, 'run_id': run_id, 'tree': inventory(root/'baseline'), 'served_receipt': served}


def channel_receiver(scope_path, root):
    print('daily_pages_phase=receiver_import', flush=True)
    from chillout.catalogue_files import Scope, receive
    from chillout.http_catalogue import HttpCatalogue
    config = json.loads(scope_path.read_text())
    limit = config.pop('max_payload_bytes')
    config['product_ids'] = tuple(config['product_ids'])
    scope = Scope(**config)
    def read():
        print('daily_pages_phase=catalogue_read', flush=True)
        channel = HttpCatalogue(os.environ['CATALOGUE_HTTP_URL'],os.environ['CHILLOUT_READ_KEY'],limit=limit)
        try:
            # Fit reads inside the existing 20-minute job, including build/recheck.
            import httpx
            channel.client.timeout = httpx.Timeout(180, connect=5)
            channel.preflight()
            return receive(channel,scope=scope,destination=root/'catalogues',limit=limit)
        finally:
            channel.close()
    return read


def received_catalogue(root):
    """Revalidate private per-run checkpoint; never refetch to paper over a failure."""
    from datetime import UTC, datetime
    from chillout.catalogue_files import Scope, descriptor_check, payload_check
    config = json.loads((root/'presentation/scope.json').read_text())
    limit = config.pop('max_payload_bytes')
    config['product_ids'] = tuple(config['product_ids'])
    scope = Scope(**config)
    metadata = descriptor_check((root/'catalogues/current.json').read_bytes(), scope,
                                now=datetime.now(UTC), limit=limit)
    path = root/'catalogues'/metadata['export_id']/'catalogue.json'
    raw = path.read_bytes()
    if len(raw) != metadata['payload_bytes'] or hashlib.sha256(raw).hexdigest() != metadata['payload_sha256']:
        raise ValueError('received_catalogue_changed')
    payload_check(raw, scope, limit=limit, expected_count=metadata['payload_product_count'])
    expected_product_routes(json.loads(raw))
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
        baseline(REPO,saved['baseline']['deployment_id'])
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
        saved = json.loads((root/'release.json').read_text())
        expected = json.loads(Path('_site/catalogue-version.json').read_text())
        if read_served_receipt() != expected:
            raise ValueError('published_receipt_not_observed_no_automatic_retry')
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
    print('daily_pages_phase=receive_render', flush=True)
    result=run_once(root=root/'job',receiver=render_catalogue,
                    receive_catalogue=reuse_received_once(received, channel_receiver(root/'presentation/scope.json', root)),
                    published_receipt=read_served_receipt,expected_product_routes=expected_product_routes,
                    semantic_baseline=root/'baseline',presentation_root=root/'presentation')
    ready=result['status']=='candidate_ready'
    if ready:
        shutil.copytree(root/'job'/result['site'],'_site')
        (root/'release.json').write_text(json.dumps({'baseline':binding,'result':result}))
    else:
        # Retain exact served baseline artifact even for a successful no-op run.
        shutil.copytree(root/'baseline','_site')
    with open(os.environ['GITHUB_OUTPUT'],'a') as output:
        output.write('ready='+str(ready).lower()+'\n')
    print(json.dumps({'status':result['status'],'seconds':result['seconds']}))


if __name__=='__main__':
    try:
        main()
    except Exception:
        # Public CI logs never contain catalogue/scope, subprocess output or credentials.
        sys.exit('daily_pages_stopped; reconcile publication outcome before retry')

