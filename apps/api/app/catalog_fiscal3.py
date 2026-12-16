"""Three exact official fiscal references; no trading or execution."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import re

from app import public_provider_http
from app.verified_source_reply import ProviderStatus

CANADA = 'https://www.bankofcanada.ca/valet/observations/FXUSDCAD/json'
BRAZIL = 'https://api.bcb.gov.br/dados/serie/bcdata.sgs.11/dados/ultimos/1'
TREASURY = 'https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v2/accounting/od/debt_to_penny'
_COMMANDS = {
    'boc-usd-cad': ('bank of canada usd cad', 'سعر بنك كندا للدولار'),
    'bcb-selic-daily': ('brazil daily selic', 'فائدة سيليك اليومية'),
    'us-treasury-debt': ('us treasury total debt', 'إجمالي دين الخزينة الأميركية'),
}


def _value(value: object, low: str, high: str) -> Decimal:
    if not isinstance(value, str) or not re.fullmatch(r'[0-9]{1,16}(?:[.][0-9]{1,12})?', value):
        raise ValueError('Unexpected number')
    n = Decimal(value)
    if not Decimal(low) <= n <= Decimal(high):
        raise ValueError('Number out of bounds')
    return n


def _fresh_iso(s: object) -> date:
    if not isinstance(s, str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', s):
        raise ValueError('Invalid observation date')
    d = date.fromisoformat(s)
    today = datetime.now(timezone.utc).date()
    if not today - timedelta(days=15) <= d <= today:
        raise ValueError('Unexpected observation date')
    return d


def _one(rows: object) -> dict:
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        raise ValueError('Expected a single row')
    return rows[0]


def _read(slug: str, ar: bool) -> tuple[str, str]:
    if slug == 'boc-usd-cad':
        payload = public_provider_http.get(CANADA, {'recent': '1'})
        row = _one(payload['observations'])
        d, val = _fresh_iso(row['d']), _value(row['FXUSDCAD']['v'], '0.5', '5')
        summary = f'سعر بنك كندا المرجعي في {d}: الدولار الأميركي = {val:f} دولار كندي.' if ar else f'Bank of Canada reference rate for {d}: 1 USD = {val:f} CAD.'
        return summary, CANADA + '?recent=1'
    if slug == 'bcb-selic-daily':
        row = _one(public_provider_http.get(BRAZIL, {'formato': 'json'}))
        raw = row['data']
        if not isinstance(raw, str) or not re.fullmatch(r'[0-9]{2}/[0-9]{2}/[0-9]{4}', raw):
            raise ValueError('Invalid observation date')
        d = _fresh_iso(datetime.strptime(raw, '%d/%m/%Y').date().isoformat())
        val = _value(row['valor'], '0', '2')
        summary = f'فائدة سيليك في {d}: {val:f}% لليوم، مو للسنة.' if ar else f'Brazil Selic for {d}: {val:f}% per day, not annualized.'
        return summary, BRAZIL + '?formato=json'
    payload = public_provider_http.get(TREASURY, {'page[size]': '1', 'sort': '-record_date'})
    row = _one(payload['data'])
    d = _fresh_iso(row['record_date'])
    total = _value(row['tot_pub_debt_out_amt'], '1000000000000', '300000000000000')
    held = _value(row['debt_held_public_amt'], '0', str(total))
    internal = _value(row['intragov_hold_amt'], '0', str(total))
    if held + internal != total:
        raise ValueError('Inconsistent total')
    summary = f'إجمالي دين الخزينة الأميركية في {d}: {total:,.2f} دولار، ويشمل الدين بين الجهات الحكومية.' if ar else f'U.S. Treasury total outstanding debt on {d}: ${total:,.2f}, including intragovernmental holdings.'
    return summary, TREASURY + '?page%5Bsize%5D=1&sort=-record_date'


def _route(slug: str, text: str) -> str | None:
    if len(text) > 90:
        return None
    phrase = ' '.join(text.strip().rstrip('?؟').lower().split())
    en, arabic = _COMMANDS[slug]
    if phrase not in (en, arabic):
        return None
    try:
        summary, link = _read(slug, phrase == arabic)
    except (ValueError, TypeError, KeyError):
        return ProviderStatus('ما قدرت أتأكد من المرجع الرسمي هلّق.' if phrase == arabic else 'The official observation could not be verified.')
    return f'{summary}\n{link}'


def bank_of_canada(text):
    return _route('boc-usd-cad', text)


def brazil_selic(text):
    return _route('bcb-selic-daily', text)


def treasury_debt(text):
    return _route('us-treasury-debt', text)


ROUTES = (
    ('boc-usd-cad', bank_of_canada, 'Bank of Canada'),
    ('bcb-selic-daily', brazil_selic, 'Banco Central do Brasil'),
    ('us-treasury-debt', treasury_debt, 'U.S. Treasury Fiscal Data'),
)
