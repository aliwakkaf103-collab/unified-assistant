from app import nasa_library as n, quick_answers


def test_nasa_catalog(monkeypatch):
    calls=[]

    def get(url, params):
        calls.append((url,params))
        return {'collection':{'items':[{'data':[{'nasa_id':'apollo_11','title':'Moon <i>landing</i>','media_type':'image'}]}, {'data':[{'nasa_id':'../../bad','title':'bad','media_type':'image'}]}]}}

    monkeypatch.setattr(n.public_provider_http,'get',get)
    out=quick_answers._provider_answer('صور ناسا: أبولو 11')
    assert 'Moon landing' in out and 'https://images.nasa.gov/details/apollo_11' in out and 'bad' not in out
    assert calls == [('https://images-api.nasa.gov/search', {'q':'Apollo 11','media_type':'image','page_size':3})]
    assert 'Choose' in quick_answers._provider_answer('NASA images: unknown')
    assert len(calls)==1
