import pytest
from app import public_provider_http,quick_answers
from app.verified_source_reply import ProviderReply,ProviderStatus


_EU='''<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns:skos="http://www.w3.org/2004/02/skos/core#">
<rdf:Description rdf:about="http://publications.europa.eu/resource/authority/language/ARA">
<skos:prefLabel xml:lang="en">Arabic</skos:prefLabel><skos:prefLabel xml:lang="ar">العربية</skos:prefLabel>
<skos:notation rdf:datatype="http://publications.europa.eu/ontology/euvoc#ISO_639_3">ara</skos:notation></rdf:Description></rdf:RDF>'''
_SCB={'title':'Fixture table','variables':[{'code':k,'values':['2025M01','2026M10'] if k=='Tid' else []} for k in ('Region','Alder','Kon','ContentsCode','Tid')]}
_IMF={'values':{'NGDP_RPCH':{'DEU':{'2024':-0.2}}}}


@pytest.mark.parametrize('slug,command,payload,expected,wrong',[
    ('imf-germany-real-gdp','imf germany real gdp: 2024',_IMF,'-0.2%',{'values':{'NGDP_RPCH':{'AUT':{'2024':-0.2}}}}),
    ('scb-population-table','scb sweden population table',_SCB,'2025-01 – 2026-10',dict(_SCB,variables=[])),
    ('eu-language-record','معرّف لغة أوروبي: ARA',_EU,'العربية (ara)',_EU.replace('>ara</skos:notation>','>eng</skos:notation>')),
])
def test_fixed_reference_and_mismatch(monkeypatch,slug,command,payload,expected,wrong):
    calls=[]
    monkeypatch.setattr(public_provider_http,'get',lambda u,p,**kw:calls.append((u,p,kw)) or payload)
    assert quick_answers._provider_answer(command,frozenset({'disabled'})) is None and not calls
    result=quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    assert isinstance(result,ProviderReply) and expected in result and len(calls)==1
    monkeypatch.setattr(public_provider_http,'get',lambda *_,**kw:wrong)
    assert isinstance(quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug})),ProviderStatus)
