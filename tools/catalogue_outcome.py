"""Local contract for an additive outcome receipt, outside the active Pages job.

Only a caller that completed the existing verification may supply the observed
outcome. A candidate, workflow status or matching public price alone is not
evidence of publication. No files, credentials, network or job state are read.
"""
import json
import re

from tools.catalogue_content import digest
from tools.catalogue_ready_signal import bind_descriptor, scheduled_signal_id, validate
from tools.daily_catalogue_job import publication_receipt

VERSION = 'chillout.catalogue-outcome.v1'
SCOPE_FIELDS = {'property_id', 'environment', 'locale', 'product_ids_sha256'}


def _hash(value, length=64):
    if not isinstance(value, str) or not re.fullmatch(rf'[0-9a-f]{{{length}}}', value):
        raise ValueError('invalid_outcome_digest')
    return value


def _identifier(value):
    if type(value) is not int or value < 1:
        raise ValueError('invalid_outcome_identifier')
    return value


def scope_sha256(descriptor):
    """Hash the exact delivered Scope.document(), including for v3 subsets."""
    scope = descriptor['scope']
    if not isinstance(scope, dict) or set(scope) != SCOPE_FIELDS:
        raise ValueError('invalid_outcome_scope')
    if any(not isinstance(scope[key], str) or not scope[key] for key in SCOPE_FIELDS):
        raise ValueError('invalid_outcome_scope')
    _hash(scope['product_ids_sha256'])
    return digest(scope)


def serialize_outcome(*, inputs, context, descriptor, result, baseline, served_receipt,
                      outcome, pages_artifact_id):
    """Return compact canonical UTF-8 bytes after explicit verified success.

    The baseline is the already checked Pages binding, including the verified
    artifact ID and archive digest. Receipt hashes use canonical JSON objects,
    whereas artifact_sha256 is the hash of the complete downloaded ZIP.
    """
    if context.get('GITHUB_EVENT_NAME') == 'schedule':
        signal = scheduled_signal_id(inputs, context, descriptor)
    else:
        expected = validate(inputs, context)
        if not expected:
            raise ValueError('outcome_signal_required')
        bind_descriptor(expected, descriptor)
        signal = inputs['catalogue_signal_id']
    if descriptor.get('version') == 'chillout.catalogue-files.v3':
        selected = {key: descriptor[key] for key in
                    ('selection', 'scope', 'payload_sha256', 'manifest_sha256')}
        if digest(selected) != descriptor.get('selection_sha256'):
            raise ValueError('outcome_selection_mismatch')

    received = publication_receipt(descriptor)
    received_version = received['catalogue_version_sha256']
    previous = baseline['served_receipt']
    if not previous or not served_receipt or result.get('catalogue_version_sha256') != received_version:
        raise ValueError('outcome_receipt_mismatch')
    if (set(previous) != set(received) or set(served_receipt) != set(received)
            or previous['delivery_revision'] > received['delivery_revision']):
        raise ValueError('outcome_baseline_mismatch')
    if outcome == 'published':
        _identifier(pages_artifact_id)
        if (result.get('status') != 'candidate_ready' or served_receipt != received
                or result.get('received_metadata_sha256') != digest(descriptor)):
            raise ValueError('outcome_publication_mismatch')
    elif outcome == 'verified_noop':
        if (pages_artifact_id is not None or result.get('status') != 'content_unchanged'
                or result.get('existing_publication_verified') is not True
                or result.get('published') is not False or served_receipt != previous
                or previous['payload_sha256'] != received['payload_sha256']
                or previous['source_sha256'] != received['source_sha256']
                or result.get('published_catalogue_version_sha256') != previous['catalogue_version_sha256']):
            raise ValueError('outcome_noop_mismatch')
    else:
        raise ValueError('outcome_unverified')

    # The existing signal binds the manifest, export/revision and workflow.
    # Only the allowed public proof fields cross the artifact boundary.
    document = {
        'version': VERSION,
        'run_id': _identifier(int(context['GITHUB_RUN_ID'])),
        'run_attempt': 1,
        'head_sha': _hash(context['GITHUB_SHA'], 40),
        'signal_id': _hash(signal),
        'manifest_sha256': _hash(descriptor['manifest_sha256']),
        'scope_sha256': scope_sha256(descriptor),
        'payload_sha256': _hash(descriptor['payload_sha256']),
        'delivery_revision': _identifier(descriptor['delivery_revision']),
        'outcome': outcome,
        'received_catalogue_version_sha256': received_version,
        'served_catalogue_version_sha256': _hash(served_receipt['catalogue_version_sha256']),
        'served_receipt_sha256': digest(served_receipt),
        'baseline_deployment_id': _identifier(baseline['deployment_id']),
        'baseline_run_id': _identifier(baseline['run_id']),
        'baseline_artifact_id': _identifier(baseline['artifact_id']),
        'baseline_artifact_sha256': _hash(baseline['artifact_sha256']),
        'baseline_tree_sha256': _hash(baseline['tree']),
        'baseline_receipt_sha256': digest(previous),
        'pages_artifact_id': pages_artifact_id,
    }
    return json.dumps(document, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=False, allow_nan=False).encode('utf-8')
