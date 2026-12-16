from copy import deepcopy

import pytest
from app import public_provider_http,quick_answers
from app.verified_source_reply import ProviderReply,ProviderStatus


@pytest.fixture
def valid_series():
    return {'COD':'IPC251852','Nombre':'National. Overall index. Index. ','T3_Unidad':'Index','Data':[
        {'Fecha':'2025-12-01T00:00:00.000+01:00','T3_TipoDato':'Final value','T3_Periodo':'M12','Anyo':2025,'Valor':119.942}],
        'Notas':[{'texto':'unrequested notes'}]}


def answer(phrase,slug):
    return quick_answers.answer(phrase,enable_provider_lookups=True,provider_allowlist=frozenset({slug}))


def test_single_exact_month_from_spain_national_series(monkeypatch,valid_series):
    calls=[]
    monkeypatch.setattr(public_provider_http,'get',lambda url,params:calls.append((url,params)) or valid_series)
    assert quick_answers._provider_answer('spain cpi index december 2025',frozenset({'different'})) is None
    ar=answer('مؤشر أسعار إسبانيا ديسمبر 2025','ine-spain-cpi-dec-2025')
    assert isinstance(ar,ProviderReply) and '119.942' in ar and 'مو نسبة تضخم' in ar
    assert 'unrequested notes' not in ar
    assert calls==[('https://servicios.ine.es/wstempus/js/EN/DATOS_SERIE/IPC251852',{'tip':'AM','date':'20251201:20251201'})]


@pytest.mark.parametrize('field,value',[('Fecha','2025-11-01T00:00:00.000+01:00'),('Valor',True),('T3_TipoDato','Provisional')])
def test_spain_cpi_rejects_wrong_month_or_unverified_value(monkeypatch,valid_series,field,value):
    payload=deepcopy(valid_series)
    payload['Data'][0][field]=value
    monkeypatch.setattr(public_provider_http,'get',lambda *args,**kwargs:payload)
    assert isinstance(answer('spain cpi index december 2025','ine-spain-cpi-dec-2025'),ProviderStatus)


@pytest.mark.parametrize('slug,phrase,title,summary',[
    ('inegi-cpi-reference','mexico cpi reference','Índice Nacional de Precios al Consumidor (INPC). Base 2ª Quincena Julio 2018. Actualización de Canasta y Ponderadores 2024.','not a current inflation figure'),
    ('eia-solar-reference','eia solar explained','Solar explained - U.S. Energy Information Administration (EIA)','Solar explained'),
])
def test_public_education_title_only(monkeypatch,slug,phrase,title,summary):
    monkeypatch.setattr(public_provider_http,'get',lambda *args,**kwargs:f'<head><title>{title}</title></head><body>outside scope</body>')
    result=answer(phrase,slug)
    assert isinstance(result,ProviderReply) and summary in result and 'outside scope' not in result
    monkeypatch.setattr(public_provider_http,'get',lambda *args,**kwargs:f'<body><title>{title}</title></body>')
    assert isinstance(answer(phrase,slug),ProviderStatus)
