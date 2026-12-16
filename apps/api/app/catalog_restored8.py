"""Restored public reference adapters, independently rechecked on this build."""
from __future__ import annotations

import re
from datetime import date
from urllib.parse import urlencode

from app import public_provider_http
from app.catalog_common import clean, fail, need, num, price

def coinbase_spot(text: str) -> str | None:
    if not re.fullmatch(r'(btc price|سعر البيتكوين|سعر بيتكوين)[؟?]?', text.strip(), re.I):
        return None
    ar = not text.strip().lower().startswith('btc')
    try:
        row = public_provider_http.get('https://api.coinbase.com/v2/prices/BTC-USD/spot', {})
        need(isinstance(row, dict) and isinstance(row.get('data'), dict))
        data = row['data']
        need(data.get('base') == 'BTC' and data.get('currency') == 'USD')
        amount = price(data.get('amount'))
    except (ValueError, TypeError, AttributeError, KeyError):
        return fail(ar, 'ما قدرت أتأكد من سعر البيتكوين من Coinbase هلّق.', 'The Coinbase BTC spot price could not be verified right now.')
    line = (f'سعر بيتكوين الفوري: {amount} دولار (Coinbase)' if ar else f'Bitcoin spot: ${amount} (Coinbase)')
    return f'{line}\nhttps://www.coinbase.com/price/bitcoin\n' + ('سعر لحظي تقريبي، مو نصيحة مالية.' if ar else 'Approximate spot quote, not financial advice.')


def kraken_ticker(text: str) -> str | None:
    if not re.fullmatch(r'(kraken btc price|سعر بيتكوين كراكن)[؟?]?', text.strip(), re.I):
        return None
    ar = 'كراكن' in text
    try:
        row = public_provider_http.get('https://api.kraken.com/0/public/Ticker', {'pair': 'XBTUSD'})
        need(isinstance(row, dict) and row.get('error') == [] and isinstance(row.get('result'), dict) and len(row['result']) == 1)
        ticker = row['result'].get('XXBTZUSD')
        need(isinstance(ticker, dict) and isinstance(ticker.get('c'), list) and len(ticker['c']) >= 1)
        last = price(ticker['c'][0])
    except (ValueError, TypeError, AttributeError, KeyError, StopIteration):
        return fail(ar, 'ما قدرت أتأكد من سعر كراكن هلّق.', 'The Kraken BTC price could not be verified right now.')
    line = (f'آخر تداول بيتكوين على Kraken: {last} دولار' if ar else f'Kraken last BTC trade: ${last}')
    return f'{line}\nhttps://www.kraken.com/prices/bitcoin\n' + ('سعر لحظي تقريبي، مو نصيحة مالية.' if ar else 'Approximate quote, not financial advice.')


def coinpaprika_coin(text: str) -> str | None:
    m = re.fullmatch(r'(coin info|معلومات عملة رقمية)\s*:\s*([a-z0-9-]{2,40})', text.strip(), re.I)
    if not m:
        return None
    ar, coin = m[1].startswith('معلومات'), m[2]
    try:
        row = public_provider_http.get(f'https://api.coinpaprika.com/v1/coins/{coin}', {})
        need(isinstance(row, dict) and row.get('id') == coin and isinstance(row.get('name'), str) and isinstance(row.get('symbol'), str))
        name, symbol = clean(row['name'], 40), clean(row['symbol'], 12)
        rank = num(row.get('rank'), 0, 10_000)
        need(bool(name) and bool(symbol) and row.get('is_active') is True)
    except (ValueError, TypeError, AttributeError, KeyError):
        return fail(ar, 'ما قدرت أتأكد من هالعملة الرقمية.', 'That coin could not be verified on Coinpaprika.')
    line = (f'{name} ({symbol}): الترتيب {rank}' if ar else f'{name} ({symbol}): rank {rank}')
    return f'{line}\nhttps://coinpaprika.com/coin/{coin}/\n' + ('المصدر: Coinpaprika، بيانات تعريفية.' if ar else 'Source: Coinpaprika reference data.')


