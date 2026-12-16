"""Reviewed public reference restorations, wave 12."""
from __future__ import annotations
import re
from datetime import date
from urllib.parse import urlsplit
from app import public_provider_http
from app.catalog_common import clean, fail, need, num, price

def cat_fact(text: str) -> str | None:
    if not re.fullmatch(r'(cat fact|معلومة عن القطط)[؟?]?', text.strip(), re.I):
        return None
    ar = 'القطط' in text
    try:
        row = public_provider_http.get('https://catfact.ninja/fact', {})
        need(isinstance(row, dict))
        fact = clean(row.get('fact'), 300)
        need(bool(fact) and type(row.get('length')) is int)
    except (ValueError, TypeError, AttributeError, KeyError):
        return fail(ar, 'ما قدرت أجيب معلومة القطط هلّق.', 'A verified cat fact is unavailable right now.')
    return f'{fact}\nhttps://catfact.ninja/\n' + ('المصدر: Cat Fact API، للتسلية.' if ar else 'Source: Cat Fact API, for fun.')


def quiz_question(text: str) -> str | None:
    if not re.fullmatch(r'(quiz question|سؤال مسابقة)[؟?]?', text.strip(), re.I):
        return None
    ar = 'مسابقة' in text
    try:
        row = public_provider_http.get('https://opentdb.com/api.php', {'amount': 1, 'difficulty': 'easy', 'type': 'multiple'})
        need(isinstance(row, dict) and row.get('response_code') == 0 and isinstance(row.get('results'), list) and len(row['results']) == 1)
        item = row['results'][0]
        question = clean(item.get('question'), 240)
        answer = clean(item.get('correct_answer'), 80)
        wrong = item.get('incorrect_answers')
        need(bool(question) and bool(answer) and isinstance(wrong, list) and len(wrong) == 3)
    except (ValueError, TypeError, AttributeError, KeyError, IndexError):
        return fail(ar, 'ما قدرت أجيب سؤال مسابقة هلّق.', 'A quiz question is unavailable right now.')
    q = 'السؤال' if ar else 'Question'
    a = 'الجواب' if ar else 'Answer'
    return f'{q}: {question}\n{a}: {answer}\nhttps://opentdb.com/\n' + ('المصدر: Open Trivia Database.' if ar else 'Source: Open Trivia Database.')


def trivia_question(text: str) -> str | None:
    if not re.fullmatch(r'(trivia question|سؤال ثقافة عامة)[؟?]?', text.strip(), re.I):
        return None
    ar = 'ثقافة' in text
    try:
        rows = public_provider_http.get('https://the-trivia-api.com/v2/questions', {'limit': 1, 'difficulties': 'easy'})
        need(isinstance(rows, list) and len(rows) == 1 and isinstance(rows[0], dict))
        item = rows[0]
        question = clean((item.get('question') or {}).get('text'), 240) if isinstance(item.get('question'), dict) else ''
        answer = clean(item.get('correctAnswer'), 80)
        need(bool(question) and bool(answer))
    except (ValueError, TypeError, AttributeError, KeyError, IndexError):
        return fail(ar, 'ما قدرت أجيب سؤال ثقافة هلّق.', 'A trivia question is unavailable right now.')
    q = 'السؤال' if ar else 'Question'
    a = 'الجواب' if ar else 'Answer'
    return f'{q}: {question}\n{a}: {answer}\nhttps://the-trivia-api.com/\n' + ('المصدر: The Trivia API.' if ar else 'Source: The Trivia API.')


