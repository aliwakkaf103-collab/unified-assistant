from datetime import datetime,timedelta,timezone
import pytest
from app import public_provider_http,quick_answers
from app.verified_source_reply import ProviderReply,ProviderStatus


def _kp(minutes=0):
    now=datetime.now(timezone.utc)-timedelta(minutes=minutes)
    return {'time_tag':now.strftime('%Y-%m-%dT%H:%M:%S'),'estimated_kp':2.33}


_XML='''<Bills><Bill><NumberCode>C-3</NumberCode><ParliamentNumber>45</ParliamentNumber><SessionNumber>1</SessionNumber><LongTitleEn>Fixture Bill</LongTitleEn><StatusNameEn>Recorded Stage</StatusNameEn><Summary>Unrequested bill text</Summary></Bill></Bills>'''


@pytest.mark.parametrize('slug,command,payload,expected,wrong',[
    ('canada-bill-metadata','canada bill metadata: 45-1 C-3',_XML,'Fixture Bill (C-3, 45-1): Recorded Stage',_XML.replace('SessionNumber>1','SessionNumber>2')),
    ('noaa-kp-observation','noaa kp',[_kp(),_kp(30)],'2.33',[_kp(130)]),
])
def test_exact_public_reference_and_rejected_mismatch(monkeypatch,slug,command,payload,expected,wrong):
    calls=[]
    monkeypatch.setattr(public_provider_http,'get',lambda u,p,**kw:calls.append((u,p,kw)) or payload)
    assert quick_answers._provider_answer(command,frozenset({'some-other-id'})) is None and not calls
    result=quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    assert isinstance(result,ProviderReply) and expected in result and len(calls)==1
    assert 'Unrequested bill text' not in result
    monkeypatch.setattr(public_provider_http,'get',lambda *_,**kw:wrong)
    assert isinstance(quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug})),ProviderStatus)


def test_equally_recent_disagreeing_kp_records_are_rejected(monkeypatch):
    item=_kp()
    monkeypatch.setattr(public_provider_http,'get',lambda *_,**kw:[item,dict(item,estimated_kp=3.33)])
    assert isinstance(quick_answers.answer('noaa kp',enable_provider_lookups=True,provider_allowlist=frozenset({'noaa-kp-observation'})),ProviderStatus)