def coingecko_price(text: str) -> str | None:
    m = re.fullmatch(r'(coingecko price|سعر كوين غيكو)\s*:\s*([a-z0-9-]{2,30})', text.strip(), re.I)
    if not m:
        return None
    ar, coin = 'كوين' in m[1], m[2]
    try:
        row = public_provider_http.get('https://api.coingecko.com/api/v3/simple/price', {'ids': coin, 'vs_currencies': 'usd'})
        need(isinstance(row, dict) and isinstance(row.get(coin), dict))
        value = row[coin].get('usd')
        need(isinstance(value, (int, float)) and not isinstance(value, bool) and 0 < value < 1e10)
    except (ValueError, TypeError, AttributeError, KeyError):
        return fail(ar, 'ما قدرت أتأكد من السعر من CoinGecko هلّق.', 'The CoinGecko price could not be verified right now.')
    line = (f'سعر {coin}: {value:,.2f} دولار (CoinGecko)' if ar else f'{coin}: ${value:,.2f} (CoinGecko)')
    return f'{line}\nhttps://www.coingecko.com/en/coins/{coin}\n' + ('سعر لحظي تقريبي، مو نصيحة مالية.' if ar else 'Approximate quote, not financial advice.')


def bitcoin_block_height(text: str) -> str | None:
    if not re.fullmatch(r'(bitcoin block height|ارتفاع كتلة بيتكوين)[؟?]?', text.strip(), re.I):
        return None
    ar = 'ارتفاع' in text
    try:
        height = public_provider_http.get('https://mempool.space/api/blocks/tip/height', {})
        need(type(height) is int and 700_000 <= height <= 2_000_000)
    except (ValueError, TypeError, AttributeError, KeyError):
        return fail(ar, 'ما قدرت أتأكد من ارتفاع الكتلة هلّق.', 'The Bitcoin block height could not be verified right now.')
    line = (f'آخر كتلة بيتكوين مؤكدة: {height:,}' if ar else f'Latest confirmed Bitcoin block: {height:,}')
    return f'{line}\nhttps://mempool.space/\n' + ('المصدر: mempool.space.' if ar else 'Source: mempool.space.')


def gold_price(text: str) -> str | None:
    if not re.fullmatch(r'(gold price|سعر أونصة الذهب مرجع Gold API)[؟?]?', text.strip(), re.I):
        return None
    ar = 'الذهب' in text
    try:
        row = public_provider_http.get('https://api.gold-api.com/price/XAU', {})
        need(isinstance(row, dict) and row.get('symbol') == 'XAU')
        value = num(row.get('price'), 100, 100_000)
    except (ValueError, TypeError, AttributeError, KeyError):
        return fail(ar, 'ما قدرت أتأكد من سعر الذهب هلّق.', 'The gold price could not be verified right now.')
    line = (f'سعر أونصة الذهب: {value:,.2f} دولار تقريباً' if ar else f'Gold per troy ounce: about ${value:,.2f}')
    return f'{line}\nhttps://gold-api.com/\n' + ('سعر لحظي تقريبي، مو نصيحة مالية.' if ar else 'Approximate quote, not financial advice.')


def fear_greed(text: str) -> str | None:
    if not re.fullmatch(r'(crypto fear index|مؤشر خوف الكريبتو|مؤشر الخوف والطمع)[؟?]?', text.strip(), re.I):
        return None
    ar = 'مؤشر' in text
    try:
        row = public_provider_http.get('https://api.alternative.me/fng/', {'limit': 1})
        need(isinstance(row, dict) and isinstance(row.get('data'), list) and len(row['data']) == 1)
        item = row['data'][0]
        need(isinstance(item.get('value'), str) and item['value'].isdigit() and 0 <= int(item['value']) <= 100)
        label = clean(item.get('value_classification'), 30)
        need(bool(label))
    except (ValueError, TypeError, AttributeError, KeyError, IndexError):
        return fail(ar, 'ما قدرت أتأكد من مؤشر الخوف والطمع هلّق.', 'The Fear & Greed index could not be verified right now.')
    line = (f'مؤشر الخوف والطمع للكريبتو: {item["value"]}/100 ({label})' if ar else f'Crypto Fear & Greed index: {item["value"]}/100 ({label})')
    return f'{line}\nhttps://alternative.me/crypto/fear-and-greed-index/\n' + ('مؤشر معنويات، مو نصيحة مالية.' if ar else 'Sentiment gauge, not financial advice.')


