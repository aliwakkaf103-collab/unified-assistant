from app import public_provider_http,quick_answers
from app.verified_source_reply import ProviderReply,ProviderStatus


def test_melbourne_garden_catalog_never_sends_or_returns_map_geometry(monkeypatch):
    dataset='renewals-for-nature-city-of-melbourne-garden-bed-inventory-2024'
    title='Renewals for Nature: City of Melbourne garden bed inventory 2024'
    captured=[]
    payload={'dataset_id':dataset,'dataset_uid':'da_hz1ujx','data_visible':True,'fields':['unrequested material'],
             'metas':{'default':{'title':title,'publisher':'data.melbourne.vic.gov.au'}}}
    monkeypatch.setattr(public_provider_http,'get',lambda u,p:captured.append((u,p)) or payload)
    kw=dict(enable_provider_lookups=True,provider_allowlist=frozenset({'melbourne-garden-inventory-catalog'}))
    out=quick_answers.answer('فهرس جرد أحواض حدائق ملبورن',**kw)
    assert isinstance(out,ProviderReply) and title in out and 'unrequested' not in out
    assert captured==[('https://data.melbourne.vic.gov.au/api/explore/v2.1/catalog/datasets/'+dataset,{})]
    payload['data_visible']=False
    assert isinstance(quick_answers.answer('melbourne garden inventory catalog',**kw),ProviderStatus)


def test_met_office_reference_rejects_a_forecast_page_substitution(monkeypatch):
    url='https://www.metoffice.gov.uk/research/climate/maps-and-data/data/haduk-grid/datasets'
    kw=dict(enable_provider_lookups=True,provider_allowlist=frozenset({'metoffice-haduk-grid-reference'}))
    monkeypatch.setattr(public_provider_http,'get',lambda *a,**k:f'<head><title>HadUK-Grid Datasets - Met Office</title><meta property="og:url" content="{url}"></head>')
    assert isinstance(quick_answers.answer('met office haduk grid reference',**kw),ProviderReply)
    monkeypatch.setattr(public_provider_http,'get',lambda *a,**k:'<head><title>UK weather forecast</title></head>')
    assert isinstance(quick_answers.answer('met office haduk grid reference',**kw),ProviderStatus)
