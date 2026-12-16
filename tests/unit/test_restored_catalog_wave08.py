import pytest

from app import catalog_restored8, public_provider_http, quick_answers
from app.verified_source_reply import ProviderReply, ProviderStatus

CASES = {'coinbase-spot': ('btc price', {'data': {'base': 'BTC', 'currency': 'USD', 'amount': '44400.00'}}, '44400'),
 'kraken-ticker': ('kraken btc price',
                   {'error': [], 'result': {'XXBTZUSD': {'c': ['44396.0', '0.5']}}},
                   '44396'),
 'coinpaprika-coin': ('coin info: btc-bitcoin',
                      {'id': 'btc-bitcoin', 'name': 'Bitcoin', 'symbol': 'BTC', 'rank': 1, 'is_active': True},
                      'Bitcoin'),
 'coingecko-price': ('coingecko price: bitcoin', {'bitcoin': {'usd': 44464.0}}, '44,464'),
 'bitcoin-block-height': ('bitcoin block height', 980342, '980,342'),
 'gold-price': ('gold price', {'symbol': 'XAU', 'price': 3699.04}, '3,699'),
 'crypto-fear-greed': ('crypto fear index',
                       {'data': [{'value': '6', 'value_classification': 'Extreme Fear'}]},
                       '6/100'),
 'english-dictionary': ('define: serendipity',
                        [{'word': 'serendipity',
                          'meanings': [{'partOfSpeech': 'noun',
                                        'definitions': [{'definition': 'A happy chance'}]}]}],
                        'A happy chance'),
 'dog-photo': ('dog photo',
               {'status': 'success', 'message': 'https://images.dog.ceo/breeds/hound/dog.jpg'},
               'images.dog.ceo'),
 'gleif-lei': ('lei: 5493001KJTIIGC8Y1R12',
               {'data': {'id': '5493001KJTIIGC8Y1R12',
                         'attributes': {'entity': {'legalName': {'name': 'EXAMPLE CORP'}}}}},
               'EXAMPLE CORP'),
 'worldbank-population': ('population: SYR',
                          [{'page': 1},
                           [{'indicator': {'id': 'SP.POP.TOTL'},
                             'country': {'value': 'Syrian Arab Republic'},
                             'date': '2025',
                             'value': 25620427,
                             'countryiso3code': 'SYR'}]],
                          '25,620,427'),
 'public-holidays': ('holidays: US 2026',
                     [{'date': '2026-01-01', 'name': "New Year's Day", 'countryCode': 'US'}],
                     "New Year's Day"),
 'modrinth-project': ('modrinth: sodium', {'slug': 'sodium', 'title': 'Sodium', 'downloads': 1000}, 'Sodium'),
 'tv-show': ('tv show: 1',
             {'id': 1, 'name': 'Under the Dome', 'status': 'Ended', 'premiered': '2013-06-24'},
             'Under the Dome'),
 'magic-card': ('magic card: Black Lotus',
                {'object': 'card', 'name': 'Black Lotus', 'set_name': 'Alpha', 'rarity': 'rare'},
                'Alpha'),
 'dnd-monster': ('dnd monster: adult-black-dragon',
                 {'index': 'adult-black-dragon',
                  'name': 'Adult Black Dragon',
                  'hit_points': 195,
                  'challenge_rating': 14},
                 '195'),
 'musicbrainz-artist': ('musicbrainz artist: 5b11f4ce-a62d-471e-81fc-a69a8278c7da',
                        {'id': '5b11f4ce-a62d-471e-81fc-a69a8278c7da',
                         'name': 'Example group',
                         'type': 'Group'},
                        'Example group'),
 'rick-morty-character': ('rick and morty: 1',
                          {'id': 1, 'name': 'Example character', 'species': 'Human'},
                          'Example character'),
 'valorant-agent': ('valorant agent: e370fa57-4757-3604-3648-499e1f642d3f',
                    {'status': 200,
                     'data': {'uuid': 'e370fa57-4757-3604-3648-499e1f642d3f',
                              'displayName': 'Example character'}},
                    'Example character'),
 'freetogame-game': ('free game: 540', {'id': 540, 'title': 'Example title'}, 'Example title')}


def test_every_restored_route_has_fixture():
    assert set(CASES) == {slug for slug, _, _ in catalog_restored8.ROUTES}


@pytest.mark.parametrize('slug', tuple(CASES))
def test_route_and_allowlist(monkeypatch, slug):
    phrase, payload, needle = CASES[slug]
    called = []
    monkeypatch.setattr(public_provider_http, 'get', lambda url, params: called.append((url, params)) or payload)
    assert quick_answers._provider_answer(phrase, frozenset({'other-provider'})) is None
    assert not called
    reply = quick_answers.answer(phrase, enable_provider_lookups=True, provider_allowlist=frozenset({slug}))
    assert isinstance(reply, ProviderReply) and needle in reply
    assert len(called) == 1
    monkeypatch.setattr(public_provider_http, 'get', lambda *_: {'unexpected': {'shape': True}})
    reply = quick_answers.answer(phrase, enable_provider_lookups=True, provider_allowlist=frozenset({slug}))
    assert isinstance(reply, ProviderStatus)