def dictionary_entry(text: str) -> str | None:
    m = re.fullmatch(r'(define|تعريف كلمة)\s*:\s*([a-z][a-z-]{1,29})', text.strip(), re.I)
    if not m:
        return None
    ar, word = m[1].startswith('تعريف'), m[2]
    try:
        rows = public_provider_http.get(f'https://api.dictionaryapi.dev/api/v2/entries/en/{word}', {})
        need(isinstance(rows, list) and rows and isinstance(rows[0], dict) and rows[0].get('word') == word)
        meanings = rows[0].get('meanings')
        need(isinstance(meanings, list) and meanings and isinstance(meanings[0], dict))
        definitions = meanings[0].get('definitions')
        need(isinstance(definitions, list) and definitions and isinstance(definitions[0], dict))
        definition = clean(definitions[0].get('definition'), 220)
        part = clean(meanings[0].get('partOfSpeech'), 20)
        need(bool(definition))
    except (ValueError, TypeError, AttributeError, KeyError, IndexError):
        return fail(ar, 'ما لقيت تعريف موثّق لهالكلمة.', 'No verified dictionary entry for that word.')
    line = (f'{word} ({part}): {definition}' if part else f'{word}: {definition}')
    return f'{line}\nhttps://dictionaryapi.dev/\n' + ('المصدر: Free Dictionary API (إنجليزي).' if ar else 'Source: Free Dictionary API.')


def dog_photo(text: str) -> str | None:
    if not re.fullmatch(r'(dog photo|صورة كلب)[؟?]?', text.strip(), re.I):
        return None
    ar = 'كلب' in text
    try:
        row = public_provider_http.get('https://dog.ceo/api/breeds/image/random', {})
        need(isinstance(row, dict) and row.get('status') == 'success')
        link = row.get('message')
        need(isinstance(link, str) and re.fullmatch(r'https://images[.]dog[.]ceo/breeds/[a-zA-Z0-9_./-]{4,145}[.](?:jpg|jpeg|png)', link) and '..' not in link)
    except (ValueError, TypeError, AttributeError, KeyError):
        return fail(ar, 'ما قدرت أجيب صورة كلب هلّق.', 'A dog photo is unavailable right now.')
    line = 'هاي صورة كلب عشوائية:' if ar else 'A random dog photo:'
    return f'{line}\n{link}\n' + ('المصدر: Dog CEO API.' if ar else 'Source: Dog CEO API.')


def gleif_lei(text: str) -> str | None:
    m = re.fullmatch(r'(lei|معرف كيان قانوني)\s*:\s*([A-Z0-9]{20})', text.strip(), re.I)
    if not m:
        return None
    ar, lei = 'معرف' in m[1], m[2]
    try:
        row = public_provider_http.get(f'https://api.gleif.org/api/v1/lei-records/{lei}', {})
        need(isinstance(row, dict) and isinstance(row.get('data'), dict) and row['data'].get('id') == lei)
        attrs = row['data'].get('attributes')
        need(isinstance(attrs, dict) and isinstance(attrs.get('entity'), dict))
        legal = (attrs['entity'].get('legalName') or {}).get('name')
        name = clean(legal, 90)
        need(bool(name))
    except (ValueError, TypeError, AttributeError, KeyError):
        return fail(ar, 'ما قدرت أتأكد من هالـ LEI.', 'That LEI could not be verified with GLEIF.')
    line = (f'الكيان القانوني: {name} ({lei})' if ar else f'Legal entity: {name} ({lei})')
    return f'{line}\nhttps://search.gleif.org/#/record/{lei}\n' + ('المصدر: GLEIF.' if ar else 'Source: GLEIF.')


def worldbank_population(text: str) -> str | None:
    m = re.fullmatch(r'(population|عدد سكان)\s*:\s*([A-Z]{3})', text.strip(), re.I)
    if not m:
        return None
    ar, code = 'عدد' in m[1], m[2]
    try:
        rows = public_provider_http.get(f'https://api.worldbank.org/v2/country/{code}/indicator/SP.POP.TOTL',
                                        {'format': 'json', 'per_page': 1})
        need(isinstance(rows, list) and len(rows) == 2 and isinstance(rows[1], list) and rows[1])
        item = rows[1][0]
        need(isinstance(item, dict) and isinstance(item.get('indicator'), dict) and item['indicator'].get('id') == 'SP.POP.TOTL' and item.get('countryiso3code') == code)
        need(isinstance(item.get('date'), str) and re.fullmatch(r'[0-9]{4}', item['date']))
        value = num(item.get('value'), 0, 10_000_000_000)
        country = clean((item.get('country') or {}).get('value'), 60)
    except (ValueError, TypeError, AttributeError, KeyError, IndexError):
        return fail(ar, 'ما قدرت أتأكد من عدد السكان من البنك الدولي.', 'The World Bank population figure could not be verified.')
    line = (f'{country or code}: السكان {value:,.0f} ({item["date"]})' if ar else f'{country or code}: population {value:,.0f} ({item["date"]})')
    return f'{line}\nhttps://data.worldbank.org/indicator/SP.POP.TOTL\n' + ('المصدر: البنك الدولي، آخر سنة منشورة.' if ar else 'Source: World Bank, latest published year.')


