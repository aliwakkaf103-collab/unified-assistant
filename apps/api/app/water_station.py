"""Public USGS hydrology station catalog: names only, never water conditions."""
from __future__ import annotations

import re

from app import public_provider_http
from app.verified_source_reply import safe_provider_label

_CMD = re.compile(r'^(?P<verb>usgs water station|محطة مياه أميركية)\s*:\s*(?P<site>[0-9]{8,15})$', re.I)
_BASE='https://api.waterdata.usgs.gov/ogcapi/v1/collections/monitoring-locations/items/'


def lookup(text: str) -> str | None:
    if len(text)>65 or not (m := _CMD.fullmatch(text.strip())):
        return None
    ar, site = m['verb']=='محطة مياه أميركية', m['site']
    unavailable = 'ما قدرت أتأكد من سجل محطة المياه.' if ar else 'The USGS water station record could not be verified.'
    url = _BASE+'USGS-'+site
    try:
        data=public_provider_http.get(url,{'f':'json'})
    except ValueError:
        return unavailable
    row=data.get('properties') if isinstance(data,dict) and data.get('type')=='Feature' else None
    if not isinstance(row,dict) or row.get('monitoring_location_number')!=site or row.get('agency_code')!='USGS' or not isinstance(row.get('monitoring_location_name'),str):
        return unavailable
    name=safe_provider_label(row['monitoring_location_name'],150)
    if not name:
        return unavailable
    note='المصدر: USGS Water Data. سجل المحطة فقط، مو حالة المياه أو سلامتها.' if ar else 'Source: USGS Water Data. Station record only, not water conditions or safety.'
    return f'{name} ({site})\n{url}\n{note}'
