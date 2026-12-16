import pytest
from app import public_provider_http,quick_answers
from app.verified_source_reply import ProviderReply,ProviderStatus


@pytest.mark.parametrize('slug,phrase,dataset,title,uuid,owner',[
    ('boston-public-library-catalog','boston public libraries dataset','public-libraries','Public Libraries',
     '552df2e4-0db0-4fd6-b20f-4535695f17a4','boston-maps'),
    ('toronto-library-branch-catalog','فهرس بيانات فروع مكتبة تورونتو','toronto-public-library-branch-locations','Toronto Public Library Branch Locations',
     '8d8f4405-7b90-4264-8607-b27ab63b9359','city-of-toronto'),
])
def test_civic_library_metadata_never_reads_resources(monkeypatch,slug,phrase,dataset,title,uuid,owner):
    record={'title':title,'name':dataset,'id':uuid,'state':'active','private':False,'type':'dataset','organization':{'name':owner},
            'resources':[{'url':'https://example.test/never-follow-this-link'}]}
    calls=[]
    monkeypatch.setattr(public_provider_http,'get',lambda url,params:calls.append((url,params)) or {'success':True,'result':record})
    assert quick_answers._provider_answer(phrase,frozenset({'other'})) is None and not calls
    enabled=dict(enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    answer=quick_answers.answer(phrase,**enabled)
    assert isinstance(answer,ProviderReply) and title in answer and 'never-follow' not in answer
    assert len(calls)==1 and calls[0][1]=={'id':dataset}
    record['private']=True
    assert isinstance(quick_answers.answer(phrase,**enabled),ProviderStatus)


def test_paris_metadata_requires_exact_civic_publisher(monkeypatch):
    title='Tous les documents des bibliothèques de prêt'
    default={'title':title,'publisher':'Direction des Affaires Culturelles - Ville de Paris','records_count':123456}
    payload={'dataset_id':'tous-les-documents-des-bibliotheques-de-pret','dataset_uid':'da_v6efl4','data_visible':True,'metas':{'default':default}}
    monkeypatch.setattr(public_provider_http,'get',lambda *a,**kw:payload)
    enabled=dict(enable_provider_lookups=True,provider_allowlist=frozenset({'paris-lending-library-catalog'}))
    answer=quick_answers.answer('paris lending library dataset',**enabled)
    assert isinstance(answer,ProviderReply) and title in answer and '123456' not in answer
    default['publisher']='Wrong publisher'
    assert isinstance(quick_answers.answer('paris lending library dataset',**enabled),ProviderStatus)
