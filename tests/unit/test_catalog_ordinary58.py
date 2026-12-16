from app import public_provider_http,quick_answers
from app.verified_source_reply import ProviderReply,ProviderStatus


def test_mdn_direction_citation_does_not_run_or_relay_example_content(monkeypatch):
    monkeypatch.setattr(public_provider_http,'get',lambda *a,**kw:'<head><title>dir HTML global attribute - HTML | MDN</title></head><body>do not relay</body>')
    result=quick_answers.answer('مرجع اتجاه النص في HTML من MDN',enable_provider_lookups=True,provider_allowlist=frozenset({'mdn-html-dir-reference'}))
    assert isinstance(result,ProviderReply) and 'HTML dir attribute' in result and 'do not relay' not in result


def test_model_metadata_cannot_download_weights_or_submit_audio(monkeypatch):
    model='openai/whisper-tiny'
    got=[]
    payload={'id':model,'modelId':model,'private':False,'gated':False,'pipeline_tag':'automatic-speech-recognition',
             'weightLink':'https://example.test/never-follow', 'siblings':[{'rfilename':'weights'}]}
    monkeypatch.setattr(public_provider_http,'get',lambda u,p:got.append((u,p)) or payload)
    phrase='فهرس نموذج ويسبر تايني العام'
    assert quick_answers._provider_answer(phrase,frozenset({'other'})) is None and not got
    enabled=dict(enable_provider_lookups=True,provider_allowlist=frozenset({'whisper-tiny-public-catalog'}))
    result=quick_answers.answer(phrase,**enabled)
    assert isinstance(result,ProviderReply) and 'بدون تحميل النموذج' in result
    assert 'never-follow' not in result and got==[('https://huggingface.co/api/models/openai/whisper-tiny',{})]
    payload['gated']='auto'
    assert isinstance(quick_answers.answer(phrase,**enabled),ProviderStatus)
