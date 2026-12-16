import pytest

from app import public_provider_http, quick_answers
from app.verified_source_reply import ProviderReply, ProviderStatus


@pytest.mark.parametrize('slug,command,payload,expected', [
 ('hackage-package','hackage package: aeson',{'normal-version':['2.9.1','1.9.1','2.10.1']},'2.10.1'),
 ('dockerhub-tag','docker tag: nginx',{'images':[{'digest':'sha256:'+'b'*64,'architecture':'amd64'}]},'amd64'),
 ('npm-package-version','npm package: react',{'name':'react','version':'1.2.3'},'1.2.3'),
 ('vam-object','vam object: O12345',{'record':{'systemNumber':'O12345','objectType':'Example illustration'}},'Example illustration'),
 ('clojars-artifact','clojars artifact: clojure-complete',{'group_name':'clojure-complete','jar_name':'clojure-complete','latest_version':'0.2.5','downloads':3},'0.2.5'),
 ('brazil-state','brazil state: 33',{'id':33,'nome':'Rio de Janeiro','sigla':'RJ'},'Rio de Janeiro'),
 ('openalex-work','openalex work: W2741809807',{'id':'https://openalex.org/W2741809807','display_name':'Example reference','publication_year':2018},'Example reference'),
 ('wiktionary-entry','wiktionary entry: light',{'en':[{'definitions':[{'definition':''},{'definition':'<b>Example definition</b>'}]}]},'Example definition'),
 ('xkcd-comic','xkcd',{'num':4242,'title':'Example comic'},'Example comic'),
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
