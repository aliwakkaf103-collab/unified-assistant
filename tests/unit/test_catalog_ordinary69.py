import pytest
from app import public_provider_http,quick_answers
from app.catalog_ckan import exact_public_catalog
from app.verified_source_reply import ProviderReply,ProviderStatus


def test_montevideo_reference_returns_no_underlying_addresses(monkeypatch):
    payload={'success':True,'result':{'title':'Espacios Culturales','name':'intendencia-montevideo-espacios-culturales',
             'id':'c56493bf-e946-41ba-8b8f-ca2d1c05ef5a','state':'active','private':False,'type':'dataset',
             'organization':{'name':'intendencia-montevideo'},'resources':['unrequested contacts']}}
    monkeypatch.setattr(public_provider_http,'get',lambda *a,**kw:payload)
    opts=dict(enable_provider_lookups=True,provider_allowlist=frozenset({'montevideo-cultural-spaces-catalog'}))
    out=quick_answers.answer('فهرس مساحات مونتيفيديو الثقافية',**opts)
    assert isinstance(out,ProviderReply) and 'Espacios Culturales' in out and 'unrequested contacts' not in out
    payload['result']['private']=True
    assert isinstance(quick_answers.answer('montevideo cultural spaces dataset',**opts),ProviderStatus)


def test_bad_local_catalog_identity_does_not_touch_provider(monkeypatch):
    def forbidden(*a,**kw):
        raise AssertionError('invalid local identifier caused an outbound request')
    monkeypatch.setattr(public_provider_http,'get',forbidden)
    with pytest.raises(ValueError):
        exact_public_catalog('https://example.test/path','fixture','Fixture title','not-a-uuid','agency')


def test_chile_digital_library_citation_does_not_imply_account_access(monkeypatch):
    url='https://www.patrimoniocultural.gob.cl/servicios/accede-la-biblioteca-publica-digital'
    title='Accede a la Biblioteca Pública Digital | Servicio Nacional del Patrimonio Cultural'
    monkeypatch.setattr(public_provider_http,'get',lambda *a,**kw:f'<head><title>{title}</title><meta property="og:url" content="{url}"></head><body>unrequested eligibility</body>')
    out=quick_answers.answer('chile digital public library reference',enable_provider_lookups=True,
                             provider_allowlist=frozenset({'chile-digital-library-reference'}))
    assert isinstance(out,ProviderReply) and 'reference only' in out and 'eligibility' not in out


def test_colombia_catalog_metadata_requires_official_published_record(monkeypatch):
    payload={'id':'t4gn-wpiq','name':'Vista Red de Museos de Cartagena y Bolivar Departamento Bolivar',
             'category':'Cultura','viewType':'tabular','publicationStage':'published','provenance':'official'}
    monkeypatch.setattr(public_provider_http,'get',lambda *a,**kw:payload)
    kw=dict(enable_provider_lookups=True,provider_allowlist=frozenset({'cartagena-museum-network-catalog'}))
    assert isinstance(quick_answers.answer('cartagena museum network dataset',**kw),ProviderReply)
    payload['provenance']='community'
    assert isinstance(quick_answers.answer('cartagena museum network dataset',**kw),ProviderStatus)
