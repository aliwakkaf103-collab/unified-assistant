import pytest
from app import public_provider_http,quick_answers
from app.verified_source_reply import ProviderReply,ProviderStatus


_WAHL='''Copyright test;
License test;
;
Bundestagswahl 2025;
Amtliches Endergebnis;
Nr;Gebiet;gehört zu;Gewählt;Wahlberechtigte;;;;Wählende
;;;;Erststimmen;;;;Erststimmen
;;;;Endgültig;;;;Endgültig
99;Bundesgebiet;;;60510631;;;;49928653
'''
_TNA={'id':'C3540630','citableReference':'DL 10/197','coveringDates':'1297','scopeContent':{'description':'<p>Magna Carta. Fixture.</p>'},'people':['not returned']}
_CONDA={'distributions':[{'version':'1.17.0','full_name':'conda-forge/six/1.17.0/noarch/fake.conda','attrs':{'license':'MIT','depends':['not returned']}}]}


@pytest.mark.parametrize('slug,command,fixture,expected,wrong',[
    ('germany-2025-turnout','germany 2025 turnout',_WAHL,'82.5%',_WAHL.replace('Amtliches Endergebnis','Zwischenergebnis')),
    ('tna-magna-carta','national archives magna carta',_TNA,'Magna Carta. Fixture.',dict(_TNA,coveringDates='1215')),
    ('conda-forge-release','conda forge release: six 1.17.0',_CONDA,'six 1.17.0: MIT',{'distributions':[dict(_CONDA['distributions'][0],version='1.17.1')]}),
])
def test_exact_narrow_scope(monkeypatch,slug,command,fixture,expected,wrong):
    calls=[]
    monkeypatch.setattr(public_provider_http,'get',lambda u,p,**kw:calls.append((u,p,kw)) or fixture)
    assert quick_answers._provider_answer(command,frozenset({'disabled'})) is None and not calls
    result=quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    assert isinstance(result,ProviderReply) and expected in result and len(calls)==1 and 'not returned' not in result
    monkeypatch.setattr(public_provider_http,'get',lambda *_,**kw:wrong)
    assert isinstance(quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug})),ProviderStatus)
