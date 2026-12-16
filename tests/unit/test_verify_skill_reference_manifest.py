from hashlib import sha256
import json

import pytest

from scripts.skill_reference_metadata import reference_draft
from scripts.verify_skill_reference_manifest import examine


@pytest.fixture
def bundle():
    return {'samples':[reference_draft('samples','paint','a'*64,'samples/paint/SKILL.md','b'*64)]}


def serialized(values):
    return json.dumps(values).encode()


def test_saved_draft_never_grants_permission(bundle):
    raw=serialized(bundle)
    receipt=examine(raw,sha256(raw).hexdigest())
    assert receipt['reference_drafts']==receipt['distinct_member_checksums']==1
    assert receipt['permissions_granted']==receipt['skills_executed']==0
    assert receipt['namespace_counts']['samples']=={'reference_drafts':1,'archive_sha256':'a'*64}


def test_wrong_checksum_is_refused(bundle):
    with pytest.raises(ValueError,match='expected checksum'):
        examine(serialized(bundle),'0'*64)


@pytest.mark.parametrize('modify',[
    lambda d:d.update(approval_status='approved'),
    lambda d:d['manifest'].update(allowed_tools=['fixture-tool']),
    lambda d:d['manifest']['execution_policy'].update(steps=[{'fixture':'action'}]),
    lambda d:d['manifest'].update(description='Unreviewed source text'),
])
def test_activity_or_prose_cannot_enter_inert_manifest(bundle,modify):
    modify(bundle['samples'][0])
    with pytest.raises(ValueError,match='outside the inert draft schema'):
        examine(serialized(bundle))


def test_one_namespace_cannot_masquerade_as_two_archives(bundle):
    bundle['samples'].append(reference_draft('samples','draw','c'*64,'samples/draw/SKILL.md','d'*64))
    with pytest.raises(ValueError,match='single reviewed archive'):
        examine(serialized(bundle))


def test_duplicate_json_keys_are_rejected_before_inspection():
    with pytest.raises(ValueError,match='duplicate JSON'):
        examine(b'{"fixtures":[],"fixtures":[]}')