def loc_book(text: str) -> str | None:
    m = re.fullmatch(r"(loc book|كتاب مكتبة الكونغرس)\s*:\s*([A-Za-z0-9][A-Za-z0-9 .'-]{2,60})", text.strip(), re.I)
    if not m:
        return None
    ar, query = 'كتاب' in m[1], m[2].strip()
    try:
        row = public_provider_http.get('https://www.loc.gov/books/', {'fo': 'json', 'c': 1, 'q': query})
        need(isinstance(row, dict) and isinstance(row.get('results'), list) and row['results'])
        first = row['results'][0]
        title = clean(first.get('title'), 140)
        need(bool(title) and isinstance(first.get('id'), str) and re.fullmatch(r'https?://www[.]loc[.]gov/item/[A-Za-z0-9-]{3,40}/', first['id']))
        link = 'https://' + first['id'].split('://',1)[1]
    except (ValueError, TypeError, AttributeError, KeyError, IndexError):
        return fail(ar, 'ما لقيت نتيجة موثّقة بمكتبة الكونغرس.', 'No verified Library of Congress result.')
    line = (f'أول نتيجة: {title}' if ar else f'First result: {title}')
    return f'{line}\n{link}\n' + ('المصدر: مكتبة الكونغرس.' if ar else 'Source: the Library of Congress.')


def openverse_image(text: str) -> str | None:
    m = re.fullmatch(r"(openverse image|صورة حرة)\s*:\s*([A-Za-z][A-Za-z0-9 -]{2,50})", text.strip(), re.I)
    if not m:
        return None
    ar, query = 'صورة' in m[1], m[2].strip()
    try:
        row = public_provider_http.get('https://api.openverse.org/v1/images/', {'q': query, 'page_size': 1})
        need(isinstance(row, dict) and type(row.get('result_count')) is int)
        results = row.get('results')
        need(isinstance(results, list) and results and isinstance(results[0], dict))
        title = clean(results[0].get('title'), 120)
        link = results[0].get('foreign_landing_url')
        license_id = clean(results[0].get('license'), 20)
        need(isinstance(link, str) and len(link) < 300 and all(c.isprintable() and not c.isspace() for c in link))
        parsed = urlsplit(link)
        need(parsed.scheme == 'https' and parsed.hostname in {'www.flickr.com', 'flickr.com', 'commons.wikimedia.org'} and parsed.username is None and parsed.password is None and parsed.port in {None,443})
        need(license_id in {'cc0','pdm','by','by-sa','by-nc','by-nc-sa','by-nd','by-nc-nd'})
    except (ValueError, TypeError, AttributeError, KeyError, IndexError):
        return fail(ar, 'ما لقيت صورة حرة موثّقة.', 'No verified openly-licensed image found.')
    line = (f'أول نتيجة حرة لـ "{query}"' + (f': {title}' if title else '') + (f' (رخصة {license_id})' if license_id else '') if ar else
            f'First openly-licensed result for "{query}"' + (f': {title}' if title else '') + (f' ({license_id})' if license_id else ''))
    return f'{line}\n{link}\n' + ('المصدر: Openverse. تحقق من شروط الرخصة قبل الاستخدام.' if ar else 'Source: Openverse. Check the license terms before reuse.')


def on_this_day(text: str) -> str | None:
    m = re.fullmatch(r'(on this day|بهاد اليوم بالتاريخ|بهذا اليوم بالتاريخ)(?:\s*:?\s*([0-9]{1,2})/([0-9]{1,2}))?[؟?]?', text.strip(), re.I)
    if not m:
        return None
    ar = 'بالتاريخ' in text
    from datetime import datetime
    from zoneinfo import ZoneInfo
    now = datetime.now(ZoneInfo('Asia/Damascus'))
    month = int(m[2]) if m[2] else now.month
    day = int(m[3]) if m[3] else now.day
    try:
        date(2000, month, day)
        row = public_provider_http.get(f'https://byabbe.se/on-this-day/{month}/{day}/events.json', {})
        need(isinstance(row, dict) and isinstance(row.get('events'), list) and row['events'])
        events = row['events'][:2]
        shown = []
        for e in events:
            need(isinstance(e, dict) and isinstance(e.get('year'), str) and e['year'].isdigit())
            desc = clean(e.get('description'), 140)
            need(bool(desc))
            shown.append(f"{e['year']}: {desc}")
    except (ValueError, TypeError, AttributeError, KeyError, IndexError):
        return fail(ar, 'ما قدرت أجيب أحداث هاد اليوم هلّق.', "This day's events are unavailable right now.")
    head = (f'بهاد اليوم {day}/{month} بالتاريخ:' if ar else f'On {month}/{day} in history:')
    return head + '\n' + '\n'.join(shown) + '\nhttps://byabbe.se/on-this-day/\n' + ('المصدر: on-this-day (مستند لويكيبيديا).' if ar else 'Source: on-this-day (Wikipedia-derived).')


