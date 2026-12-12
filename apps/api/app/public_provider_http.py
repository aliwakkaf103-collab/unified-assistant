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
_AGENT = 'unified-assistant/1.0 (https://github.com/aliwakkaf103-collab/unified-assistant)'
_LOCK = threading.Lock()
_NEXT: dict[str, float] = {}
_BUSY: set[str] = set()
_MAX_BYTES=256_000


_STATUS_BACKOFF = frozenset({401, 403, 429, 503})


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
        raise ValueError('Provider path not permitted.')
    with _LOCK:
        now = time.monotonic()
        if host in _BUSY or now < _NEXT.get(host, 0):
            raise ValueError('Provider is busy.')
        _BUSY.add(host)
        _NEXT[host] = now + {'api.ror.org':7, 'api.github.com':65, 'api-v3.mbta.com':10, 'api.unhcr.org':10}.get(host,2)
    try:
        with httpx.stream('GET', url, params=params, headers={'User-Agent': _AGENT, 'Accept': 'text/csv, application/vnd.sdmx.data+csv, */*' if text else ('application/vnd.sdmx.structure+json' if host == 'data.api.abs.gov.au' else 'application/json')}, timeout=6, follow_redirects=False) as response:
            if response.status_code in _STATUS_BACKOFF:
                seconds = _cooldown(response.headers.get('Retry-After', ''))
                with _LOCK:
                    _NEXT[host] = time.monotonic() + seconds
                raise ValueError('Provider temporarily unavailable.')
            response.raise_for_status()
            raw=bytearray()
            for chunk in response.iter_bytes():
                raw.extend(chunk)
                if len(raw)>_MAX_BYTES or time.monotonic()-now>9:
                    raise ValueError('Provider response was too large or slow.')
            return raw.decode() if text else json.loads(raw)
    except (httpx.HTTPError, ValueError) as exc:
        raise ValueError('Provider response unavailable.') from exc
    finally:
        with _LOCK:
            _BUSY.remove(host)
