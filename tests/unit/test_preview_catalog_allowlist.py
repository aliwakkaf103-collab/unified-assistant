import pytest
from scripts import preview_catalog_allowlist as p


@pytest.fixture
def evidence():
    return {'checked_at_utc':'2026-12-16T11:00:00Z','upstream_checks':[
        {'slug':'first-historical','previous_checkpoint':'restored','current_upstream_check':'unavailable','activated':False,'deployed':False},
        {'slug':'example-new','previous_checkpoint':'new','current_upstream_check':'verified','activated':False,'deployed':False,
         'checked_at_utc':'2026-12-16T10:30:00Z'},
    ]}


def test_explicit_source_preview_is_offline_and_reports_prior_failure(evidence):
    answer=p.preview(evidence,['first-historical','example-new'])
    assert answer['requested']==2 and answer['preview_only']
    assert answer['review_before_rollout']==['first-historical']
    assert answer['sources'][0]['last_observed_at_utc']=='2026-12-16T10:30:00Z'
    assert not answer['configuration_changed'] and not answer['network_used']


@pytest.mark.parametrize('ids,error',[
    (['rocket-launches'],'still held'), (['unknown-id'],'reviewed audit'), (['all*'],'nonempty list'),
    (['example-new','example-new'],'only once'), ([], 'nonempty list'),
])
def test_no_implicit_all_or_override(evidence,ids,error):
    with pytest.raises(ValueError,match=error):
        p.preview(evidence,ids)


def test_allowlist_cannot_exceed_same_runtime_budget(monkeypatch,evidence):
    monkeypatch.setattr(p,'PUBLIC_ALLOWLIST_MAX_CHARS',5)
    with pytest.raises(ValueError,match='smaller explicit list'):
        p.preview(evidence,['example-new'])
