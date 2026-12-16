import pytest
from app import public_provider_http,quick_answers
from app.verified_source_reply import ProviderReply,ProviderStatus


@pytest.mark.parametrize('slug,phrase,title,needle',[
    ('eso-orion-archive','eso orion archive','A deep infrared view of the Orion Nebula from HAWK-I | ESO','ESO eso1625a'),
    ('noirlab-orion-visible','noirlab orion visible','Exploring the Hidden Universe: Orion Nebula (visible) | NOIRLab','NOIRLab noirlab2630d'),
    ('mit-linear-algebra-archive','mit linear algebra course archive','Linear Algebra | Mathematics | MIT OpenCourseWare','MIT OpenCourseWare 18.06, Spring 2010'),
])
def test_exact_title_without_fetching_body_assets(monkeypatch,slug,phrase,title,needle):
    calls=[]
    html=f'<html><head><title>{title}</title></head><body>unrequested body</body></html>'
    monkeypatch.setattr(public_provider_http,'get',lambda u,p,**kw:calls.append((u,p,kw)) or html)
    assert quick_answers._provider_answer(phrase,frozenset({'off'})) is None and not calls
    result=quick_answers.answer(phrase,enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    assert isinstance(result,ProviderReply) and needle in result and 'unrequested body' not in result
    assert len(calls)==1 and calls[0][2]=={'text':True}
    monkeypatch.setattr(public_provider_http,'get',lambda *_,**kw:'<html><head><title>Different record</title></head></html>')
    assert isinstance(quick_answers.answer(phrase,enable_provider_lookups=True,provider_allowlist=frozenset({slug})),ProviderStatus)
