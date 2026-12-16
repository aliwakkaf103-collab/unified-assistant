import pytest
from app import public_provider_http,quick_answers
from app.verified_source_reply import ProviderReply,ProviderStatus


_SEP='<html><head><title>Classical Logic (Stanford Encyclopedia of Philosophy)</title></head><body>omitted body</body></html>'
_MW='<html><head><title>Pythagorean Theorem -- from Wolfram MathWorld</title></head><body>omitted body</body></html>'
_CH={'stations':[{'id':'8591442','name':'Zürich, Zoo'},{'id':'8503000','name':'Zürich HB','coordinate':{'x':47,'y':8}}]}


@pytest.mark.parametrize('slug,command,payload,expected,wrong',[
    ('sep-classical-logic','sep classical logic',_SEP,'Classical Logic',_SEP.replace('Classical Logic','Different Topic')),
    ('mathworld-pythagorean-title','mathworld pythagorean theorem',_MW,'Pythagorean Theorem',_MW.replace('</head>','<title>Repeated title</title></head>')),
    ('zurich-hb-catalog','zurich hb station catalog',_CH,'Zürich HB (8503000)',{'stations':[{'id':'8503001','name':'Zürich HB'}]}),
])
def test_exact_public_catalog_metadata(monkeypatch,slug,command,payload,expected,wrong):
    calls=[]
    monkeypatch.setattr(public_provider_http,'get',lambda u,p,**kw:calls.append((u,p,kw)) or payload)
    assert quick_answers._provider_answer(command,frozenset({'off'})) is None and not calls
    result=quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    assert isinstance(result,ProviderReply) and expected in result and len(calls)==1 and 'omitted body' not in result and '8591442' not in result
    monkeypatch.setattr(public_provider_http,'get',lambda *_,**kw:wrong)
    assert isinstance(quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug})),ProviderStatus)
