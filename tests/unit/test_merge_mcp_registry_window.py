from copy import deepcopy

import pytest
from scripts.catalog_mcp_registry import SOURCE,STATUS
from scripts import merge_mcp_registry_window as m


def row(name='org.example/one',ver='1',status='active',latest=True,when='2026-12-16T10:10:00Z'):
    return {'server':{'name':name,'version':ver,'packages':['not intake data'],'remotes':['not intake data']},
            '_meta':{STATUS:{'status':status,'isLatest':latest,'updatedAt':when,'statusMessage':'not intake data'}}}


def page(values,cursor=None,next_cursor=None,since='2026-12-16T09:58:00Z'):
    return {'requested_cursor':cursor,'requested_since':since,'response':{'servers':values,'metadata':{'nextCursor':next_cursor}}}


def capture(*pages,start='2026-12-16T10:15:00Z',finish='2026-12-16T10:16:00Z'):
    return {'source':SOURCE,'started_at_utc':start,'finished_at_utc':finish,'complete':True,'pages':list(pages)}


@pytest.fixture
def empty():
    return m.empty_checkpoint('2026-12-16T10:00:00Z')


def test_complete_chain_advances_to_start_not_end_and_only_keeps_metadata(empty):
    result=m.merge_window(empty,capture(page([row()],next_cursor='two'),page([row(status='deleted',when='2026-12-16T10:15:55Z')],cursor='two')))
    assert result['checkpoint_utc']=='2026-12-16T10:15:00.000000000Z'
    assert result['observed_subset_only'] and result['counts']['deleted_records']==1
    assert result['counts']['reference_candidates']==result['counts']['verified']==result['counts']['active']==0
    assert 'packages' not in str(result) and 'statusMessage' not in str(result)
    assert empty['rows']==[]


def test_unfinished_or_unclaimed_window_does_not_advance(empty):
    unfinished=capture(page([row()],next_cursor='missing'))
    before=deepcopy(empty)
    with pytest.raises(ValueError,match='partial'):
        m.merge_window(empty,unfinished)
    unfinished['complete']=False
    with pytest.raises(ValueError,match='complete'):
        m.merge_window(empty,unfinished)
    assert empty==before


def test_cutoff_or_cursor_cannot_change_between_pages(empty):
    with pytest.raises(ValueError,match='overlap cutoff'):
        m.merge_window(empty,capture(page([row()],next_cursor='two'),page([row()],cursor='two',since='2026-12-16T10:00:00Z')))
    with pytest.raises(ValueError,match='cursor chain'):
        m.merge_window(empty,capture(page([row()],next_cursor='two'),page([row()],cursor='three')))


def test_equal_time_conflict_cannot_advance(empty):
    with pytest.raises(ValueError,match='Equal-time'):
        m.merge_window(empty,capture(page([row(),row(status='deleted')])))


def test_two_latest_flags_are_not_resolved_by_version_sorting(empty):
    state=m.merge_window(empty,capture(page([row(ver='9.5'),row(ver='10.0',status='deprecated')])))
    assert state['counts']['reference_candidates']==0 and state['counts']['uncertain_latest_names']==1


def test_later_overlap_does_not_reinstate_deleted_record(empty):
    before=m.merge_window(empty,capture(page([row(status='deleted',when='2026-12-16T10:14:00Z')])))
    after=m.merge_window(before,capture(page([row(when='2026-12-16T10:13:30Z')],since='2026-12-16T10:13:00Z'),
                                        start='2026-12-16T10:45:00Z',finish='2026-12-16T10:46:00Z'))
    assert after['rows']==before['rows'] and after['counts']['deleted_records']==1


def test_falsey_malformed_cursor_is_rejected(empty):
    with pytest.raises(ValueError,match='Invalid or repeated'):
        m.merge_window(empty,capture(page([row()],next_cursor=0)))


def test_nanosecond_times_are_not_conflated(empty):
    out=m.merge_window(empty,capture(page([row(when='2026-12-16T10:10:00.123456780Z'),row(status='deprecated',when='2026-12-16T10:10:00.123456781Z')])))
    assert out['rows'][0]['updated_at']=='2026-12-16T10:10:00.123456781Z'
    assert out['counts']['deprecated_records']==1


def test_repeated_cursor_is_rejected(empty):
    with pytest.raises(ValueError,match='Invalid or repeated'):
        m.merge_window(empty,capture(page([row()],next_cursor='two'),page([],cursor='two',next_cursor='two')))
