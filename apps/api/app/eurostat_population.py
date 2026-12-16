"""Exact-year Eurostat January 1 population for selected EU country codes."""
from __future__ import annotations

import re
from datetime import date

from app import public_provider_http

_CMD = re.compile(r'^(?P<verb>eurostat population|تعداد يوروستات)\s*:\s*(?P<geo>DE|FR|IT|ES) (?P<year>[0-9]{4})$', re.I)
_API='https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/demo_pjan'
_SOURCE='https://ec.europa.eu/eurostat/databrowser/view/demo_pjan/default/table?lang=en'
_COUNTRIES={'DE':('Germany','ألمانيا'),'FR':('France','فرنسا'),'IT':('Italy','إيطاليا'),'ES':('Spain','إسبانيا')}


def lookup(text: str) -> str | None:
    if len(text)>60 or not (m := _CMD.fullmatch(text.strip())):
        return None
    ar, geo, year = m['verb']=='تعداد يوروستات',m['geo'].upper(),m['year']
    failed='ما قدرت أتأكد من رقم يوروستات لهالسنة.' if ar else 'Eurostat could not verify a population figure for that year.'
    if not 1990<=int(year)<=date.today().year:
        return failed
    try:
        data=public_provider_http.get(_API,{'lang':'EN','sex':'T','age':'TOTAL','unit':'NR','geo':geo,'time':year})
        if data.get('class')!='dataset' or data.get('source')!='ESTAT' or any(i!=1 for i in data['size']):
            return failed
        for key, expected in {'geo':geo,'time':year,'sex':'T','age':'TOTAL','unit':'NR'}.items():
            if data['dimension'][key]['category']['index'] != {expected:0}:
                return failed
        value=data['value']['0']
    except (AttributeError, KeyError, TypeError, ValueError):
        return failed
    if type(value) is not int or value<=0:
        return failed
    country=_COUNTRIES[geo][int(ar)]
    label='عدد السكان في 1 كانون الثاني' if ar else 'Population on 1 January'
    return f'{country} | {label} {year}: {value:,}\n{_SOURCE}\nEurostat'