def mangadex_manga(text: str) -> str | None:
    m = re.fullmatch(r'(manga|مانجا)\s*:\s*([0-9a-f-]{36})', text.strip(), re.I)
    if not m:
        return None
    ar, ident = 'مانجا' in m[1], m[2].lower()
    try:
        row = public_provider_http.get(f'https://api.mangadex.org/manga/{ident}', {})
        need(isinstance(row, dict) and row.get('result') == 'ok' and isinstance(row.get('data'), dict))
        data = row['data']
        need(data.get('id') == ident and isinstance(data.get('attributes'), dict))
        titles = data['attributes'].get('title')
        need(isinstance(titles, dict) and titles)
        title = clean(next(iter(titles.values())), 120)
        status = clean(data['attributes'].get('status'), 15)
        need(bool(title))
    except (ValueError, TypeError, AttributeError, KeyError):
        return fail(ar, 'ما قدرت أتأكد من هالمانجا على MangaDex.', 'That manga could not be verified on MangaDex.')
    line = (f'{title}: الحالة {status}' if ar else f'{title}: status {status}')
    return f'{line}\nhttps://mangadex.org/title/{ident}\n' + ('المصدر: MangaDex.' if ar else 'Source: MangaDex.')


def bitfinex_ticker(text: str) -> str | None:
    if not re.fullmatch(r'(bitfinex btc|سعر بيتكوين بيتفينكس)[؟?]?', text.strip(), re.I):
        return None
    ar = 'بيتكوين' in text
    try:
        row = public_provider_http.get('https://api-pub.bitfinex.com/v2/ticker/tBTCUSD', {})
        need(isinstance(row, list) and len(row) >= 7 and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in row[:7]))
        last = row[6]
        need(0 < last < 10_000_000)
    except (ValueError, TypeError, AttributeError, KeyError):
        return fail(ar, 'ما قدرت أتأكد من سعر بيتفينكس هلّق.', 'The Bitfinex BTC price could not be verified.')
    line = (f'آخر تداول على Bitfinex: {last:,.0f} دولار' if ar else f'Bitfinex last trade: ${last:,.0f}')
    return f'{line}\nhttps://trading.bitfinex.com/\n' + ('سعر لحظي تقريبي، مو نصيحة مالية.' if ar else 'Approximate quote, not financial advice.')


def gemini_ticker(text: str) -> str | None:
    if not re.fullmatch(r'(gemini btc|سعر بيتكوين جيميناي)[؟?]?', text.strip(), re.I):
        return None
    ar = 'بيتكوين' in text
    try:
        row = public_provider_http.get('https://api.gemini.com/v1/pubticker/btcusd', {})
        need(isinstance(row, dict))
        last = price(row.get('last'), 0.01, 10_000_000)
    except (ValueError, TypeError, AttributeError, KeyError):
        return fail(ar, 'ما قدرت أتأكد من سعر جيميناي هلّق.', 'The Gemini BTC price could not be verified.')
    line = (f'آخر تداول على Gemini: {last} دولار' if ar else f'Gemini last trade: ${last}')
    return f'{line}\nhttps://www.gemini.com/prices/bitcoin\n' + ('سعر لحظي تقريبي، مو نصيحة مالية.' if ar else 'Approximate quote, not financial advice.')


