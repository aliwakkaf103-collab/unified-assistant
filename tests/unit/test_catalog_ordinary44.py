import html

import pytest
from app import public_provider_http,quick_answers
from app.catalog_static_page import exact_page_title
from app.verified_source_reply import ProviderReply,ProviderStatus


@pytest.mark.parametrize('slug,phrase,title,url',[
    ('alexandria-manuscripts-center','مرجع مركز المخطوطات بمكتبة الإسكندرية','Manuscripts Center - Bibliotheca Alexandrina','https://www.bibalex.org/en/center/details/manuscriptscenter'),
    ('louvre-arch-tile-record','louvre arched tile record',"Carreau provenant d'un panneau orné d'une arcade et de motifs végétaux - Louvre site des collections",'https://collections.louvre.fr/en/ark:/53355/cl010332186'),
    ('greenwich-meridian-reference','مرجع خط غرينتش التاريخي','What is the Prime Meridian, and why is it in Greenwich?','https://www.rmg.co.uk/stories/time/what-prime-meridian-why-it-greenwich'),
])
def test_exact_public_record_retains_only_citation(monkeypatch,slug,phrase,title,url):
    other='https://example.test/different'
    calls=[]
    def fixture(target):
        return (f'<head><title>{html.escape(title)}</title><meta property="og:url" content="{target}"></head>'
                '<body>unrequested content</body>')
    monkeypatch.setattr(public_provider_http,'get',lambda u,p,**kw:calls.append((u,p,kw)) or fixture(url))
    assert quick_answers._provider_answer(phrase,frozenset({'different'})) is None and not calls
    on=dict(enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    result=quick_answers.answer(phrase,**on)
    assert isinstance(result,ProviderReply) and url in result and 'unrequested content' not in result
    assert calls==[(url,{},dict(text=True))]
    monkeypatch.setattr(public_provider_http,'get',lambda *a,**kw:fixture(other))
    assert isinstance(quick_answers.answer(phrase,**on),ProviderStatus)


def test_title_cannot_authorize_ambiguous_record_address(monkeypatch):
    url='https://example.test/source'
    good=f'<meta property="og:url" content="{url}">'
    conflict=f'<meta property="og:url" content="{url}" content="https://example.test/other">'
    for meta in (good+good,good+conflict,'</head><body>'+good+'</body>'):
        monkeypatch.setattr(public_provider_http,'get',lambda *a,**kw:f'<head><title>Exact title</title>{meta}</head>')
        assert not exact_page_title(url,'Exact title',expected_og_url=url)
