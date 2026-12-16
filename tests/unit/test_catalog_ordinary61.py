import pytest
from app import public_provider_http,quick_answers
from app.verified_source_reply import ProviderReply,ProviderStatus


@pytest.mark.parametrize('slug,phrase,title,url',[
    ('waterloo-open-math-reference','مرجع الرياضيات المفتوح من واترلو',"CEMC's Open Courseware - Grades 9/10/11 Linear Relations, Analytic Geometry, Data Management, and Statistics",'https://courseware.cemc.uwaterloo.ca/42'),
    ('matplotlib-histogram-reference','matplotlib histogram reference','Histograms &#8212; Matplotlib 3.11.2 documentation','https://matplotlib.org/3.11.2/gallery/statistics/hist.html'),
])
def test_fixed_courseware_references_do_not_return_or_run_content(monkeypatch,slug,phrase,title,url):
    sent=[]
    monkeypatch.setattr(public_provider_http,'get',lambda u,p,**kw:sent.append((u,p,kw)) or f'<head><title>{title}</title></head><body>unrequested examples</body>')
    assert quick_answers._provider_answer(phrase,frozenset({'other'})) is None and not sent
    enabled=dict(enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    result=quick_answers.answer(phrase,**enabled)
    assert isinstance(result,ProviderReply) and url in result and 'unrequested examples' not in result
    assert sent==[(url,{},dict(text=True))]
    monkeypatch.setattr(public_provider_http,'get',lambda *a,**kw:'<head><title>Other version</title></head>')
    assert isinstance(quick_answers.answer(phrase,**enabled),ProviderStatus)
