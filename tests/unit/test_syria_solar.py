import pytest

from app import quick_answers, syria_solar as s


@pytest.fixture(autouse=True)
def clear():
    s._table.cache_clear()
    yield
    s._table.cache_clear()


def body(coords=None, units='kW-hr/m^2/day',value=7.4842):
    return {'geometry':{'coordinates':[36.3,33.5,1072.05] if coords is None else coords},
            'parameters':{s._PARAMETER:{'units':units}},'properties':{'parameter':{s._PARAMETER:{'202405':value}}}}


def test_exact_grid_and_month_not_output(monkeypatch):
    calls=[]
    monkeypatch.setattr(s.public_provider_http,'get',lambda u,p:calls.append((u,p)) or body())
    r=quick_answers.answer('solar history: damascus 2024-05',enable_provider_lookups=True,provider_allowlist=frozenset({'nasa-power-solar'}))
    assert '7.4842 kWh/m²/day' in r and 'not panel output' in r
    assert 'مو إنتاج ألواح' in s.lookup('شمس تاريخية: دمشق 2024-05')
    assert 'could not be verified' in s.lookup('solar history: damascus 2024-04')
    assert not s.lookup('solar history: damascus 2024-05&latitude=other')
    assert len(calls)==1 and calls[0][1]['parameters']==s._PARAMETER and calls[0][1]['start']==calls[0][1]['end']==2024


@pytest.mark.parametrize('data',[body(coords=[0,0]),body(coords=[float('nan'),33.5]),body(units='C'),body(value=-999),{}])
def test_missing_or_mismatch_not_shown(monkeypatch,data):
    monkeypatch.setattr(s.public_provider_http,'get',lambda *a:data)
    assert 'could not be verified' in s.lookup('solar history: damascus 2024-05')
