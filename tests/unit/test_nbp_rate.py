import pytest

from app import nbp_rate as n, quick_answers


@pytest.fixture(autouse=True)
def clear():
    n._verified.cache_clear()
    yield
    n._verified.cache_clear()


def body(**patch):
    return {'table':'A','code':'EUR','rates':[{'effectiveDate':'2024-05-15','mid':4.2635,'no':'094/A/NBP/2024'} | patch]}


def test_exact_date_and_table_issue(monkeypatch):
    calls = []
    monkeypatch.setattr(n.public_provider_http,'get',lambda u,p:calls.append((u,p)) or body())
    q = 'nbp rate: EUR 2024-05-15'
    r = quick_answers.answer(q, enable_provider_lookups=True, provider_allowlist=frozenset({'nbp-rates'}))
    assert '1 EUR = 4.2635 PLN' in r and '094/A/NBP/2024' in r and 'not an executable rate' in r
    assert 'المصدر' in n.lookup('سعر صرف بولندي: EUR 2024-05-15')
    assert 'could not be verified' in n.lookup('nbp rate: EUR 2024-05-18')
    assert not n.lookup(q+'?table=c')
    assert calls == [(n._BASE + 'eur/2024-05-15/', {'format':'json'})]


@pytest.mark.parametrize('patch',[{'effectiveDate':'2024-05-14'},{'mid': True},{'mid':float('nan')},{'no':'other'}])
def test_nonexact_or_bad_rates_fail(monkeypatch,patch):
    monkeypatch.setattr(n.public_provider_http,'get',lambda *a:body(**patch))
    assert 'could not be verified' in n.lookup('nbp rate: EUR 2024-05-15')
