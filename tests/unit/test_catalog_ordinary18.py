from app import public_provider_http, quick_answers
from app.verified_source_reply import ProviderReply,ProviderStatus


_FIXTURE='''<Legislation xmlns="http://www.legislation.gov.uk/namespaces/legislation"
  xmlns:m="http://www.legislation.gov.uk/namespaces/metadata" xmlns:dc="http://purl.org/dc/elements/1.1/">
  <m:Metadata><dc:identifier>http://www.legislation.gov.uk/ukpga/2010/15/introduction</dc:identifier>
   <dc:title>Example Act 2010</dc:title><m:PrimaryMetadata>
   <m:DocumentMainType Value="UnitedKingdomPublicGeneralAct"/><m:Year Value="2010"/>
   <m:Number Value="15"/><m:EnactmentDate Date="2010-04-08"/>
  </m:PrimaryMetadata></m:Metadata><Primary>Document text is outside this response.</Primary>
</Legislation>'''


def test_verified_metadata_only_and_default_off(monkeypatch):
    calls=[]
    monkeypatch.setattr(public_provider_http,'get',lambda u,p,**kw:calls.append((u,p,kw)) or _FIXTURE)
    command='uk act metadata: 2010/15'
    assert quick_answers._provider_answer(command,frozenset({'unrelated'})) is None
    assert quick_answers._provider_answer('uk act metadata: 2010/15/contents',frozenset({'uk-act-metadata'})) is None
    assert not calls
    result=quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({'uk-act-metadata'}))
    assert isinstance(result,ProviderReply) and 'Example Act 2010 (2010 c. 15), 2010-04-08' in result
    assert 'Document text is outside' not in result
    assert calls==[('https://www.legislation.gov.uk/ukpga/2010/15/introduction/data.xml',{},{'text':True})]


def test_nonmatching_citation_does_not_count_as_source_reply(monkeypatch):
    monkeypatch.setattr(public_provider_http,'get',lambda *_,**kw:_FIXTURE.replace('Value="15"','Value="16"'))
    result=quick_answers.answer('uk act metadata: 2010/15',enable_provider_lookups=True,provider_allowlist=frozenset({'uk-act-metadata'}))
    assert isinstance(result,ProviderStatus)
