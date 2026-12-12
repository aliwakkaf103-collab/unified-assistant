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