def public_holidays(text: str) -> str | None:
    m = re.fullmatch(r'(holidays|عطل رسمية)\s*:\s*([A-Z]{2})\s+([0-9]{4})', text.strip(), re.I)
    if not m:
        return None
    ar, country, year = 'عطل' in m[1], m[2], int(m[3])
    if not 2000 <= year <= 2100:
        return fail(ar, 'السنة لازم تكون بين 2000 و2100.', 'Year must be between 2000 and 2100.')
    try:
        rows = public_provider_http.get(f'https://date.nager.at/api/v3/PublicHolidays/{year}/{country}', {})
        need(isinstance(rows, list) and 1 <= len(rows) <= 40 and all(isinstance(r, dict) for r in rows))
        first = rows[0]
        need(all(isinstance(r.get('date'), str) and re.fullmatch(r'[0-9-]{10}', r['date']) for r in rows))
        need(all(r.get('countryCode') == country and isinstance(r.get('name'), str) and date.fromisoformat(r['date']).year == year for r in rows))
        shown = [f"{clean(r['name'], 60)} ({r['date']})" for r in rows[:3]]
        need(all(s.strip(' ()') for s in shown))
    except (ValueError, TypeError, AttributeError, KeyError, IndexError):
        return fail(ar, 'ما قدرت أتأكد من العطل لهالبلد والسنة.', 'Holidays for that country and year could not be verified.')
    head = (f'عطل {country} الرسمية {year}، أول {len(shown)}:' if ar else f'{country} public holidays {year}, first {len(shown)}:')
    return f'{head}\n' + '\n'.join(shown) + f'\nhttps://date.nager.at/\n' + ('المصدر: Nager.Date.' if ar else 'Source: Nager.Date.')


def modrinth_project(text: str) -> str | None:
    m = re.fullmatch(r'(modrinth|مشروع مودرينث)\s*:\s*([a-z0-9-]{2,40})', text.strip(), re.I)
    if not m:
        return None
    ar, slug = 'مشروع' in m[1], m[2]
    try:
        row = public_provider_http.get(f'https://api.modrinth.com/v2/project/{slug}', {})
        need(isinstance(row, dict) and row.get('slug') == slug and isinstance(row.get('title'), str))
        title = clean(row['title'], 60)
        downloads = num(row.get('downloads'), 0, 1e13)
        need(bool(title))
    except (ValueError, TypeError, AttributeError, KeyError):
        return fail(ar, 'ما قدرت أتأكد من هالمشروع على Modrinth.', 'That Modrinth project could not be verified.')
    line = (f'{title}: التنزيلات {downloads:,}' if ar else f'{title}: downloads {downloads:,}')
    return f'{line}\nhttps://modrinth.com/project/{slug}\n' + ('المصدر: Modrinth.' if ar else 'Source: Modrinth.')


def tv_show(text: str) -> str | None:
    m = re.fullmatch(r'(tv show|مسلسل تلفزيوني)\s*:\s*([0-9]{1,6})', text.strip(), re.I)
    if not m:
        return None
    ar, ident = 'مسلسل' in m[1], m[2]
    try:
        row = public_provider_http.get(f'https://api.tvmaze.com/shows/{ident}', {})
        need(isinstance(row, dict) and str(row.get('id')) == ident and isinstance(row.get('name'), str))
        name = clean(row['name'], 90)
        status = clean(row.get('status'), 20)
        premiered = row.get('premiered')
        need(bool(name) and (premiered is None or (isinstance(premiered, str) and re.fullmatch(r'[0-9-]{10}', premiered))))
    except (ValueError, TypeError, AttributeError, KeyError):
        return fail(ar, 'ما قدرت أتأكد من هالمسلسل.', 'That show could not be verified on TVmaze.')
    line = (f'{name}' + (f' ({premiered[:4]})' if premiered else '') + (f': {status}' if status else '') if ar else
            f'{name}' + (f' ({premiered[:4]})' if premiered else '') + (f': {status}' if status else ''))
    return f'{line}\nhttps://www.tvmaze.com/shows/{ident}\n' + ('المصدر: TVmaze.' if ar else 'Source: TVmaze.')


