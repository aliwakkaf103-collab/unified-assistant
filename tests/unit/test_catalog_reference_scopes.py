from copy import deepcopy

import pytest
from scripts import catalog_reference_scopes as scopes


@pytest.fixture
def snapshot():
    return {'checked_at_utc':'2026-12-16T11:00:00+00:00','upstream_checks':[
        {'slug':'public-test','previous_checkpoint':'new'},
        {'slug':'historical-test','previous_checkpoint':'restored'},
    ],'new_reference_scope':{'public-test':'Public fixture scope.'}}


def test_earliest_scope_provenance_is_preserved(snapshot):
    previous=deepcopy(snapshot)
    previous['checked_at_utc']='2026-12-16T10:00:00+00:00'
    previous['new_reference_scope']='Public fixture scope.'
    previous['new_this_wave']=['public-test']
    result=scopes.collect(snapshot,'recovery-wave31-evidence.json',[
        ('recovery-wave31-evidence.json',snapshot),('recovery-wave30-evidence.json',previous),
    ])
    assert result['scopes']['public-test']['source']=='docs/integrations/recovery-wave30-evidence.json'
    assert result['new_reference_count']==1


def test_missing_scope_fails_closed(snapshot):
    with pytest.raises(ValueError,match='exact inventory'):
        scopes.collect(snapshot,'recovery-wave31-evidence.json',[])


def test_conflicting_scope_fails_closed(snapshot):
    previous=deepcopy(snapshot)
    previous['new_reference_scope']['public-test']='Different scope.'
    with pytest.raises(ValueError,match='conflicting scope'):
        scopes.collect(snapshot,'recovery-wave31-evidence.json',[
            ('recovery-wave30-evidence.json',previous),('recovery-wave31-evidence.json',snapshot),
        ])


def test_scope_for_non_new_adapter_cannot_enter_index(snapshot):
    snapshot['new_reference_scope']['historical-test']='Wrong bucket.'
    with pytest.raises(ValueError,match='new bucket'):
        scopes.collect(snapshot,'recovery-wave31-evidence.json',[('recovery-wave31-evidence.json',snapshot)])
