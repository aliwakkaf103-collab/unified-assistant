"""Historical monthly average daily irradiance from the NASA POWER grid."""
from __future__ import annotations

import math
import re
from datetime import date
from functools import lru_cache

from app import public_provider_http

_API = 'https://power.larc.nasa.gov/api/temporal/monthly/point'
_INFO = 'https://power.larc.nasa.gov/docs/services/api/temporal/monthly/'
_REF = 'https://power.larc.nasa.gov/docs/referencing/'
_PARAMETER = 'ALLSKY_SFC_SW_DWN'
_CITIES = {'damascus':('Damascus','دمشق',36.3,33.5), 'homs':('Homs','حمص',36.7,34.7)}
_LABELS = {'دمشق':'damascus','حمص':'homs'}
_CMD = re.compile(r'^(?P<verb>solar history|شمس تاريخية)\s*:\s*(?P<city>damascus|homs|دمشق|حمص) (?P<stamp>[0-9]{4}-[0-9]{2})$', re.I | re.ASCII)


@lru_cache(maxsize=64)
def _table(city: str, year: int) -> dict[str, float | int]:
    _, _, lon, lat = _CITIES[city]
    payload = public_provider_http.get(_API, {'parameters':_PARAMETER,'community':'RE','longitude':lon,'latitude':lat,
                                            'start':year,'end':year,'format':'JSON'})
    try:
        point = payload['geometry']['coordinates']
        if (not isinstance(point,list) or len(point)<2 or any(type(n) not in (float,int) or not math.isfinite(n) for n in point[:2])
                or abs(point[0]-lon)>.01 or abs(point[1]-lat)>.01):
            raise ValueError('NASA grid coordinate mismatch.')
        unit = payload['parameters'][_PARAMETER]['units']
        values = payload['properties']['parameter'][_PARAMETER]
    except (TypeError,KeyError,IndexError) as exc:
        raise ValueError('NASA solar metadata invalid.') from exc
    if unit != 'kW-hr/m^2/day' or not isinstance(values,dict) or not 1 <= len(values) <= 13:
        raise ValueError('NASA monthly solar series unavailable.')
    return {key:value for key,value in values.items() if type(value) in (float,int) and math.isfinite(value) and 0 <= value <= 15}


def lookup(text: str) -> str | None:
    if len(text)>65 or not (m:=_CMD.fullmatch(text.strip())):
        return None
    raw,stamp,ar=m['city'].lower(),m['stamp'],m['verb']=='شمس تاريخية'
    key=_LABELS.get(raw,raw)
    unavailable='ما قدرت أتأكد من قيمة الإشعاع الشمسي لهالشهر.' if ar else 'The NASA POWER irradiation value could not be verified for that month.'
    try:
        month=date.fromisoformat(stamp+'-01')
        if not 1984 <= month.year < date.today().year:
            return unavailable
        value=_table(key,month.year).get(stamp.replace('-',''))
        if value is None:
            return unavailable
    except ValueError:
        return unavailable
    en,arabic,_,_=_CITIES[key]
    note=('متوسط يومي شهري للطاقة الشمسية الساقطة على سطح أفقي، تقدير شبكي من NASA POWER، مو إنتاج ألواح ولا توقع.' if ar else
          'NASA POWER monthly average daily solar irradiation on a horizontal surface. Gridded estimate, not panel output or a forecast.')
    return f'{arabic if ar else en} | {stamp} | {value:g} kWh/m²/day\n{note}\n{_INFO}\n{_REF}'