def magic_card(text: str) -> str | None:
    m = re.fullmatch(r"(magic card|بطاقة ماجيك)\s*:\s*([A-Za-z][A-Za-z ,'-]{1,39})", text.strip(), re.I)
    if not m:
        return None
    ar, name = 'بطاقة' in m[1], m[2]
    try:
        row = public_provider_http.get('https://api.scryfall.com/cards/named', {'exact': name})
        need(isinstance(row, dict) and row.get('object') == 'card' and row.get('name') == name)
        set_name = clean(row.get('set_name'), 60)
        rarity = clean(row.get('rarity'), 15)
        need(bool(set_name) and bool(rarity))
    except (ValueError, TypeError, AttributeError, KeyError):
        return fail(ar, 'ما قدرت أتأكد من هالبطاقة على Scryfall.', 'That card could not be verified on Scryfall.')
    line = (f'{name}: مجموعة {set_name}، الندرة {rarity}' if ar else f'{name}: set {set_name}, rarity {rarity}')
    query = urlencode({'exact': name})
    return f'{line}\nhttps://api.scryfall.com/cards/named?{query}\n' + ('المصدر: Scryfall.' if ar else 'Source: Scryfall.')


def dnd_monster(text: str) -> str | None:
    m = re.fullmatch(r'(dnd monster|وحش دنجنز)\s*:\s*([a-z0-9][a-z0-9-]{1,39})', text.strip(), re.I)
    if not m:
        return None
    ar, slug = 'وحش' in m[1], m[2]
    try:
        row = public_provider_http.get(f'https://www.dnd5eapi.co/api/2014/monsters/{slug}', {})
        need(isinstance(row, dict) and row.get('index') == slug and isinstance(row.get('name'), str))
        name = clean(row['name'], 60)
        hp = num(row.get('hit_points'), 1, 2000)
        cr = row.get('challenge_rating')
        need(bool(name) and isinstance(cr, (int, float)) and not isinstance(cr, bool) and 0 <= cr <= 30)
    except (ValueError, TypeError, AttributeError, KeyError):
        return fail(ar, 'ما قدرت أتأكد من هالوحش.', 'That monster could not be verified in the D&D 5e API.')
    line = (f'{name}: نقاط الإصابة {hp}، التحدي {cr:g}' if ar else f'{name}: hit points {hp}, challenge {cr:g}')
    return f'{line}\nhttps://www.dnd5eapi.co/\n' + ('المصدر: D&D 5e API (محتوى SRD).' if ar else 'Source: D&D 5e API (SRD content).')


def musicbrainz_artist(text: str) -> str | None:
    m = re.fullmatch(r'(musicbrainz artist|فنان موسيقي)\s*:\s*([0-9a-f-]{36})', text.strip(), re.I)
    if not m:
        return None
    ar, ident = 'فنان' in m[1], m[2]
    try:
        row = public_provider_http.get(f'https://musicbrainz.org/ws/2/artist/{ident}', {'fmt': 'json'})
        need(isinstance(row, dict) and row.get('id') == ident and isinstance(row.get('name'), str))
        name = clean(row['name'], 80)
        country = clean(row.get('country'), 4)
        kind = clean(row.get('type'), 20)
        need(bool(name))
    except (ValueError, TypeError, AttributeError, KeyError):
        return fail(ar, 'ما قدرت أتأكد من هالفنان على MusicBrainz.', 'That artist could not be verified on MusicBrainz.')
    line = f'{name}' + (f' ({country})' if country else '') + (f' — {kind}' if kind else '')
    return f'{line}\nhttps://musicbrainz.org/artist/{ident}\n' + ('المصدر: MusicBrainz.' if ar else 'Source: MusicBrainz.')


