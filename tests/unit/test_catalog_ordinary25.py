import pytest
from app import public_provider_http,quick_answers
from app.verified_source_reply import ProviderReply,ProviderStatus


_HUB={'count':1,'data':[{'code_station':'F700000103','libelle_station':'Fixture River Station','en_service':True,'measurements':['not returned']}]}
_APPLE={'resultCount':1,'results':[{'collectionId':1440833098,'collectionType':'Album','wrapperType':'collection','country':'USA','collectionName':'Fixture Collection','releaseDate':'2000-11-13T08:00:00Z','collectionPrice':500}]}
_CRAN='Package: ggplot2\nVersion: 4.0.2\nLicense: MIT + file LICENSE\nMaintainer: not returned\n'


@pytest.mark.parametrize('slug,command,payload,wanted,wrong',[
    ('hubeau-station','hubeau station: F700000103',_HUB,'Fixture River Station',{'count':2,'data':_HUB['data']}),
    ('apple-us-album','apple us album: 1440833098',_APPLE,'Fixture Collection',{'resultCount':1,'results':[dict(_APPLE['results'][0],country='CAN')]}),
    ('cran-package','cran package: ggplot2',_CRAN,'ggplot2 4.0.2',_CRAN+'Version: 5.0.0\n'),
])
def test_only_matched_public_metadata(monkeypatch,slug,command,payload,wanted,wrong):
    calls=[]
    monkeypatch.setattr(public_provider_http,'get',lambda u,p,**kw:calls.append((u,p,kw)) or payload)
    assert quick_answers._provider_answer(command,frozenset({'not-selected'})) is None and not calls
    result=quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    assert isinstance(result,ProviderReply) and wanted in result and len(calls)==1
    assert 'not returned' not in result and '500' not in result
    monkeypatch.setattr(public_provider_http,'get',lambda *_,**kw:wrong)
    assert isinstance(quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug})),ProviderStatus)
