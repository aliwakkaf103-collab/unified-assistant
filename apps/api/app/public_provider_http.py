"""Bounded read path for new public provider adapters (not legacy live tools)."""
from __future__ import annotations

import json
import re
import threading
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

import httpx

_PATHS = {
    'www.data.gouv.fr': r'/api/1/datasets/collections-des-musees-de-france-base-joconde/',
    'www.e-rara.ch': r'/oai/',
    'api.finto.fi': r'/rest/v1/yso/data',
    'catalogodatos.gub.uy': r'/api/3/action/package_show',
    'www.patrimoniocultural.gob.cl': r'/servicios/accede-la-biblioteca-publica-digital',
    'www.datos.gov.co': r'/api/views/t4gn-wpiq',
    'data.melbourne.vic.gov.au': r'/api/explore/v2[.]1/catalog/datasets/renewals-for-nature-city-of-melbourne-garden-bed-inventory-2024',
    'www.metoffice.gov.uk': r'/research/climate/maps-and-data/data/haduk-grid/datasets',
    'pandas.pydata.org': r'/docs/reference/api/pandas[.]Series[.]mean[.]html',
    'vega.github.io': r'/vega-lite/docs/aggregate[.]html',
    'courseware.cemc.uwaterloo.ca': r'/42',
    'matplotlib.org': r'/3[.]11[.]2/gallery/statistics/hist[.]html',
    'developer.mozilla.org': r'/en-US/docs/Web/HTML/Reference/Global_attributes/dir',
    'huggingface.co': r'/api/models/openai/whisper-tiny',
    'data.gov.ie': r'/api/3/action/package_show',
    'opendata-ajuntament.barcelona.cat': r'/data/api/3/action/package_show',
    'ckan0.cf.opendata.inter.prod-toronto.ca': r'/api/3/action/package_show',
    'data.boston.gov': r'/api/3/action/package_show',
    'opendata.paris.fr': r'/api/explore/v2[.]1/catalog/datasets/tous-les-documents-des-bibliotheques-de-pret',
    'data.cityofchicago.org': r'/api/views/ej32-qgdr',
    'data.seattle.gov': r'/api/views/tmmm-ytt6',
    'data.baltimorecity.gov': r'/datasets/bniajfi::percent-of-area-covered-by-trees-community-statistical-area',
    'arabicorpus.byu.edu': r'/',
    'learning.aljazeera.net': r'/ar/grammar',
    'ksaa.gov.sa': r'/en/initiatives/50916-SIWAR-Linguistic-Lexicon-Platform',
    'www.sqlite.org': r'/about[.]html',
    'git-scm.com': r'/docs/git-status',
    'www.postgresql.org': r'/docs/19/datatype-numeric[.]html',
    'www.bibalex.org': r'/en/center/details/manuscriptscenter',
    'collections.louvre.fr': r'/en/ark:/53355/cl010332186',
    'www.rmg.co.uk': r'/stories/time/what-prime-meridian-why-it-greenwich',
    'servicios.ine.es': r'/wstempus/js/EN/DATOS_SERIE/IPC251852',
    'www.inegi.org.mx': r'/temas/inpc/',
    'www.eia.gov': r'/energyexplained/solar/',
    'www.eso.org': r'/public/images/eso1625a/',
    'noirlab.edu': r'/public/images/noirlab2630d/',
    'ocw.mit.edu': r'/courses/18-06-linear-algebra-spring-2010/',
    'store.steampowered.com': r'/api/appdetails',
    'de1.api.radio-browser.info': r'/json/stations/byuuid/c3defce9-771c-46a3-b5ed-b68487f8aceb',
    'api.osf.io': r'/v2/nodes/w6fkz/',
    'zenodo.org': r'/api/records/10155614',
    'archive.softwareheritage.org': r'/api/1/origin/https://github[.]com/scipy/scipy/get/',
    'plato.stanford.edu': r'/entries/logic-classical/',
    'mathworld.wolfram.com': r'/PythagoreanTheorem[.]html',
    'transport.opendata.ch': r'/v1/locations',
    'aa.usno.navy.mil': r'/api/moon/phases/year',
    'catalogue.bnf.fr': r'/api/SRU',
    'www.gutenberg.org': r'/cache/epub/[1-9][0-9]{0,6}/pg[1-9][0-9]{0,6}[.]rdf',
    'cds.climate.copernicus.eu': r'/api/catalogue/v1/collections/reanalysis-era5-single-levels',
    'api.opentopodata.org': r'/v1/srtm90m',
    'www.fema.gov': r'/api/open/v2/DisasterDeclarationsSummaries',
    'www.bbc.co.uk': r'/programmes/[bpm][0-9a-z]{7}[.]json',
    'api.openf1.org': r'/v1/meetings',
    'data.energystar.gov': r'/resource/p5st-her9[.]json',
    'www.saferproducts.gov': r'/RestWebServices/Recall',
    'api.nsf.gov': r'/services/v1/awards/2005404[.]json',
    'data.ssb.no': r'/api/pxwebapi/v2/tables/07459',
    'bdl.stat.gov.pl': r'/api/v1/subjects/K1',
    'gml.noaa.gov': r'/webdata/ccgg/trends/co2/co2_mm_mlo[.]csv',
    'api3.geo.admin.ch': r'/rest/services/ech/MapServer/ch[.]bafu[.]bundesinventare-bln',
    'ghoapi.azureedge.net': r'/api/Indicator[(]%27WSH_WATER_BASIC%27[)]',
    'api.stackexchange.com': r'/2[.]3/info',
    'taginfo.openstreetmap.org': r'/api/4/tag/stats',
    'www.bundeswahlleiterin.de': r'/bundestagswahlen/2025/ergebnisse/opendata/btw25/csv/kerg[.]csv',
    'discovery.nationalarchives.gov.uk': r'/API/records/v1/details/C3540630',
    'api.anaconda.org': r'/release/conda-forge/[a-z][a-z0-9_-]{1,38}/[0-9]{1,4}[.][0-9]{1,4}[.][0-9]{1,4}',
    'hubeau.eaufrance.fr': r'/api/v2/hydrometrie/referentiel/stations',
    'itunes.apple.com': r'/lookup',
    'cran.r-project.org': r'/web/packages/[A-Za-z](?:[A-Za-z0-9]|[.](?=[A-Za-z0-9])){1,39}/DESCRIPTION',
    'www.rba.gov.au': r'/statistics/tables/csv/f11[.]1-data[.]csv',
    'crates.io': r'/api/v1/crates/[a-z][a-z0-9_-]{1,39}/[0-9]{1,4}[.][0-9]{1,4}[.][0-9]{1,4}',
    'api.deezer.com': r'/album/[1-9][0-9]{2,11}',
    'www.imf.org': r'/external/datamapper/api/v1/NGDP_RPCH/DEU',
    'publications.europa.eu': r'/resource/authority/language/[A-Z]{3}',
    'api.scb.se': r'/OV0104/v1/doris/en/ssd/START/BE/BE0101/BE0101A/BefolkManadCKM',
    'stats.bis.org': r'/api/v1/data/BIS,WS_CBPOL,1[.]0/D[.]US',
    'api.ipma.pt': r'/open-data/forecast/meteorology/cities/daily/1110600[.]json',
    'unstats.un.org': r'/SDGAPI/v1/sdg/Goal/List',
    'www.parl.ca': r'/legisinfo/en/bill/[1-9][0-9]-[1-9]/[cs]-[1-9][0-9]{0,3}/xml',
    'services.swpc.noaa.gov': r'/json/planetary_k_index_1m[.]json',
    'api.weather.gc.ca': r'/collections/citypageweather-realtime/items/on-143',
    'services.dnb.de': r'/sru/dnb',
    'www.jma.go.jp': r'/bosai/forecast/data/overview_forecast/130000[.]json',
    'data.norges-bank.no': r'/api/data/EXR/B[.]USD[.]NOK[.]SP',
    'www.legislation.gov.uk': r'/ukpga/[12][0-9]{3}/[1-9][0-9]{0,2}/introduction/data[.]xml',
    'npiregistry.cms.hhs.gov': r'/api/',
    'uselessfacts.jsph.pl': r'/api/v2/facts/random',

    'celestrak.org': r'/NORAD/elements/gp[.]php',
    'clinicaltrials.gov': r'/api/v2/studies/NCT[0-9]{8}',

    'api.wheretheiss.at': r'/v1/satellites/25544',
    'site.api.espn.com': r'/apis/site/v2/sports/soccer/eng[.]1/scoreboard',
    'api.fda.gov': r'/drug/label[.]json',
    'dailymed.nlm.nih.gov': r'/dailymed/services/v2/spls[.]json',
    'www.cbr-xml-daily.ru': r'/daily_json[.]js',

    'www.thecocktaildb.com': r'/api/json/v1/1/search[.]php',
    'rxnav.nlm.nih.gov': r'/REST/rxcui[.]json',
    'eutils.ncbi.nlm.nih.gov': r'/entrez/eutils/esummary[.]fcgi',
    'environment.data.gov.uk': r'/flood-monitoring/id/floods',
    'www.sefaria.org': r'/api/v3/texts/[A-Za-z]{2,22}[.][1-9][0-9]{0,2}[.][1-9][0-9]{0,2}',
    'bible-api.com': r'/(?:[123]%20)?[A-Za-z]+(?:%20[A-Za-z]+){0,2}%20[1-9][0-9]{0,2}%3A[1-9][0-9]{0,2}',

    'api.energy-charts.info': '/price',
    'aviationweather.gov': '/api/data/metar',
    'api.obis.org': '/v3/occurrence',
    'www.marinespecies.org': '/rest/AphiaRecordByAphiaID/[0-9]{1,8}',
    'www.itis.gov': '/ITISWebService/jsonservice/searchByScientificName',
    'api.inaturalist.org': '/v1/taxa/[0-9]{1,8}',
    'api.chess.com': '/pub/player/[a-z0-9_-]{2,25}',
    'lichess.org': '/api/user/[a-zA-Z0-9_-]{2,25}',
    'digimon-api.vercel.app': '/api/digimon/name/[a-z0-9-]{2,30}',
    'catfact.ninja': '/fact',
    'opentdb.com': '/api[.]php',
    'the-trivia-api.com': '/v2/questions',
    'www.loc.gov': '/books/',
    'api.openverse.org': '/v1/images/',
    'byabbe.se': '/on-this-day/[0-9]{1,2}/[0-9]{1,2}/events[.]json',
    'api.mangadex.org': '/manga/[0-9a-f-]{36}',
    'api-pub.bitfinex.com': '/v2/ticker/tBTCUSD',
    'api.gemini.com': '/v1/pubticker/btcusd',
    'www.bitstamp.net': '/api/v2/ticker/btcusd/',
    'api.coinlore.net': '/api/ticker/',
    'blockstream.info': '/api/blocks/tip/height',
    'hackage.haskell.org': '/package/[a-z0-9-]{2,40}/preferred',
    'hub.docker.com': '/v2/repositories/library/[a-z0-9-]{2,40}/tags/latest',
    'registry.npmjs.org': '/[a-z0-9][a-z0-9._~-]{1,59}/latest',
    'api.vam.ac.uk': '/v2/object/[A-Z0-9]{4,12}',
    'clojars.org': '/api/artifacts/[a-z0-9][a-z0-9.-]{1,39}',
    'servicodados.ibge.gov.br': '/api/v1/localidades/estados/[0-9]{1,2}',
    'api.openalex.org': '/works/W[0-9]{6,12}',
    'en.wiktionary.org': '/api/rest_v1/page/definition/[a-z][a-z-]{1,29}',
    'xkcd.com': '/info[.]0[.]json',
    'ssd-api.jpl.nasa.gov': r'/(?:sbdb|cad)[.]api',
    'www.seismicportal.eu': '/fdsnws/event/1/query',
    'api.geonet.org.nz': '/quake',
    'api.carbonintensity.org.uk': '/intensity/date/[0-9-]{10}',
    'api.tfl.gov.uk': '/Line/Mode/tube/Status',
    'statsapi.mlb.com': '/api/v1/teams/[0-9]{2,3}',
    'www.anapioficeandfire.com': '/api/characters/[0-9]{1,4}',
    'www.themealdb.com': '/api/json/v1/1/search[.]php',
    'poetrydb.org': r'/author/Emily%20Dickinson/title',
    'api.coinbase.com': '/v2/prices/BTC-USD/spot',
    'api.kraken.com': '/0/public/Ticker',
    'api.coinpaprika.com': '/v1/coins/[a-z0-9-]{2,40}',
    'api.coingecko.com': '/api/v3/simple/price',
    'mempool.space': '/api/blocks/tip/height',
    'api.gold-api.com': '/price/XAU',
    'api.alternative.me': '/fng/',
    'api.dictionaryapi.dev': '/api/v2/entries/en/[a-z-]{2,30}',
    'dog.ceo': '/api/breeds/image/random',
    'api.gleif.org': '/api/v1/lei-records/[A-Z0-9]{20}',
    'api.worldbank.org': '/v2/country/[A-Z]{3}/indicator/SP[.]POP[.]TOTL',
    'date.nager.at': '/api/v3/PublicHolidays/[0-9]{4}/[A-Z]{2}',
    'api.modrinth.com': '/v2/project/[a-z0-9-]{2,40}',
    'api.tvmaze.com': '/shows/[0-9]{1,6}',
    'api.scryfall.com': '/cards/named',
    'www.dnd5eapi.co': '/api/2014/monsters/[a-z0-9-]{2,40}',
    'musicbrainz.org': '/ws/2/artist/[0-9a-f-]{36}',
    'rickandmortyapi.com': '/api/character/[0-9]{1,4}',
    'valorant-api.com': '/v1/agents/[0-9a-f-]{36}',
    'www.freetogame.com': '/api/game',
    'proxy.golang.org': r'/[a-z0-9][a-z0-9./~_-]{4,78}/@latest',
    'formulae.brew.sh': r'/api/formula/[a-z0-9@.+-]{2,40}[.]json',
    'hex.pm': r'/api/packages/[a-z0-9_]{2,40}',
    'api.zippopotam.us': r'/us/[0-9]{5}',
    'api.postcodes.io': r'/postcodes/[A-Z0-9]{5,8}',
    'fastapi.metacpan.org': r'/v1/release/[A-Za-z][A-Za-z0-9-]{1,39}',
    'api.datamuse.com': r'/words',
    'api.duckduckgo.com': r'/',
    'www.bankofcanada.ca': r'/valet/observations/FXUSDCAD/json',
    'api.bcb.gov.br': r'/dados/serie/bcdata[.]sgs[.]11/dados/ultimos/1',
    'api.fiscaldata.treasury.gov': r'/services/api/fiscal_service/v2/accounting/od/debt_to_penny',
    'data.humdata.org': r'/api/3/action/package_show',
    'data.unesco.org': r'/api/explore/v2[.]1/catalog/datasets/ich001/records',
    'api.unhcr.org': r'/population/v1/population/',
    'repo.packagist.org': r'/p2/monolog/monolog[.]json',
    'opendata.cbs.nl': r'/ODataApi/OData/[0-9]{5}(ned|eng)/TableInfos',
    'f-droid.org': r'/api/v1/packages/org[.]fdroid[.]fdroid([.]privileged)?',
    'index.commoncrawl.org': r'/collinfo[.]json',
    'raw.githubusercontent.com': r'/unicode-org/cldr-json/48[.]2[.]0/cldr-json/cldr-localenames-full/main/(ar|en|fr)/languages[.]json',
    'projects.apache.org': r'/json/projects/commons-lang[.]json',
    'api.nbp.pl': r'/api/exchangerates/rates/a/(eur|usd|gbp)/[0-9]{4}-[0-9]{2}-[0-9]{2}/',
    'api.w3.org': r'/specifications/(WCAG22|wai-aria-1[.]2|SVG2)',
    'data.rijksmuseum.nl': r'/[1-9][0-9]{6,9}',
    'api.citybik.es': r'/v2/networks/(bixi-toronto|divvy|mobibikes)',
    'datos.gob.es': r'/apidata/catalog/dataset/[ae][0-9]{8}(-[a-z0-9]+){2,18}[.]json',
    'pxdata.stat.fi': r'/PxWeb/api/v1/en/StatFin/(synt|tjt|ntp)/',
    'data.api.abs.gov.au': r'/rest/dataflow/ABS/[A-Z][A-Z0-9_]{1,24}/latest',
    'api.nuget.org': r'/v3/registration5-gz-semver2/(newtonsoft[.]json|nunit|serilog)/[0-9]{1,4}([.][0-9]{1,4}){2}[.]json',
    'vocabularies.unesco.org': r'/sparql',
    'rubygems.org': r'/api/v2/rubygems/(rails|rake|bundler)/versions/[0-9]{1,4}([.][0-9]{1,4}){2,3}[.]json',
    'doaj.org': r'/api/search/journals/bibjson[.]eissn%3A%22[0-9]{4}-[0-9]{3}[0-9X]%22',
    'data.getty.edu': r'/vocab/aat/300[0-9]{6}',
    'api.statbank.dk': r'/v1/tableinfo/[A-Z][A-Z0-9]{1,11}',
    'gitlab.com': r'/api/v4/projects/(3472737|278964)',
    'www.iana.org': r'/assignments/media-types/text[.]csv',
    'www.ons.gov.uk': r'/economy/inflationandpriceindices/timeseries/l55o/mm23/data',
    'api.frankfurter.dev': r'/v2/rate/eur/(usd|gbp|cad)',
    'open.canada.ca': r'/data/en/api/3/action/package_show',
    'data.cityofnewyork.us': r'/api/views/[a-z0-9]{4}-[a-z0-9]{4}[.]json',
    'www.federalregister.gov': r'/api/v1/documents/[0-9]{4}-[0-9]{5}[.]json',
    'bills-api.parliament.uk': r'/api/v1/Bills/[1-9][0-9]{0,6}',
    'geo.api.gouv.fr': r'/communes/([0-9]{5}|2[AB][0-9]{3})',
    'data.education.gouv.fr': r'/api/explore/v2[.]1/catalog/datasets/fr-en-annuaire-education/records',
    'api.hal.science': r'/search/',
    'openaccess-api.clevelandart.org': r'/api/artworks/',
    'ckan.publishing.service.gov.uk': r'/api/action/package_show',
    'geogratis.gc.ca': r'/services/geoname/en/geonames/[A-Z]{5}',
    'search.maven.org': r'/solrsearch/select',
    'api.tidesandcurrents.noaa.gov': r'/mdapi/prod/webapi/stations/[0-9]{7}[.]json',
    'www.gov.uk': r'/bank-holidays[.]json',
    'api-v3.mbta.com': r'/stops/place-[a-z0-9]{2,14}',
    'data.iana.org': r'/time-zones/tzdb-2026f/zone1970[.]tab',
    'datatracker.ietf.org': r'/doc/rfc[1-9][0-9]{0,4}/doc[.]json',
    'exoplanetarchive.ipac.caltech.edu': r'/TAP/sync',
    'api.datacite.org': r'/dois/10[.]5281/zenodo[.][1-9][0-9]{0,11}',
    'api.nobelprize.org': r'/2[.]1/nobelPrizes',
    'api.bls.gov': r'/publicAPI/v1/timeseries/data/LNS14000000',
    'api.artic.edu': r'/api/v1/artworks/[1-9][0-9]{0,8}',
    'api.npmjs.org': r'/downloads/point/[0-9]{4}-[0-9]{2}-[0-9]{2}:[0-9]{4}-[0-9]{2}-[0-9]{2}/(react|vite|vitest)',
    'pypi.org': r'/pypi/(pypdf|openpyxl|fastapi|httpx)/[0-9]{1,5}[.][0-9]{1,5}[.][0-9]{1,5}/json',
    'ec.europa.eu': r'/eurostat/api/dissemination/statistics/1[.]0/data/demo_pjan',
    'api.waterdata.usgs.gov': r'/ogcapi/v1/collections/monitoring-locations/items/USGS-[0-9]{8,15}',
    'power.larc.nasa.gov': r'/api/temporal/(daily|monthly)/point',
    'api.gbif.org': r'/v1/species/match',
    'earthquake.usgs.gov': r'/earthquakes/feed/v1[.]0/summary/all_hour[.]geojson',
    'images-api.nasa.gov': r'/search',
    'collectionapi.metmuseum.org': r'/public/collection/v1/objects/[1-9][0-9]{0,8}',
    'www.wikidata.org': r'/w/rest[.]php/wikibase/v1/entities/items/Q[1-9][0-9]{0,15}/labels/(ar|en)',
    'world.openfoodfacts.org': r'/api/v2/product/([0-9]{8}|[0-9]{12,14})[.]json',
    'archive.org': r'/metadata/[A-Za-z0-9_][A-Za-z0-9_.-]{1,79}/metadata',
    'api.weather.gov': r'/stations/[A-Z0-9]{3,8}',
    'data-api.ecb.europa.eu': r'/service/data/EXR/D[.](USD|GBP|JPY|CHF)[.]EUR[.]SP00[.]A',
    'api.ror.org': r'/v2/organizations/0[0-9a-hj-km-np-tv-z]{6}[0-9]{2}',
    'members-api.parliament.uk': r'/api/Members/[1-9][0-9]{0,6}',
    'spdx.org': r'/licenses/[A-Za-z0-9][A-Za-z0-9.-]{0,47}[.]json',
    'tigerweb.geo.census.gov': r'/arcgis/rest/services/TIGERweb/State_County/MapServer/0/query',
    'api.github.com': r'/repos/(react/react|vitejs/vite|fastapi/fastapi)/releases/tags/v?[0-9]{1,5}[.][0-9]{1,5}[.][0-9]{1,5}',
}
# These public metadata endpoints accept arbitrary query parameters upstream.
# This build permits only the exact reviewed records, not general search or user text.
_FIXED_QUERY = {
    ('www.data.gouv.fr', '/api/1/datasets/collections-des-musees-de-france-base-joconde/'):{},
    ('www.e-rara.ch', '/oai/'):{'verb':'GetRecord','metadataPrefix':'oai_dc','identifier':'620571'},
    ('api.finto.fi', '/rest/v1/yso/data'):{'uri':'http://www.yso.fi/onto/yso/p2787','format':'application/ld+json'},
    ('catalogodatos.gub.uy','/api/3/action/package_show'):{'id':'intendencia-montevideo-espacios-culturales'},
    ('data.gov.ie','/api/3/action/package_show'):{'id':'dublin-city-libraries'},
    ('opendata-ajuntament.barcelona.cat','/data/api/3/action/package_show'):{'id':'dades-museus-exposicions'},
    ('data.boston.gov','/api/3/action/package_show'):{'id':'public-libraries'},
    ('ckan0.cf.opendata.inter.prod-toronto.ca','/api/3/action/package_show'):{'id':'toronto-public-library-branch-locations'},
    ('servicios.ine.es','/wstempus/js/EN/DATOS_SERIE/IPC251852'):{'tip':'AM','date':'20251201:20251201'},
}
_AGENT = 'unified-assistant/1.0 (https://example.invalid/unified-assistant)'
_LOCK = threading.Lock()
_NEXT: dict[str, float] = {}
_BUSY: set[str] = set()
_MAX_BYTES=256_000