def bitstamp_ticker(text: str) -> str | None:
    if not re.fullmatch(r'(bitstamp btc|سعر بيتكوين بيتستامب)[؟?]?', text.strip(), re.I):
        return None
    ar = 'بيتكوين' in text
    try:
        row = public_provider_http.get('https://www.bitstamp.net/api/v2/ticker/btcusd/', {})
        need(isinstance(row, dict))
        last = price(row.get('last'), 0.01, 10_000_000)
    except (ValueError, TypeError, AttributeError, KeyError):
        return fail(ar, 'ما قدرت أتأكد من سعر بيتستامب هلّق.', 'The Bitstamp BTC price could not be verified.')
    line = (f'آخر تداول على Bitstamp: {last} دولار' if ar else f'Bitstamp last trade: ${last}')
    return f'{line}\nhttps://www.bitstamp.net/\n' + ('سعر لحظي تقريبي، مو نصيحة مالية.' if ar else 'Approximate quote, not financial advice.')


def coinlore_coin(text: str) -> str | None:
    m = re.fullmatch(r'(coinlore|عملة رقمية)\s*:\s*([0-9]{1,5})', text.strip(), re.I)
    if not m:
        return None
    ar, ident = 'عملة' in m[1], m[2]
    try:
        rows = public_provider_http.get('https://api.coinlore.net/api/ticker/', {'id': ident})
        need(isinstance(rows, list) and len(rows) == 1 and isinstance(rows[0], dict))
        row = rows[0]
        need(row.get('id') == ident and isinstance(row.get('name'), str))
        name = clean(row['name'], 40)
        usd = price(row.get('price_usd'), 0.0000000001, 1e10)
        need(bool(name))
    except (ValueError, TypeError, AttributeError, KeyError, IndexError):
        return fail(ar, 'ما قدرت أتأكد من هالعملة على Coinlore.', 'That coin could not be verified on Coinlore.')
    line = (f'{name}: {usd} دولار (Coinlore)' if ar else f'{name}: ${usd} (Coinlore)')
    return f'{line}\nhttps://www.coinlore.com/\n' + ('سعر تقريبي، مو نصيحة مالية.' if ar else 'Approximate quote, not financial advice.')


def blockstream_height(text: str) -> str | None:
    if not re.fullmatch(r'(blockstream height|ارتفاع الكتلة بلوكستريم)[؟?]?', text.strip(), re.I):
        return None
    ar = 'ارتفاع' in text
    try:
        height = public_provider_http.get('https://blockstream.info/api/blocks/tip/height', {})
        need(type(height) is int and 700_000 <= height <= 2_000_000)
    except (ValueError, TypeError, AttributeError, KeyError):
        return fail(ar, 'ما قدرت أتأكد من ارتفاع الكتلة هلّق.', 'The block height could not be verified right now.')
    line = (f'آخر كتلة (Blockstream): {height:,}' if ar else f'Latest block (Blockstream): {height:,}')
    return f'{line}\nhttps://blockstream.info/\n' + ('المصدر: Blockstream Explorer.' if ar else 'Source: Blockstream Explorer.')


ROUTES = (
    ('cat-fact', cat_fact, 'Cat Fact API'),
    ('trivia-question', quiz_question, 'Open Trivia Database'),
    ('trivia-api-question', trivia_question, 'The Trivia API'),
    ('loc-book', loc_book, 'Library of Congress'),
    ('openverse-image', openverse_image, 'Openverse'),
    ('on-this-day', on_this_day, 'On This Day'),
    ('mangadex-manga', mangadex_manga, 'MangaDex'),
    ('bitfinex-ticker', bitfinex_ticker, 'Bitfinex'),
    ('gemini-ticker', gemini_ticker, 'Gemini'),
    ('bitstamp-ticker', bitstamp_ticker, 'Bitstamp'),
    ('coinlore-coin', coinlore_coin, 'Coinlore'),
    ('blockstream-height', blockstream_height, 'Blockstream'),
)
