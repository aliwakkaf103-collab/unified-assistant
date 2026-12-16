import pytest

from app import quick_answers, unhcr_syria as u


@pytest.fixture(autouse=True)
def clear():
    u._refugees.cache_clear()
    yield
    u._refugees.cache_clear()


def row(**patch):
    return {'page':1,'maxPages':1,'items':[{'year':2024,'coo_iso':'SYR','coa_iso':'JOR','refugees':611473,
            'idps':1000000} | patch]}


def test_exact_host_year_and_category(monkeypatch):
    calls=[]
    monkeypatch.setattr(u.public_provider_http,'get',lambda url,p:calls.append((url,p)) or row())
    r=quick_answers.answer('unhcr syrian refugees: JOR 2024',enable_provider_lookups=True,provider_allowlist=frozenset({'unhcr-syrian-refugees'}))
    assert 'Jordan, end of 2024: 611,473' in r and 'not all displaced' in r and '1,000,000' not in r
    assert 'الأردن' in u.lookup('لاجئون سوريون UNHCR: jor 2024')
    assert not u.lookup('unhcr syrian refugees: JOR 2024&region=other')
    assert len(calls)==1 and calls[0][1]['coo']=='SYR' and calls[0][1]['yearFrom']==calls[0][1]['yearTo']==2024


@pytest.mark.parametrize('p',[{'coa_iso':'LBN'},{'year':2023},{'refugees':'0'},{'refugees':5},{'refugees':True}])
def test_no_wrong_or_small_values(monkeypatch,p):
    monkeypatch.setattr(u.public_provider_http,'get',lambda *a:row(**p))
    assert 'could not be verified' in u.lookup('unhcr syrian refugees: JOR 2024')
