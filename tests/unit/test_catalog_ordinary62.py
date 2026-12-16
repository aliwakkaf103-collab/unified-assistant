import pytest
from app import public_provider_http,quick_answers
from app.verified_source_reply import ProviderReply,ProviderStatus


@pytest.mark.parametrize('slug,phrase,title,url',[
    ('pandas-series-mean-reference','مرجع المتوسط في بانداز','pandas.Series.mean &#8212; pandas 3.1.2 documentation',
     'https://pandas.pydata.org/docs/reference/api/pandas.Series.mean.html'),
    ('vega-lite-aggregation-reference','vega lite aggregation reference','Aggregation | Vega-Lite','https://vega.github.io/vega-lite/docs/aggregate.html'),
])
def test_exact_aggregation_reference_is_read_only_and_minimal(monkeypatch,slug,phrase,title,url):
    records=[]
    def page(u,params,**kw):
        records.append((u,params,kw))
        return f'<head><title>{title}</title><meta property="og:url" content="{url}"></head><body>unrequested aggregation examples</body>'
    monkeypatch.setattr(public_provider_http,'get',page)
    assert quick_answers._provider_answer(phrase+' sensitive rows',frozenset({slug})) is None and not records
    opts=dict(enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    result=quick_answers.answer(phrase,**opts)
    assert isinstance(result,ProviderReply) and url in result and 'unrequested' not in result
    assert records==[(url,{},dict(text=True))]
    monkeypatch.setattr(public_provider_http,'get',lambda *a,**kw:'<head><title>Wrong reference</title></head>')
    assert isinstance(quick_answers.answer(phrase,**opts),ProviderStatus)
