import httpx
import pytest

from app import public_provider_http as p


def test_fixed_host_and_throttle(monkeypatch):
    seen=[]
    client=httpx.Client(transport=httpx.MockTransport(lambda r: seen.append(r) or httpx.Response(429,headers={'Retry-After':'120'})))
    monkeypatch.setattr(p.httpx,'stream',client.stream)
    monkeypatch.setattr(p,'_NEXT',{})
    monkeypatch.setattr(p,'_BUSY',set())
    clock=[100]
    monkeypatch.setattr(p.time,'monotonic',lambda:clock[0])
    for url in ('https://example.test/a','http://www.wikidata.org/a','https://www.wikidata.org:443/a','https://www.wikidata.org/a?q=1','https://www.wikidata.org/a'):
        with pytest.raises(ValueError): p.get(url,{})
    assert not seen
    for time in (100,101,219):
        clock[0]=time
        with pytest.raises(ValueError): p.get('https://www.wikidata.org/w/rest.php/wikibase/v1/entities/items/Q64/labels/ar',{})
    assert len(seen)==1 and seen[0].method=='GET'
    assert p._NEXT['www.wikidata.org']==220


def test_retry_after_accepts_http_date_and_safe_defaults(monkeypatch):
    import datetime

    class FixedTime(datetime.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 12, 8, tzinfo=tz)

    monkeypatch.setattr(p, 'datetime', FixedTime)
    assert p._cooldown(' Sat, 12 Dec 2026 08:10:00 GMT ') == 601
    assert p._cooldown('Sat, 12 Dec 2026 07:58:00 GMT') == 60
    assert p._cooldown(' 121 ') == 121
    assert p._cooldown('1') == 60
    assert p._cooldown('not a valid Retry-After') == 3600


@pytest.mark.parametrize('status', [401, 403, 429, 503])
def test_challenge_or_pressure_cools_down_all_paths_for_host(monkeypatch, status):
    seen = []
    client = httpx.Client(transport=httpx.MockTransport(lambda r: seen.append(r) or httpx.Response(status)))
    monkeypatch.setattr(p.httpx, 'stream', client.stream)
    monkeypatch.setattr(p, '_NEXT', {})
    monkeypatch.setattr(p, '_BUSY', set())
    clock = [100]
    monkeypatch.setattr(p.time, 'monotonic', lambda: clock[0])
    for code in ('69123', '75056'):
        with pytest.raises(ValueError):
            p.get(f'https://geo.api.gouv.fr/communes/{code}', {})
        clock[0] += 60
    assert len(seen) == 1
    assert p._NEXT['geo.api.gouv.fr'] == 3700


@pytest.mark.parametrize('status,body,code,number', [
    (403, 'fixture response body', 'http_status', 403),
    (404, 'fixture response body', 'http_status', 404),
    (200, 'not JSON', 'payload_decode', None),
])
def test_bounded_failure_diagnostic_omits_upstream_text(monkeypatch,status,body,code,number):
    client = httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(status,text=body)))
    monkeypatch.setattr(p.httpx, 'stream', client.stream)
    monkeypatch.setattr(p, '_NEXT', {})
    monkeypatch.setattr(p, '_BUSY', set())
    with pytest.raises(p.ProviderReadError) as caught:
        p.get('https://unstats.un.org/SDGAPI/v1/sdg/Goal/List',{})
    assert caught.value.code == code and caught.value.status == number
    assert body not in str(caught.value)


@pytest.mark.parametrize('endpoint,query',[
    ('data.gov.ie/api/3/action/package_show',{'id':'dublin-city-libraries'}),
    ('opendata-ajuntament.barcelona.cat/data/api/3/action/package_show',{'id':'dades-museus-exposicions'}),
    ('data.boston.gov/api/3/action/package_show',{'id':'public-libraries'}),
    ('ckan0.cf.opendata.inter.prod-toronto.ca/api/3/action/package_show',{'id':'toronto-public-library-branch-locations'}),
    ('servicios.ine.es/wstempus/js/EN/DATOS_SERIE/IPC251852',{'tip':'AM','date':'20251201:20251201'}),
])
def test_fixed_vendor_query_rejection_does_not_touch_transport_or_cooldown(monkeypatch,endpoint,query):
    known=[]
    client=httpx.Client(transport=httpx.MockTransport(lambda r:known.append(r) or httpx.Response(200,json={'fixture':True})))
    monkeypatch.setattr(p.httpx,'stream',client.stream)
    monkeypatch.setattr(p,'_NEXT',{})
    monkeypatch.setattr(p,'_BUSY',set())
    url='https://'+endpoint
    for supplied in ({},dict(query,search='unapproved input'),dict(query,**{next(iter(query)):'different record'})):
        with pytest.raises(p.ProviderReadError,match='not permitted') as err:
            p.get(url,supplied)
        assert err.value.code=='query_rejected' and err.value.status is None and not known and not p._NEXT
    assert p.get(url,query)=={'fixture':True}
    assert len(known)==1 and dict(known[0].url.params)==query
