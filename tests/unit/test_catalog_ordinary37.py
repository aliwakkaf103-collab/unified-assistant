import pytest
from app import public_provider_http,quick_answers
from app.verified_source_reply import ProviderReply,ProviderStatus


_STEAM={'620':{'success':True,'data':{'steam_appid':620,'type':'game','name':'Portal 2','price_overview':'do not return'}}}
_RADIO={'stationuuid':'c3defce9-771c-46a3-b5ed-b68487f8aceb','countrycode':'GB','name':'BBC World Service','url_resolved':'do not return'}


@pytest.mark.parametrize('slug,phrase,payload,expected,wrong',[
    ('steam-portal2-metadata','steam app: 620',_STEAM,'Portal 2 (Steam app 620)',{'620':{'success':True,'data':{'steam_appid':621,'type':'game','name':'Portal 2'}}}),
    ('radio-browser-world-service','radio browser bbc world service',[_RADIO],'BBC World Service',[dict(_RADIO,stationuuid='unrelated')]),
])
def test_exact_metadata_does_not_forward_price_or_stream(monkeypatch,slug,phrase,payload,expected,wrong):
    calls=[]
    monkeypatch.setattr(public_provider_http,'get',lambda u,p:calls.append((u,p)) or payload)
    assert quick_answers._provider_answer(phrase,frozenset({'off'})) is None and not calls
    result=quick_answers.answer(phrase,enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    assert isinstance(result,ProviderReply) and expected in result and 'do not return' not in result and len(calls)==1
    monkeypatch.setattr(public_provider_http,'get',lambda *_:wrong)
    assert isinstance(quick_answers.answer(phrase,enable_provider_lookups=True,provider_allowlist=frozenset({slug})),ProviderStatus)
