import html

import pytest
from app import public_provider_http,quick_answers
from app.verified_source_reply import ProviderReply,ProviderStatus


@pytest.mark.parametrize('slug,phrase,title,url',[
    ('byu-arabic-corpus-reference','byu arabic corpus reference','Arabic Corpus Tool','https://arabicorpus.byu.edu/'),
    ('aljazeera-arabic-grammar-reference','مرجع قواعد العربية على موقع تعلم العربية','قواعد | تعلم العربية','https://learning.aljazeera.net/ar/grammar'),
    ('siwar-arabic-lexicon-reference','مرجع منصة سوار للمعاجم','(SIWAR) Linguistic Lexicon Platform','https://ksaa.gov.sa/en/initiatives/50916-SIWAR-Linguistic-Lexicon-Platform'),
])
def test_corpus_references_do_not_send_text_or_perform_search(monkeypatch,slug,phrase,title,url):
    records=[]
    def fake(*args,**kwargs):
        records.append((args,kwargs))
        return f'<head><title>{html.escape(title)}</title><meta property="og:url" content="{url}"></head><body>corpus body not requested</body>'
    monkeypatch.setattr(public_provider_http,'get',fake)
    assert quick_answers._provider_answer(phrase+' extra input',frozenset({slug})) is None
    assert quick_answers._provider_answer(phrase,frozenset({'other'})) is None and not records
    enabled=dict(enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    result=quick_answers.answer(phrase,**enabled)
    assert isinstance(result,ProviderReply) and url in result and 'corpus body not requested' not in result
    assert records==[((url,{}),{'text':True})]
    monkeypatch.setattr(public_provider_http,'get',lambda *args,**kwargs:'<head><title>Request Rejected</title></head>')
    assert isinstance(quick_answers.answer(phrase,**enabled),ProviderStatus)
