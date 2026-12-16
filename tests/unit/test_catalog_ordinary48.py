import html

import pytest
from app import public_provider_http,quick_answers
from app.verified_source_reply import ProviderReply,ProviderStatus


@pytest.mark.parametrize('slug,phrase,title,url',[
    ('git-status-reference','مرجع أمر git status','Git - git-status Documentation','https://git-scm.com/docs/git-status'),
    ('postgresql-19-numeric-types','postgresql 19 numeric types reference','PostgreSQL: Documentation: 19: 8.1. Numeric Types','https://www.postgresql.org/docs/19/datatype-numeric.html'),
    ('sqlite-official-overview','sqlite official overview','About SQLite','https://www.sqlite.org/about.html'),
])
def test_exact_software_reference_never_returns_source_code(monkeypatch,slug,phrase,title,url):
    calls=[]
    fixture=f'<head><title>{html.escape(title)}</title><meta property="og:url" content="{url}"></head><body>unrequested documentation content</body>'
    monkeypatch.setattr(public_provider_http,'get',lambda u,p,**kw:calls.append((u,p,kw)) or fixture)
    assert quick_answers._provider_answer(phrase,frozenset({'other'})) is None and not calls
    allowed=dict(enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    answer=quick_answers.answer(phrase,**allowed)
    assert isinstance(answer,ProviderReply) and url in answer and 'unrequested' not in answer
    assert calls==[(url,{},dict(text=True))]
    monkeypatch.setattr(public_provider_http,'get',lambda *a,**kw:fixture.replace(html.escape(title),'Wrong documentation'))
    assert isinstance(quick_answers.answer(phrase,**allowed),ProviderStatus)
