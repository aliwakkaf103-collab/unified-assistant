"""Historical NASA POWER gridded air temperature for named public locations."""
from __future__ import annotations

import math
import re
from datetime import date
from functools import lru_cache

from app import public_provider_http

_COMMAND = re.compile(r'^(?P<verb>crop climate|مناخ زراعي)\s*:\s*(?P<city>damascus|homs|دمشق|حمص) (?P<day>[0-9]{4}-[0-9]{2}-[0-9]{2})$', re.I)
_PLACES = {'damascus': ('Damascus', 'دمشق', 36.3, 33.5), 'homs': ('Homs', 'حمص', 36.7, 34.7)}
_ALIASES = {'دمشق':'damascus','حمص':'homs'}
_BASE = 'https://power.larc.nasa.gov/api/temporal/daily/point'
_DOCS = 'https://power.larc.nasa.gov/docs/services/api/temporal/daily/'


@lru_cache(maxsize=100)
def _temperature(lon: float, lat: float, stamp: str) -> float:
    d = public_provider_http.get(_BASE, {'parameters':'T2M','community':'AG','longitude':lon,'latitude':lat,'start':stamp,'end':stamp,'format':'JSON','time-standard':'LST'})
    try:
        point = d['geometry']['coordinates']
        if not isinstance(point,list) or len(point)<2 or abs(float(point[0])-lon)>.01 or abs(float(point[1])-lat)>.01:
            raise ValueError
        value = d['properties']['parameter']['T2M'][stamp]
        unit = d['parameters']['T2M']['units']
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        raise ValueError('Unverified row') from exc
    if type(value) not in (int,float) or not math.isfinite(value) or not -70 <= value <= 70 or unit not in ('C','°C'):
        raise ValueError('Unverified temperature')
    return value


def lookup(text: str) -> str | None:
    if len(text)>70 or not (m := _COMMAND.fullmatch(text.strip())):
        return None
    ar, raw, stamp = m['verb']=='مناخ زراعي',m['city'].lower(),m['day']
    en, arabic, lon, lat = _PLACES[_ALIASES.get(raw,raw)]
    unavailable='ما قدرت أتأكد من قيمة NASA POWER لهالتاريخ.' if ar else 'NASA POWER data could not be verified for that exact date.'
    try:
        day=date.fromisoformat(stamp)
        if not date(1981,1,1)<=day<date.today():
            return unavailable
        value=_temperature(lon,lat,day.strftime('%Y%m%d'))
    except ValueError:
        return unavailable
    note='متوسط حرارة هواء يومي من NASA POWER، تقدير لشبكة مناخية مو قياس بمحطة أو توقع.' if ar else 'NASA POWER daily average air temperature, gridded estimate, not a station reading or forecast.'
    return f'{arabic if ar else en} | {stamp} | {value:g} °C\n{note}\n{_DOCS}'
