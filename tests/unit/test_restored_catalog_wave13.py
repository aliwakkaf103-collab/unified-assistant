from datetime import datetime, timezone
import pytest

from app import public_provider_http, quick_answers
from app.verified_source_reply import ProviderReply, ProviderStatus


@pytest.mark.parametrize('slug,command,payload,expected', [
 ('germany-power-price','germany power price: 2026-12-15',{'unix_seconds':list(range(1797289200,1797289200+86400,900)),'price':[163.9]*96,'unit':'EUR / MWh'},'163.9'),
 ('aviation-metar','metar: OSDI',[{'icaoId':'OSDI','rawOb':'METAR OSDI EXAMPLE','obsTime':int(datetime.now(timezone.utc).timestamp())}], 'METAR OSDI'),
 ('obis-occurrence','obis species: Delphinus delphis',{'total':10,'results':[{'scientificName':'Delphinus delphis'}]},'10 occurrence'),
 ('worms-species','worms species: 137094',{'AphiaID':137094,'scientificname':'Delphinus delphis','status':'accepted'},'accepted'),
 ('itis-taxonomy','itis name: Triticum aestivum',{'scientificNames':[{'combinedName':'Triticum aestivum var. spelta','tsn':'1'},{'combinedName':'Triticum aestivum','tsn':'42237'}]},'42237'),
 ('inaturalist-taxon','inaturalist taxon: 47219',{'results':[{'id':47219,'rank':'species','name':'Apis mellifera'}]},'Apis mellifera'),
 ('chess-player','chess player: magnuscarlsen',{'username':'magnuscarlsen','followers':1},'magnuscarlsen'),
 ('lichess-player','lichess player: DrNykterstein',{'username':'DrNykterstein','perfs':{'blitz':{'rating':2800}}},'2800'),
 ('digimon-entry','digimon: agumon',[{'name':'Agumon','level':'Rookie'}],'Rookie'),
])
def test_read_only_routes(monkeypatch,slug,command,payload,expected):
    calls=[]
    monkeypatch.setattr(public_provider_http,'get',lambda u,p: calls.append((u,p)) or payload)
    assert quick_answers._provider_answer(command,frozenset({'not-this-provider'})) is None and not calls
    result=quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    assert isinstance(result,ProviderReply) and expected in result and len(calls)==1
    monkeypatch.setattr(public_provider_http,'get',lambda *_: {'wrong':True})
    result=quick_answers.answer(command,enable_provider_lookups=True,provider_allowlist=frozenset({slug}))
    assert isinstance(result,ProviderStatus)
