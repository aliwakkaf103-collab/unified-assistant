from app import historical_catalog_examples,new_catalog_examples,public_provider_http,quick_answers
from app.verified_source_reply import ProviderStatus
from scripts.catalog_restoration_audit import HISTORICAL_EXAMPLES


def test_catalog_examples_keep_their_exact_source_when_routes_coexist(monkeypatch):
    rows=[(slug,'en',phrase) for slug,phrase in HISTORICAL_EXAMPLES.items()]
    rows.extend((slug,'ar',phrase) for slug,(_,phrase) in historical_catalog_examples.ARABIC_EXAMPLES.items())
    rows.extend((row[0],lang,phrase) for row in new_catalog_examples.EXAMPLES
                for lang,phrase in (('en',row[3]),('ar',row[4])))
    everyone=frozenset(slug for slug,_,_ in rows)
    calls=[]

    def fixture(url,params,**options):
        calls.append((url,params,options))
        raise ValueError('This fixture never contacts a provider.')

    monkeypatch.setattr(public_provider_http,'get',fixture)
    for slug,lang,phrase in rows:
        calls.clear()
        alone=quick_answers._provider_answer(phrase,frozenset({slug}))
        assert isinstance(alone,ProviderStatus) and len(calls)==1,(slug,lang,'isolated route')
        expected=list(calls)
        calls.clear()
        normal=quick_answers.answer(phrase,enable_provider_lookups=True,provider_allowlist=everyone)
        assert isinstance(normal,ProviderStatus) and calls==expected,(slug,lang,'reviewed routes combined')
        calls.clear()
        all_known=quick_answers._provider_answer(phrase)
        assert isinstance(all_known,ProviderStatus) and calls==expected,(slug,lang,'legacy routes combined')
