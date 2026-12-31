"""Validate a ready notification; it never grants catalogue/publication authority."""
import hashlib
import json
import os
import re
import sys
from pathlib import Path

FIELDS = ('catalogue_property_id', 'catalogue_export_id', 'catalogue_export_revision',
          'catalogue_manifest_sha256', 'catalogue_signal_id')
REPO = 'chillout-labs/sjekkpris-no'


def signal_id(scope):
    return hashlib.sha256(json.dumps(scope, sort_keys=True, separators=(',', ':'),
                                     ensure_ascii=False).encode('utf-8')).hexdigest()


def validate(inputs, context):
    values = [inputs.get(k, '') for k in FIELDS]
    if all(v == '' for v in values):
        return None
    if any(not isinstance(v, str) or not v for v in values):
        raise ValueError('catalogue_signal_incomplete')
    if (context.get('GITHUB_REPOSITORY') != REPO
            or context.get('GITHUB_REF') != 'refs/heads/main'
            or context.get('GITHUB_EVENT_NAME') != 'workflow_dispatch'
            or context.get('GITHUB_RUN_ATTEMPT') != '1'
            or context.get('GITHUB_WORKFLOW_REF') != REPO + '/.github/workflows/pages.yml@refs/heads/main'):
        raise ValueError('catalogue_signal_context')
    if inputs.get('daily_catalogue') not in (True, 'true'):
        raise ValueError('catalogue_signal_daily_required')
    for key in ('catalogue_receive_only', 'source_feed_probe', 'indexable_candidate'):
        if inputs.get(key, False) not in (False, 'false'):
            raise ValueError('catalogue_signal_mixed_mode')
    for key in ('owner_release_plan', 'delivery_run_id', 'result_sha256',
                'baseline_sha256', 'retirement_sha256', 'candidate_tree_sha256'):
        if inputs.get(key, '') != '':
            raise ValueError('catalogue_signal_mixed_mode')
    prop, export, revision, manifest, signal = values
    if (prop != 'sjekkpris-no' or not re.fullmatch(r'exp_[a-f0-9]{32}', export)
            or not re.fullmatch(r'[1-9][0-9]{0,18}', revision)
            or not re.fullmatch(r'[a-f0-9]{64}', manifest)
            or not re.fullmatch(r'[a-f0-9]{64}', signal)):
        raise ValueError('catalogue_signal_format')
    scope = dict(property_id=prop, environment='test', export_id=export,
                 revision=int(revision), manifest_sha256=manifest, repository=REPO,
                 workflow='pages.yml', ref='main')
    actual = signal_id(scope)
    if actual != signal:
        raise ValueError('catalogue_signal_hash')
    return scope


def scheduled_signal_id(inputs, context, descriptor):
    '''Bind the already verified delivery, without treating a schedule as a dispatch.'''
    if (inputs or context.get('GITHUB_EVENT_NAME') != 'schedule'
            or context.get('GITHUB_REPOSITORY') != REPO
            or context.get('GITHUB_REF') != 'refs/heads/main'
            or context.get('GITHUB_RUN_ATTEMPT') != '1'
            or context.get('GITHUB_WORKFLOW_REF') != REPO + '/.github/workflows/pages.yml@refs/heads/main'):
        raise ValueError('catalogue_signal_context')
    scope = descriptor['scope']
    revision = descriptor['revision']
    if (scope.get('property_id') != 'sjekkpris-no' or scope.get('environment') != 'test'
            or type(revision) is not int or not 0 < revision < 10**19
            or not re.fullmatch(r'exp_[a-f0-9]{32}', descriptor['export_id'])
            or not re.fullmatch(r'[a-f0-9]{64}', descriptor['manifest_sha256'])):
        raise ValueError('catalogue_signal_descriptor')
    return signal_id(dict(property_id=scope['property_id'], environment=scope['environment'],
                          export_id=descriptor['export_id'], revision=revision,
                          manifest_sha256=descriptor['manifest_sha256'], repository=REPO,
                          workflow='pages.yml', ref='main'))


def event_inputs():
    if os.environ.get('GITHUB_EVENT_NAME') != 'workflow_dispatch':
        return {}
    with Path(os.environ['GITHUB_EVENT_PATH']).open('rb') as stream:
        raw = stream.read(1024 * 1024 + 1)
    if len(raw) > 1024 * 1024:
        raise ValueError('catalogue_signal_event_budget')
    event = json.loads(raw)
    return event.get('inputs', {})


def expected_signal():
    return validate(event_inputs(), os.environ)


def bind_scope(expected, scope):
    if expected and any(getattr(scope, key) != expected[key]
                        for key in ('property_id', 'environment')):
        raise ValueError('catalogue_signal_scope')


def bind_descriptor(expected, metadata):
    if expected and (type(metadata.get('revision')) is not int
            or any(metadata.get('scope', {}).get(key) != expected[key]
                   for key in ('property_id', 'environment'))
            or any(metadata.get(key) != expected[key] for key in
                   ('export_id', 'revision', 'manifest_sha256'))):
        raise ValueError('catalogue_signal_descriptor')


if __name__ == '__main__':
    try:
        expected_signal()
    except Exception:
        sys.exit('catalogue_signal_rejected')
