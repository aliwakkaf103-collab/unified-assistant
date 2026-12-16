from copy import deepcopy
import pytest
from scripts import merge_catalog_evidence


@pytest.fixture
def snapshots(monkeypatch):
    monkeypatch.setattr(merge_catalog_evidence,'HISTORICAL_BATCHES',(('old-id',),('held-id',)))
    prior={'checked_at_utc':'2026-12-16T04:00:00+00:00','historical_pending':[{'slug':'held-id','batch':2,'note':'Old reason','next_route':'hold','activated':False,'deployed':False}],
           'upstream_checks':[{'slug':'old-id','previous_checkpoint':'restored','current_upstream_check':'unavailable','activated':False,'deployed':False,'source_urls':['https://example.test/old']}]}
    recent={'checked_at_utc':'2026-12-16T05:00:00+00:00','mode':'selected_examples','checked_example_ids':['new-id'],'historical_pending':[{'slug':'held-id'}],
            'upstream_checks':[{'slug':'new-id','previous_checkpoint':'new','current_upstream_check':'verified','activated':False,'deployed':False,'source_urls':['https://new.example.test/new']}]}
    return prior,recent,{'new-id':'Fixed public one-row fixture.'}


def test_merge_preserves_full_time_and_blockers(snapshots):
    prior,recent,scopes=snapshots
    result=merge_catalog_evidence.merge(prior,recent,scopes)
    assert result['historical_pending']==prior['historical_pending']
    assert result['last_full_repeat_at_utc']==prior['checked_at_utc']
    assert result['checked_at_utc']==recent['checked_at_utc']
    new,old=result['upstream_checks']
    assert new['checked_at_utc']==recent['checked_at_utc'] and new['verification_run']=='selected_examples'
    assert old['checked_at_utc']==prior['checked_at_utc'] and old['verification_run']=='inventory_repeat'
    assert old['current_upstream_check']=='unavailable' and result['historical_change_this_wave']==[]


@pytest.mark.parametrize('field,replacement',[('current_upstream_check','unavailable'),('activated',True),('source_urls',['http://example.test/new'])])
def test_merge_refuses_unsuccessful_or_nonlocal_rows(snapshots,field,replacement):
    prior,selected,scopes=snapshots
    selected['upstream_checks'][0][field]=replacement
    with pytest.raises(ValueError):
        merge_catalog_evidence.merge(prior,selected,scopes)


def test_merge_will_not_turn_historical_id_into_new_count(snapshots):
    prior,selected,_=snapshots
    selected=deepcopy(selected);selected['checked_example_ids']=['held-id'];selected['upstream_checks'][0]['slug']='held-id'
    with pytest.raises(ValueError,match='distinct new ID'):
        merge_catalog_evidence.merge(prior,selected,{'held-id':'This must remain pending.'})


def test_merge_rejects_new_service_count_on_existing_host(snapshots):
    prior,selected,scopes=snapshots
    selected['upstream_checks'][0]['source_urls']=['https://EXAMPLE.test./other']
    with pytest.raises(ValueError,match='original restoration'):
        merge_catalog_evidence.merge(prior,selected,scopes)


def test_distinct_historical_ids_are_preserved_but_new_duplicates_fail(snapshots):
    prior,selected,_=snapshots
    old=deepcopy(prior['upstream_checks'][0]); old['slug']='historical-alt'
    new=selected['upstream_checks'][0]
    merge_catalog_evidence.distinct_new_hosts(prior['upstream_checks']+[old,new])
    duplicate=deepcopy(new); duplicate['slug']='another-new'
    with pytest.raises(ValueError,match='share a source host'):
        merge_catalog_evidence.distinct_new_hosts([new,duplicate])


@pytest.mark.parametrize('url',['https://user@example.test/path','https://example.test:443/path','https://example.test/path#more','https://example.test/path\n'])
def test_host_parser_rejects_noncanonical_source_authority(url):
    assert merge_catalog_evidence.source_host(url) is None


def test_existing_historical_path_space_does_not_allow_new_unescaped_uri():
    url='https://poetrydb.org/author/Emily Dickinson/title'
    assert merge_catalog_evidence.source_host(url) is None
    assert merge_catalog_evidence.source_host(url,historic_path_space=True)=='poetrydb.org'
