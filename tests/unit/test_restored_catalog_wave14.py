import pytest
from app import public_provider_http, quick_answers
from app.verified_source_reply import ProviderReply, ProviderStatus


@pytest.mark.parametrize('slug,command,payload,expected,reject', [
    ('cocktail-recipe', 'cocktail: margarita', {'drinks':[{'idDrink':'11007','strDrink':'Margarita','strIngredient1':'Lime juice','strMeasure1':'1 oz'}]}, 'Lime juice', {'drinks':[{'idDrink':'11007','strDrink':'Blue Margarita','strIngredient1':'Lime juice'}]}),
    ('rxnorm-drug', 'rxnorm: aspirin', {'idGroup':{'rxnormId':['1191']}}, '1191', {'idGroup':{'rxnormId':['abc']}}),
    ('pubmed-article', 'pubmed: 20219726', {'result':{'uids':['20219726'],'20219726':{'uid':'20219726','title':'Sample citation','pubdate':'2005 Dec'}}}, 'Sample citation (2005)', {'result':{'uids':['20219725']}}),
    ('england-floods', 'england floods', {'items':[{'severity':'Severe flood warning','severityLevel':1},{'severity':'Warning no longer in force','severityLevel':4}]}, '1 severe warnings, 0 warnings, 0 alerts', {'items':[{'severity':'Flood alert','severityLevel':1}]}),
    ('sefaria-text', 'sefaria text: Genesis.1.1', {'ref':'Genesis 1:1','sections':['1','1'],'toSections':['1','1'],'versions':[{'versionTitle':'The Holy Scriptures: A New Translation (JPS 1917)','license':'Public Domain','text':'Sample passage'}]}, 'Sample passage', {'ref':'Genesis 1:2','sections':['1','2'],'toSections':['1','2']}),
    ('bible-verse', 'bible verse: john 3:16', {'reference':'John 3:16','translation_id':'web','verses':[{'chapter':3,'verse':16,'text':'Sample verse'}]}, 'Sample verse', {'reference':'John 3:16','translation_id':'web','verses':[{'chapter':3,'verse':17,'text':'Wrong verse'}]}),
])
def test_exact_bounded_reference(monkeypatch, slug, command, payload, expected, reject):
    calls=[]
    monkeypatch.setattr(public_provider_http,'get',lambda u,p: calls.append((u,p)) or payload)
    assert quick_answers._provider_answer(command,frozenset({'not-this-provider'})) is None and not calls
    reply = quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    assert isinstance(reply,ProviderReply) and expected in reply and len(calls)==1
    monkeypatch.setattr(public_provider_http,'get',lambda *_: reject)
    reply = quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    assert isinstance(reply,ProviderStatus)


def test_private_or_path_input_is_not_an_outbound_request(monkeypatch):
    def unexpected(*_):
        pytest.fail('input must not reach network')
    monkeypatch.setattr(public_provider_http, 'get', unexpected)
    for query in ('bible verse: ../john 3:16','sefaria text: Genesis.1.1-2','rxnorm: aspirin for me@example.org','pubmed: 1/2'):
        assert quick_answers._provider_answer(query, frozenset({'bible-verse','sefaria-text','rxnorm-drug','pubmed-article'})) is None
