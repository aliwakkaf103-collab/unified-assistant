from copy import deepcopy
from hashlib import sha256
import json

import pytest

from scripts.catalog_mcp_registry import PROVENANCE,SOURCE
from scripts import verify_mcp_reference_index as index


@pytest.fixture
def example():
    return {'source':SOURCE,'documentation':PROVENANCE,'retrieved_at':'2026-12-16T11:00:00Z',
            'counts':{'cataloged':2,'verified':0,'active':0,'withheld':0,'pages':1},
            'target_met':True,'elapsed_seconds':1.3,'entries':[
                {'name':'org.example/one','version':'1.0','local_status':'reference_only'},
                {'name':'org.example/two','version':'2.0','local_status':'reference_only'},
            ]}


def encoded(data):
    return json.dumps(data).encode()


def test_reference_checksum_matches_exact_saved_bytes(example):
    raw=encoded(example)
    digest=sha256(raw).hexdigest()
    result=index.review(raw,digest)
    assert result['sha256']==digest and result['counts']==example['counts']
    assert result['entries']==example['entries']


def test_checksum_mismatch_is_not_allowed(example):
    with pytest.raises(ValueError,match='expected checksum'):
        index.review(encoded(example),'0'*64)


@pytest.mark.parametrize('change',[
    lambda d:d['counts'].update(verified=1),
    lambda d:d['counts'].update(active=1),
    lambda d:d['entries'][0].update(url='https://example.test'),
    lambda d:d['entries'][1].update(name='org.example/ONE'),
    lambda d:d.update(elapsed_seconds=float('inf')),
])
def test_invalid_or_active_metadata_cannot_enter_snapshot(example,change):
    change(example)
    with pytest.raises(ValueError):
        index.review(encoded(example))


def test_duplicate_json_fields_are_rejected():
    with pytest.raises(ValueError,match='duplicate JSON'):
        index.review(b'{"counts":{},"counts":{}}')


def test_compare_reports_observation_differences_not_removal(example):
    newer=deepcopy(example)
    newer['retrieved_at']='2026-12-16T11:15:00Z'
    newer['entries'][0]['version']='1.1'
    newer['entries'][1]['name']='org.example/three'
    old, new=index.review(encoded(example)),index.review(encoded(newer))
    result=index.compare(old,new)
    assert result['newly_seen']==[{'name':'org.example/three','version':'2.0'}]
    assert result['observed_version_changes']==[{'name':'org.example/one','from':'1.0','to':'1.1'}]
    assert result['not_seen_in_newer_snapshot']==[{'name':'org.example/two','version':'2.0'}]
    assert 'does not establish removal' in result['scope']


def test_comparing_same_or_out_of_order_snapshots_stops(example):
    saved=index.review(encoded(example))
    with pytest.raises(ValueError,match='chronological order'):
        index.compare(saved,saved)
