"""Exact historical ECB EUR reference rate, not a quote or trading signal."""
from __future__ import annotations

import csv
import io
import re
from datetime import date
from decimal import Decimal, InvalidOperation

from app import public_provider_http

_COMMAND = re.compile(r'^(?P<verb>ecb rate|سعر مرجعي أوروبي)\s*:\s*(?P<currency>USD|GBP|JPY|CHF) (?P<date>[0-9]{4}-[0-9]{2}-[0-9]{2})$', re.I)
_BASE='https://data-api.ecb.europa.eu/service/data/EXR/'


def lookup(text: str) -> str | None:
    if len(text) > 75 or not (m := _COMMAND.fullmatch(text.strip())):
        return None
    ar, cur, stamp = m['verb'] == 'سعر مرجعي أوروبي', m['currency'].upper(), m['date']
    unavailable = 'ما تأكّدت من سعر مرجعي منشور لهالتاريخ.' if ar else 'No ECB reference rate was verified for that exact date.'
    try:
        day = date.fromisoformat(stamp)
        if not date(1999, 1, 1) <= day <= date.today():
            return unavailable
        series = f'D.{cur}.EUR.SP00.A'
        payload = public_provider_http.get(_BASE + series, {'format':'csvdata','startPeriod':stamp,'endPeriod':stamp}, text=True)
        if not isinstance(payload,str):
            return unavailable
        match = next((x for x in csv.DictReader(io.StringIO(payload)) if x.get('KEY') == 'EXR.' + series and x.get('TIME_PERIOD') == stamp), None)
        if not match:
            return unavailable
        value = Decimal(match.get('OBS_VALUE',''))
        if not value.is_finite() or value <= 0 or value > 1_000_000:
            return unavailable
    except (ValueError, InvalidOperation, csv.Error):
        return unavailable
    note = 'المصدر: البنك المركزي الأوروبي، سعر مرجعي تاريخي مو سعر شراء أو بيع.' if ar else 'Source: European Central Bank, historical reference rate, not a buy or sell quote.'
    return f'{stamp}: 1 EUR = {value} {cur}\nhttps://data.ecb.europa.eu/data/datasets/EXR/EXR.{series}\n{note}'
