from datetime import datetime,timedelta,timezone
import pytest
from app import public_provider_http,quick_answers
from app.verified_source_reply import ProviderReply,ProviderStatus


def _observation(hours=0):
    timestamp=(datetime.now(timezone.utc)-timedelta(hours=hours)).strftime('%Y-%m-%dT%H:%M:%SZ')
    return {'type':'Feature','id':'on-143','properties':{'name':{'en':'Toronto'},'region':{'en':'City of Toronto'},'currentConditions':{'timestamp':{'en':timestamp},'temperature':{'units':{'en':'C'},'value':{'en':8.9}},'station':{'value':{'en':'Fixture Station'}}}}}


_XML='''<searchRetrieveResponse xmlns="http://www.loc.gov/zing/srw/" xmlns:o="http://www.openarchives.org/OAI/2.0/oai_dc/" xmlns:dc="http://purl.org/dc/elements/1.1/">
<numberOfRecords>1</numberOfRecords><records><record><recordData><o:dc><dc:title>Fixture Library Item</dc:title><dc:identifier>1421547953</dc:identifier><dc:date>2010</dc:date></o:dc></recordData></record></records></searchRetrieveResponse>'''


@pytest.mark.parametrize('slug,command,response,wanted,wrong',[
    ('eccc-toronto-observation','eccc toronto observation',_observation(),'8.9 °C',_observation(12)),
    ('dnb-record','dnb record: 1421547953',_XML,'Fixture Library Item (2010)',_XML.replace('1421547953','1421547952')),
])
def test_exact_matches_and_rejected_mismatches(monkeypatch,slug,command,response,wanted,wrong):
    calls=[]
    monkeypatch.setattr(public_provider_http,'get',lambda u,p,**kw:calls.append((u,p,kw)) or response)
    assert quick_answers._provider_answer(command,frozenset({'disabled'})) is None and not calls
    result=quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    assert isinstance(result,ProviderReply) and wanted in result and len(calls)==1
    monkeypatch.setattr(public_provider_http,'get',lambda *_,**kw:wrong)
    assert isinstance(quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug})),ProviderStatus)
