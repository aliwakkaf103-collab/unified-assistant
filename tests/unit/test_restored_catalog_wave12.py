import pytest

from app import public_provider_http, quick_answers
from app.verified_source_reply import ProviderReply, ProviderStatus

UUID = '32d76d19-8a05-4db0-9fc2-e0b0648fe9d0'


@pytest.mark.parametrize('slug,command,payload,expected', [
 ('cat-fact','cat fact',{'fact':'Example cat fact','length':16},'Example cat fact'),
 ('trivia-question','quiz question',{'response_code':0,'results':[{'question':'Example?','correct_answer':'A','incorrect_answers':['B','C','D']}]},'Example?'),
 ('trivia-api-question','trivia question',[{'question':{'text':'Example?'},'correctAnswer':'A'}],'Example?'),
 ('loc-book','loc book: damascus',{'results':[{'id':'http://www.loc.gov/item/2021667535/','title':'Example book'}]},'https://www.loc.gov/item/2021667535/'),
 ('openverse-image','openverse image: damascus',{'result_count':1,'results':[{'title':'Example image','foreign_landing_url':'https://commons.wikimedia.org/wiki/File:Example.jpg','license':'by'}]},'Example image'),
 ('on-this-day','on this day: 12/16',{'events':[{'year':'1773','description':'Example event'}]},'Example event'),
 ('mangadex-manga','manga: '+UUID,{'result':'ok','data':{'id':UUID,'attributes':{'title':{'en':'Example title'}}}},'Example title'),
 ('bitfinex-ticker','bitfinex btc',[44500,1,44501,2,1,0.01,44500],'44,500'),
 ('gemini-ticker','gemini btc',{'last':'44470.10'},'44470.10'),
 ('bitstamp-ticker','bitstamp btc',{'last':'44467.87'},'44467.87'),
 ('coinlore-coin','coinlore: 90',[{'id':'90','name':'Bitcoin','price_usd':'44436.98'}],'Bitcoin'),
 ('blockstream-height','blockstream height',980345,'980,345'),
])
def test_read_only_routes(monkeypatch,slug,command,payload,expected):
    calls=[]
    monkeypatch.setattr(public_provider_http,'get',lambda u,p: calls.append((u,p)) or payload)
    assert quick_answers._provider_answer(command,frozenset({'not-this-provider'})) is None and not calls
    result=quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    assert isinstance(result,ProviderReply) and expected in result and len(calls)==1
    monkeypatch.setattr(public_provider_http,'get',lambda *_: {'wrong':True})
    result=quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    assert isinstance(result,ProviderStatus)
