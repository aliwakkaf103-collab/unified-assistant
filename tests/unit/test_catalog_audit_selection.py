import pytest
from app import public_provider_http
from scripts import catalog_restoration_audit


def test_selected_examples_contact_only_requested_provider(monkeypatch):
    hits=[]
    fixtures=[{'code':str(i),'title':f'Goal {i}','uri':f'/v1/sdg/Goal/{i}'} for i in range(1,18)]

    def get_only_one(url,params,**kwargs):
        hits.append((url,params))
        return fixtures

    monkeypatch.setattr(public_provider_http,'get',get_only_one)
    result=catalog_restoration_audit.audit(['un-sdg-goal','un-sdg-goal'])
    assert result['mode']=='selected_examples'
    assert result['checked_example_ids']==['un-sdg-goal']
    assert result['upstream_checks'][0]['current_upstream_check']=='verified'
    assert result['upstream_checks'][0]['activated'] is False
    assert len(result['historical_pending'])==18
    assert hits==[('https://unstats.un.org/SDGAPI/v1/sdg/Goal/List',{})]
    assert public_provider_http.get is get_only_one


@pytest.mark.parametrize('selection', [[],['not-a-provider'],['rocket-launches'],['un-sdg-goal','rocket-launches']])
def test_invalid_or_pending_selection_does_not_read(monkeypatch,selection):
    def never(*args,**kwargs):
        pytest.fail('invalid selection must stop before external reads')

    monkeypatch.setattr(public_provider_http,'get',never)
    with pytest.raises(ValueError,match='fixed audit examples'):
        catalog_restoration_audit.audit(selection)


def test_selected_audit_keeps_status_code_and_no_external_message(monkeypatch):
    def unavailable(*args, **kwargs):
        raise public_provider_http.ProviderReadError('http_status',403)

    monkeypatch.setattr(public_provider_http,'get',unavailable)
    result=catalog_restoration_audit.audit(['un-sdg-goal'])['upstream_checks'][0]
    assert result['current_upstream_check']=='unavailable'
    assert result['diagnostic']=={'code':'http_status','http_status':403}
    assert result['source_urls']==['https://unstats.un.org/SDGAPI/v1/sdg/Goal/List']
    assert result['activated'] is False


def test_local_scope_rejection_records_no_source_or_query(monkeypatch):
    def rejected(*args,**kwargs):
        raise public_provider_http.ProviderReadError('query_rejected')
    monkeypatch.setattr(public_provider_http,'get',rejected)
    row=catalog_restoration_audit.audit(['dublin-city-libraries-catalog'])['upstream_checks'][0]
    assert row['current_upstream_check']=='unavailable'
    assert row['diagnostic']=={'code':'query_rejected'} and row['source_urls']==[]


def test_local_cooldown_does_not_claim_an_upstream_attempt(monkeypatch):
    import httpx

    attempts = []
    monkeypatch.setattr(public_provider_http, '_NEXT', {'unstats.un.org': float('inf')})
    monkeypatch.setattr(public_provider_http, '_BUSY', set())
    with httpx.Client(transport=httpx.MockTransport(lambda request: attempts.append(request) or httpx.Response(200))) as client:
        monkeypatch.setattr(public_provider_http.httpx, 'stream', client.stream)
        row = catalog_restoration_audit.audit(['un-sdg-goal'])['upstream_checks'][0]
    assert attempts == [] and row['source_urls'] == []
    assert row['current_upstream_check'] == 'unavailable' and row['diagnostic'] == {'code': 'local_cooldown'}
