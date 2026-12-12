from app import eurostat_population as e, quick_answers


def test_exact_report_year_and_country(monkeypatch):
    dims={k:{'category':{'index':{v:0}}} for k,v in {'geo':'DE','time':'2024','sex':'T','age':'TOTAL','unit':'NR'}.items()}
    data={'class':'dataset','source':'ESTAT','size':[1,1,1,1,1],'dimension':dims,'value':{'0':83456045}}
    monkeypatch.setattr(e.public_provider_http,'get',lambda *_:data)
    got=quick_answers.answer('eurostat population: DE 2024',enable_provider_lookups=True)
    assert '83,456,045' in got and '1 January 2024' in got
    assert 'could not verify' in quick_answers.answer('eurostat population: DE 2025',enable_provider_lookups=True)
    assert e.lookup('eurostat population: SY 2024') is None