_STATUS_BACKOFF = frozenset({401, 403, 429, 503})


class ProviderReadError(ValueError):
    """Bounded diagnostic for the local audit. No response text, headers, or input values."""

    def __init__(self, code: str, status: int | None = None):
        message = {'path_rejected': 'Provider path not permitted.', 'query_rejected': 'Provider query not permitted.', 'local_cooldown': 'Provider is busy.'}
        super().__init__(message.get(code, 'Provider response unavailable.'))
        self.code = code
        self.status = status


def _cooldown(value: str) -> int:
    """Respect bounded Retry-After seconds or HTTP dates; default to one hour."""
    value = value.strip()
    if value.isascii() and value.isdigit() and len(value) <= 7:
        return max(60, int(value))
    if 20 <= len(value) <= 64:
        try:
            retry = parsedate_to_datetime(value)
            if retry.tzinfo is not None:
                seconds = (retry - datetime.now(timezone.utc)).total_seconds()
                return max(60, int(seconds) + 1)
        except (ValueError, OverflowError, TypeError):
            pass
    return 3600


def get(url: str, params: dict, text: bool = False):
    parsed = urlsplit(url)
    host = parsed.hostname
    if parsed.scheme != 'https' or host not in _PATHS or parsed.netloc != host or parsed.query or parsed.fragment or not re.fullmatch(_PATHS[host], parsed.path):
        raise ProviderReadError('path_rejected')
    fixed=_FIXED_QUERY.get((host,parsed.path))
    if fixed is not None and (type(params) is not dict or params!=fixed):
        raise ProviderReadError('query_rejected')
    with _LOCK:
        now = time.monotonic()
        if host in _BUSY or now < _NEXT.get(host, 0):
            raise ProviderReadError('local_cooldown')
        _BUSY.add(host)
        _NEXT[host] = now + {'api.ror.org':7, 'api.github.com':65, 'api-v3.mbta.com':10, 'api.unhcr.org':10, 'api.stackexchange.com':60}.get(host,2)
    try:
        with httpx.stream('GET', url, params=params, headers={'User-Agent': _AGENT, 'Accept': 'text/csv, application/vnd.sdmx.data+csv, */*' if text else ('application/vnd.sdmx.structure+json' if host == 'data.api.abs.gov.au' else 'application/json')}, timeout=6, follow_redirects=False) as response:
            if response.status_code in _STATUS_BACKOFF:
                seconds = _cooldown(response.headers.get('Retry-After', ''))
                with _LOCK:
                    _NEXT[host] = time.monotonic() + seconds
                raise ProviderReadError('http_status', response.status_code)
            response.raise_for_status()
            raw=bytearray()
            for chunk in response.iter_bytes():
                raw.extend(chunk)
                if len(raw)>_MAX_BYTES or time.monotonic()-now>9:
                    raise ProviderReadError('response_bounds')
            if text:
                return raw.decode()
            data = json.loads(raw)
            if host == 'api.stackexchange.com' and isinstance(data, dict):
                backoff = data.get('backoff')
                if type(backoff) is int and backoff > 0:
                    with _LOCK:
                        # A server-requested wait may extend the documented one-minute interval.
                        deadline = time.monotonic() + backoff if backoff <= 86400 * 365 else float('inf')
                        _NEXT[host] = max(_NEXT[host], deadline)
            return data
    except ProviderReadError:
        raise
    except httpx.HTTPStatusError as exc:
        raise ProviderReadError('http_status', exc.response.status_code) from None
    except httpx.HTTPError:
        raise ProviderReadError('transport') from None
    except ValueError:
        raise ProviderReadError('payload_decode') from None
    finally:
        with _LOCK:
            _BUSY.remove(host)
