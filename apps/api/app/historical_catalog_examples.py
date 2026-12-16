"""Fixed original examples shared by source audits and offline restored-source help."""

HISTORICAL_EXAMPLES = {'bitcoin-block-height': 'bitcoin block height',
 'coinbase-spot': 'btc price',
 'coingecko-price': 'coingecko price: bitcoin',
 'coinpaprika-coin': 'coin info: btc-bitcoin',
 'crypto-fear-greed': 'crypto fear index',
 'datamuse-words': 'similar words: light',
 'dnd-monster': 'dnd monster: adult-black-dragon',
 'dog-photo': 'dog photo',
 'emsc-quake': 'emsc quake',
 'english-dictionary': 'define: serendipity',
 'freetogame-game': 'free game: 540',
 'geonet-quakes': 'nz quakes',
 'gleif-lei': 'lei: 5493001KJTIIGC8Y1R12',
 'go-module-version': 'go module: github.com/gin-gonic/gin',
 'gold-price': 'gold price',
 'hex-package': 'hex package: phoenix',
 'homebrew-formula': 'brew formula: wget',
 'ice-and-fire-character': 'got character: 583',
 'kraken-ticker': 'kraken btc price',
 'magic-card': 'magic card: Black Lotus',
 'meal-recipe': 'meal: Arrabiata',
 'metacpan-release': 'cpan release: Mojolicious',
 'mlb-team': 'mlb team: 147',
 'modrinth-project': 'modrinth: sodium',
 'musicbrainz-artist': 'musicbrainz artist: 5b11f4ce-a62d-471e-81fc-a69a8278c7da',
 'nasa-small-body': 'small body: 433',
 'poetrydb-poems': 'poems by: Emily Dickinson',
 'public-holidays': 'holidays: US 2026',
 'rick-morty-character': 'rick and morty: 1',
 'tfl-status': 'tube status',
 'tv-show': 'tv show: 1',
 'uk-carbon-intensity': 'uk carbon: 2026-12-15',
 'uk-postcode': 'uk postcode: SW1A1AA',
 'us-zipcode': 'us zip: 90210',
 'valorant-agent': 'valorant agent: e370fa57-4757-3604-3648-499e1f642d3f',
 'worldbank-population': 'population: SYR'}
HISTORICAL_EXAMPLES.update({
    'hackage-package':'hackage package: aeson', 'dockerhub-tag':'docker tag: nginx',
    'npm-package-version':'npm package: react', 'vam-object':'vam object: O12345',
    'clojars-artifact':'clojars artifact: clojure-complete', 'brazil-state':'brazil state: 33',
    'openalex-work':'openalex work: W2741809807', 'wiktionary-entry':'wiktionary entry: light', 'xkcd-comic':'xkcd',
})

HISTORICAL_EXAMPLES.update({'cat-fact': 'cat fact', 'trivia-question': 'quiz question', 'trivia-api-question': 'trivia question', 'loc-book': 'loc book: damascus', 'openverse-image': 'openverse image: damascus', 'on-this-day': 'on this day: 12/16', 'mangadex-manga': 'manga: 32d76d19-8a05-4db0-9fc2-e0b0648fe9d0', 'bitfinex-ticker': 'bitfinex btc', 'gemini-ticker': 'gemini btc', 'bitstamp-ticker': 'bitstamp btc', 'coinlore-coin': 'coinlore: 90', 'blockstream-height': 'blockstream height'})
HISTORICAL_EXAMPLES.update({'germany-power-price': 'germany power price: 2026-12-15', 'aviation-metar': 'metar: OSDI', 'obis-occurrence': 'obis species: Delphinus delphis', 'worms-species': 'worms species: 137094', 'itis-taxonomy': 'itis name: Triticum aestivum', 'inaturalist-taxon': 'inaturalist taxon: 47219', 'chess-player': 'chess player: magnuscarlsen', 'lichess-player': 'lichess player: DrNykterstein', 'digimon-entry': 'digimon: agumon'})

HISTORICAL_EXAMPLES.update({'cocktail-recipe':'cocktail: margarita','rxnorm-drug':'rxnorm: aspirin','pubmed-article':'pubmed: 20219726','england-floods':'england floods','sefaria-text':'sefaria text: Genesis.1.1','bible-verse':'bible verse: john 3:16'})

HISTORICAL_EXAMPLES.update({'iss-position':'iss position','espn-scoreboard':'premier league today','openfda-label':'fda label: aspirin','dailymed-label':'dailymed: aspirin','cbr-rates':'cbr rates'})

HISTORICAL_EXAMPLES.update({'nasa-asteroid-approaches':'asteroid approaches','celestrak-tle':'satellite tle: 25544','clinical-trial':'trial: NCT06750055'})

HISTORICAL_EXAMPLES.update({'npi-provider':'npi: 1881018208','random-fact':'random fact'})


ARABIC_EXAMPLES = {
    'cat-fact': ('معلومة عن القطط', 'معلومة عن القطط'),
    'english-dictionary': ('تعريف كلمة إنكليزية', 'تعريف كلمة: serendipity'),
    'wiktionary-entry': ('تعريف من ويكشينري', 'معنى كلمة: light'),
    'meal-recipe': ('وصفة أكل', 'وصفة أكل: Arrabiata'),
    'trivia-question': ('سؤال مسابقة', 'سؤال مسابقة'),
    'trivia-api-question': ('سؤال ثقافة عامة', 'سؤال ثقافة عامة'),
    'loc-book': ('كتاب من مكتبة الكونغرس', 'كتاب مكتبة الكونغرس: damascus'),
    'worldbank-population': ('عدد سكان من البنك الدولي', 'عدد سكان: SYR'),
    'public-holidays': ('عطل رسمية ببلد وسنة', 'عطل رسمية: US 2026'),
    'tfl-status': ('حالة مترو لندن', 'حالة مترو لندن'),
    'modrinth-project': ('مشروع من مودرينث', 'مشروع مودرينث: sodium'),
    'freetogame-game': ('سجل لعبة مجانية', 'لعبة مجانية: 540'),
}

if ARABIC_EXAMPLES.keys()-HISTORICAL_EXAMPLES.keys():
    raise ValueError('Historical Arabic examples must belong to the audited restoration roster.')
