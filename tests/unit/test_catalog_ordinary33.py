from datetime import date,timedelta
import pytest
from app import public_provider_http,quick_answers
from app.verified_source_reply import ProviderReply,ProviderStatus


_STEPS=[date(2024,1,4)+timedelta(days=7*i) for i in range(50)]
_MULTI={'year':2024,'numphases':50,'phasedata':[{'year':d.year,'month':d.month,'day':d.day,'time':'12:10','phase':('Full Moon' if i%4==2 else 'New Moon')} for i,d in enumerate(_STEPS)]}
_BNF='''<searchRetrieveResponse xmlns="http://www.loc.gov/zing/srw/" xmlns:o="http://www.openarchives.org/OAI/2.0/oai_dc/" xmlns:dc="http://purl.org/dc/elements/1.1/"><numberOfRecords>1</numberOfRecords><records><record><recordData><o:dc><dc:identifier>http://catalogue.bnf.fr/ark:/12148/cb45249689r</dc:identifier><dc:title>Fixture French record</dc:title></o:dc></recordData></record></records></searchRetrieveResponse>'''
_GUT='''<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns:p="http://www.gutenberg.org/2009/pgterms/" xmlns:d="http://purl.org/dc/terms/"><p:ebook rdf:about="ebooks/84"><d:title>Fixture Gutenberg title</d:title><d:description>omitted text</d:description></p:ebook></rdf:RDF>'''


@pytest.mark.parametrize('slug,command,payload,expected,wrong',[
    ('usno-full-moon-month','usno full moon: 2024-01',_MULTI,'2024-01-18 12:10 UT',dict(_MULTI,year=2025)),
    ('bnf-record','bnf record: cb45249689r',_BNF,'Fixture French record',_BNF.replace('cb45249689r','cb45249689b')),
    ('gutenberg-ebook','gutenberg ebook: 84',_GUT,'Fixture Gutenberg title',_GUT.replace('ebooks/84','ebooks/85')),
])
def test_public_reference_matches_exact_requested_id_or_month(monkeypatch,slug,command,payload,expected,wrong):
    calls=[]
    monkeypatch.setattr(public_provider_http,'get',lambda u,p,**kw:calls.append((u,p,kw)) or payload)
    assert quick_answers._provider_answer(command,frozenset({'disabled'})) is None and not calls
    result=quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    assert isinstance(result,ProviderReply) and expected in result and len(calls)==1 and 'omitted text' not in result
    monkeypatch.setattr(public_provider_http,'get',lambda *_,**kw:wrong)
    assert isinstance(quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug})),ProviderStatus)


def test_arabic_library_title_question_rejects_free_form_text(monkeypatch):
    calls=[]
    monkeypatch.setattr(public_provider_http,'get',lambda u,p,**kw:calls.append((u,p)) or _BNF)
    allowed=frozenset({'bnf-record'})
    assert quick_answers._provider_answer('شو عنوان سجل مكتبة فرنسا الوطنية: رواية من مكتبتي الخاصة',allowed) is None
    assert not calls
    result=quick_answers.answer('شو عنوان سجل مكتبة فرنسا الوطنية: cb45249689r',enable_provider_lookups=True,provider_allowlist=allowed)
    assert isinstance(result,ProviderReply) and 'بيانات' not in result and 'ما تأكدنا' in result and len(calls)==1