def rick_morty_character(text: str) -> str | None:
    m = re.fullmatch(r'(rick and morty|ريك اند مورتي)\s*:\s*([0-9]{1,4})', text.strip(), re.I)
    if not m:
        return None
    ar, ident = 'ريك' in m[1], m[2]
    try:
        row = public_provider_http.get(f'https://rickandmortyapi.com/api/character/{ident}', {})
        need(isinstance(row, dict) and str(row.get('id')) == ident and isinstance(row.get('name'), str))
        name = clean(row['name'], 60)
        species = clean(row.get('species'), 30)
        status = clean(row.get('status'), 15)
        need(bool(name) and bool(species))
    except (ValueError, TypeError, AttributeError, KeyError):
        return fail(ar, 'ما قدرت أتأكد من هالشخصية.', 'That character could not be verified.')
    line = (f'{name}: {species}، {status}' if ar else f'{name}: {species}, {status}')
    return f'{line}\nhttps://rickandmortyapi.com/\n' + ('المصدر: The Rick and Morty API.' if ar else 'Source: The Rick and Morty API.')


def valorant_agent(text: str) -> str | None:
    m = re.fullmatch(r'(valorant agent|عميل فالورانت)\s*:\s*([0-9a-f-]{36})', text.strip(), re.I)
    if not m:
        return None
    ar, ident = 'عميل' in m[1], m[2]
    try:
        row = public_provider_http.get(f'https://valorant-api.com/v1/agents/{ident}', {})
        need(isinstance(row, dict) and row.get('status') == 200 and isinstance(row.get('data'), dict))
        data = row['data']
        need(data.get('uuid') == ident)
        name = clean(data.get('displayName'), 40)
        role = clean((data.get('role') or {}).get('displayName'), 30) if isinstance(data.get('role'), dict) else ''
        need(bool(name))
    except (ValueError, TypeError, AttributeError, KeyError):
        return fail(ar, 'ما قدرت أتأكد من هالعميل.', 'That agent could not be verified.')
    line = f'{name}' + (f' — {role}' if role else '')
    return f'{line}\nhttps://valorant-api.com/\n' + ('المصدر: Valorant API (غير رسمي).' if ar else 'Source: the unofficial Valorant API.')


def freetogame(text: str) -> str | None:
    m = re.fullmatch(r'(free game|لعبة مجانية)\s*:\s*([0-9]{1,5})', text.strip(), re.I)
    if not m:
        return None
    ar, ident = 'لعبة' in m[1], m[2]
    try:
        row = public_provider_http.get('https://www.freetogame.com/api/game', {'id': ident})
        need(isinstance(row, dict) and str(row.get('id')) == ident and isinstance(row.get('title'), str))
        title = clean(row['title'], 80)
        genre = clean(row.get('genre'), 30)
        need(bool(title))
    except (ValueError, TypeError, AttributeError, KeyError):
        return fail(ar, 'ما قدرت أتأكد من هاللعبة.', 'That free game could not be verified.')
    line = (f'{title}' + (f': {genre}' if genre else '') if ar else f'{title}' + (f': {genre}' if genre else ''))
    return f'{line}\nhttps://www.freetogame.com/g/{ident}\n' + ('المصدر: FreeToGame.' if ar else 'Source: FreeToGame.')


ROUTES = (
    ('coinbase-spot', coinbase_spot, 'Coinbase'),
    ('kraken-ticker', kraken_ticker, 'Kraken'),
    ('coinpaprika-coin', coinpaprika_coin, 'Coinpaprika'),
    ('coingecko-price', coingecko_price, 'CoinGecko'),
    ('bitcoin-block-height', bitcoin_block_height, 'mempool.space'),
    ('gold-price', gold_price, 'Gold API'),
    ('crypto-fear-greed', fear_greed, 'Alternative.me'),
    ('english-dictionary', dictionary_entry, 'Free Dictionary API'),
    ('dog-photo', dog_photo, 'Dog CEO API'),
    ('gleif-lei', gleif_lei, 'GLEIF'),
    ('worldbank-population', worldbank_population, 'World Bank'),
    ('public-holidays', public_holidays, 'Nager.Date'),
    ('modrinth-project', modrinth_project, 'Modrinth'),
    ('tv-show', tv_show, 'TVmaze'),
    ('magic-card', magic_card, 'Scryfall'),
    ('dnd-monster', dnd_monster, 'D&D 5e API'),
    ('musicbrainz-artist', musicbrainz_artist, 'MusicBrainz'),
    ('rick-morty-character', rick_morty_character, 'The Rick and Morty API'),
    ('valorant-agent', valorant_agent, 'Valorant API'),
    ('freetogame-game', freetogame, 'FreeToGame'),
)
