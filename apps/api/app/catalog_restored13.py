"""Reviewed public references: historical wave 13."""
from __future__ import annotations
import re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from app import public_provider_http
from app.catalog_common import clean, fail, need, num

def germany_power_price(text: str) -> str | None:
    m = re.fullmatch(r'(germany power price|سعر كهرباء ألمانيا)\s*:\s*([0-9]{4}-[0-9]{2}-[0-9]{2})', text.strip(), re.I)
    if not m:
        return None
    ar, day = 'سعر' in m[1], m[2]
    try:
        row = public_provider_http.get('https://api.energy-charts.info/price', {'bzn': 'DE-LU', 'start': day, 'end': day})
        need(isinstance(row, dict) and isinstance(row.get('unix_seconds'), list) and isinstance(row.get('price'), list))
        seconds, prices = row['unix_seconds'], row['price']
        zone = ZoneInfo('Europe/Berlin')
        target = date.fromisoformat(day)
        start = datetime(target.year, target.month, target.day, tzinfo=zone)
        end = start + timedelta(days=1)
        need(all(type(stamp) is int for stamp in seconds) and len(seconds) == len(prices) and 23 <= len(prices) <= 100)
        step = seconds[1] - seconds[0]
        need(step in (900, 3600) and seconds == list(range(int(start.timestamp()), int(end.timestamp()), step)))
        need(all(isinstance(p, (int, float)) and not isinstance(p, bool) and -1000 <= p <= 5000 for p in prices))
        avg = sum(prices) / len(prices)
        unit = clean(row.get('unit'), 20)
        need(unit.replace(' ', '') == 'EUR/MWh')
    except (ValueError, TypeError, AttributeError, KeyError, OverflowError):
        return fail(ar, 'ما قدرت أتأكد من سعر الكهرباء لهاد اليوم.', 'The German power price for that day could not be verified.')
    line = (f'سعر كهرباء ألمانيا اليومي {day}: معدل {avg:.1f} {unit or "EUR/MWh"}' if ar else
            f'German day-ahead power {day}: average {avg:.1f} {unit or "EUR/MWh"}')
    return f'{line}\nhttps://energy-charts.info/\n' + ('المصدر: energy-charts (CC BY 4.0).' if ar else 'Source: energy-charts (CC BY 4.0).')


def aviation_metar(text: str) -> str | None:
    m = re.fullmatch(r'(metar|طقس مطار)\s*:\s*([A-Z]{4})', text.strip(), re.I)
    if not m:
        return None
    ar, icao = 'طقس' in m[1], m[2].upper()
    try:
        rows = public_provider_http.get('https://aviationweather.gov/api/data/metar', {'ids': icao, 'format': 'json'})
        need(isinstance(rows, list) and len(rows) == 1 and isinstance(rows[0], dict))
        row = rows[0]
        need(row.get('icaoId') == icao and isinstance(row.get('rawOb'), str))
        raw = clean(row['rawOb'], 160)
        temp = row.get('temp')
        observed = row.get('obsTime')
        need(type(observed) is int and -30 <= datetime.now(timezone.utc).timestamp() - observed <= 14_400)
        need(bool(raw) and (temp is None or (isinstance(temp, (int, float)) and -100 <= temp <= 70)))
    except (ValueError, TypeError, AttributeError, KeyError, OverflowError, IndexError):
        return fail(ar, 'ما قدرت أتأكد من تقرير المطار هلّق.', 'The METAR report could not be verified right now.')
    line = (f'تقرير METAR لـ {icao}: {raw}' if ar else f'METAR for {icao}: {raw}')
    return f'{line}\nhttps://aviationweather.gov/\n' + ('تقرير رصد، مو توقّع أو بديل عن موجز الطيران المعتمد.' if ar else 'Observation only, not a forecast or an official flight briefing.')


def obis_occurrence(text: str) -> str | None:
    m = re.fullmatch(r"(obis species|كائن بحري)\s*:\s*([A-Za-z][A-Za-z .'-]{3,50})", text.strip(), re.I)
    if not m:
        return None
    ar, name = 'كائن' in m[1], m[2].strip()
    try:
        row = public_provider_http.get('https://api.obis.org/v3/occurrence', {'scientificname': name, 'size': 1})
        need(isinstance(row, dict) and type(row.get('total')) is int and row['total'] >= 0)
        need(isinstance(row.get('results'), list) and len(row['results']) == 1)
        first = row['results'][0]
        shown = clean(first.get('scientificName'), 80)
        need(bool(shown) and shown.casefold() == name.casefold())
    except (ValueError, TypeError, AttributeError, KeyError, OverflowError, IndexError):
        return fail(ar, 'ما قدرت أتأكد من هالكائن بسجل OBIS.', 'That marine species could not be verified in OBIS.')
    line = (f'{shown}: {row["total"]:,} سجل مشاهدة بقاعدة OBIS' if ar else
            f'{shown}: {row["total"]:,} occurrence records in OBIS')
    return f'{line}\nhttps://obis.org/\n' + ('المصدر: Ocean Biodiversity Information System.' if ar else 'Source: Ocean Biodiversity Information System.')


def worms_species(text: str) -> str | None:
    m = re.fullmatch(r'(worms species|نوع بحري مرجعي)\s*:\s*([0-9]{1,8})', text.strip(), re.I)
    if not m:
        return None
    ar, ident = 'نوع' in m[1], m[2]
    try:
        row = public_provider_http.get(f'https://www.marinespecies.org/rest/AphiaRecordByAphiaID/{ident}', {})
        need(isinstance(row, dict) and str(row.get('AphiaID')) == ident)
        name = clean(row.get('scientificname'), 80)
        status = clean(row.get('status'), 20)
        need(bool(name) and bool(status))
    except (ValueError, TypeError, AttributeError, KeyError, OverflowError):
        return fail(ar, 'ما قدرت أتأكد من هالسجل بـ WoRMS.', 'That record could not be verified in WoRMS.')
    line = (f'{name}: الحالة {status} (AphiaID {ident})' if ar else f'{name}: status {status} (AphiaID {ident})')
    return f'{line}\nhttps://www.marinespecies.org/aphia.php?p=taxdetails&id={ident}\n' + ('المصدر: WoRMS.' if ar else 'Source: WoRMS.')


def itis_taxonomy(text: str) -> str | None:
    m = re.fullmatch(r"(itis name|اسم علمي أمريكي)\s*:\s*([A-Za-z][A-Za-z .-]{3,50})", text.strip(), re.I)
    if not m:
        return None
    ar, name = 'اسم' in m[1], m[2].strip()
    try:
        row = public_provider_http.get('https://www.itis.gov/ITISWebService/jsonservice/searchByScientificName',
                                       {'srchKey': name})
        need(isinstance(row, dict) and isinstance(row.get('scientificNames'), list) and row['scientificNames'])
        first = next((item for item in row['scientificNames'] if isinstance(item,dict) and isinstance(item.get('combinedName'),str) and item['combinedName'].casefold() == name.casefold()), {})
        combined = clean(first.get('combinedName'), 90)
        tsn = first.get('tsn')
        need(bool(combined) and isinstance(tsn, str) and tsn.isdigit())
    except (ValueError, TypeError, AttributeError, KeyError, OverflowError, IndexError):
        return fail(ar, 'ما لقيت هالاسم بقاعدة ITIS.', 'That name was not verified in ITIS.')
    line = (f'{combined} (TSN {tsn})' if ar else f'{combined} (TSN {tsn})')
    return f'{line}\nhttps://www.itis.gov/\n' + ('المصدر: Integrated Taxonomic Information System.' if ar else 'Source: Integrated Taxonomic Information System.')


def inaturalist_taxon(text: str) -> str | None:
    m = re.fullmatch(r'(inaturalist taxon|تصنيف آي ناتشوراليست)\s*:\s*([0-9]{1,8})', text.strip(), re.I)
    if not m:
        return None
    ar, ident = 'تصنيف' in m[1], m[2]
    try:
        row = public_provider_http.get(f'https://api.inaturalist.org/v1/taxa/{ident}', {})
        need(isinstance(row, dict) and isinstance(row.get('results'), list) and len(row['results']) == 1)
        item = row['results'][0]
        need(str(item.get('id')) == ident and isinstance(item.get('name'), str))
        name = clean(item['name'], 60)
        rank = clean(item.get('rank'), 20)
        common = clean(item.get('preferred_common_name'), 60)
        need(bool(name) and bool(rank))
    except (ValueError, TypeError, AttributeError, KeyError, OverflowError, IndexError):
        return fail(ar, 'ما قدرت أتأكد من هالتصنيف بـ iNaturalist.', 'That taxon could not be verified on iNaturalist.')
    line = f'{name}' + (f' ({common})' if common else '') + f' — {rank}'
    return f'{line}\nhttps://www.inaturalist.org/taxa/{ident}\n' + ('المصدر: iNaturalist.' if ar else 'Source: iNaturalist.')


def chess_player(text: str) -> str | None:
    m = re.fullmatch(r'(chess player|لاعب شطرنج)\s*:\s*([a-z0-9][a-z0-9_-]{1,24})', text.strip(), re.I)
    if not m:
        return None
    ar, user = 'لاعب' in m[1], m[2]
    try:
        row = public_provider_http.get(f'https://api.chess.com/pub/player/{user}', {})
        need(isinstance(row, dict) and row.get('username', '').lower() == user.lower())
        name = clean(row.get('name'), 60)
        title = clean(row.get('title'), 4)
        followers = num(row.get('followers', 0), 0, 100_000_000)
    except (ValueError, TypeError, AttributeError, KeyError, OverflowError, AttributeError):
        return fail(ar, 'ما قدرت أتأكد من هاللاعب على Chess.com.', 'That player could not be verified on Chess.com.')
    label = user  # The named public profile; avoid republishing personal fields.
    line = (f'{label}' + (f' ({title})' if title else '') + f': المتابعون {followers:,}' if ar else
            f'{label}' + (f' ({title})' if title else '') + f': followers {followers:,}')
    return f'{line}\nhttps://www.chess.com/member/{user}\n' + ('المصدر: Chess.com.' if ar else 'Source: Chess.com.')


def lichess_player(text: str) -> str | None:
    m = re.fullmatch(r'(lichess player|لاعب ليتشيس)\s*:\s*([a-zA-Z0-9][a-zA-Z0-9_-]{1,24})', text.strip(), re.I)
    if not m:
        return None
    ar, user = 'لاعب' in m[1], m[2]
    try:
        row = public_provider_http.get(f'https://lichess.org/api/user/{user}', {})
        need(isinstance(row, dict) and row.get('username', '').lower() == user.lower())
        blitz = row.get('perfs')
        rating = None
        if isinstance(blitz, dict) and isinstance(blitz.get('blitz'), dict):
            rating = blitz['blitz'].get('rating')
            need(rating is None or (type(rating) is int and 500 <= rating <= 3500))
        games = num(row.get('count', {}).get('all', 0) if isinstance(row.get('count'), dict) else 0, 0, 10_000_000)
    except (ValueError, TypeError, AttributeError, KeyError, OverflowError, AttributeError):
        return fail(ar, 'ما قدرت أتأكد من هاللاعب على Lichess.', 'That player could not be verified on Lichess.')
    line = (f'{user}: تصنيف بليتز {rating or "—"}، المباريات {games:,}' if ar else
            f'{user}: blitz rating {rating or "—"}, games {games:,}')
    return f'{line}\nhttps://lichess.org/@/{user}\n' + ('المصدر: Lichess.' if ar else 'Source: Lichess.')


def digimon_entry(text):
    m = re.fullmatch(r'(digimon|ديجيمون)\s*:\s*([a-z][a-z0-9-]{1,29})', text.strip(), re.I)
    if not m:
        return None
    name = m[2].lower()
    url = f'https://digimon-api.vercel.app/api/digimon/name/{name}'
    try:
        rows=public_provider_http.get(url,{})
        need(isinstance(rows,list) and len(rows)==1 and isinstance(rows[0],dict))
        title, level = clean(rows[0].get('name'),45),clean(rows[0].get('level'),32)
        need(title.casefold()==name and bool(level))
    except (ValueError,TypeError):
        return fail('ديجيمون' in m[1],'ما قدرت أتأكد من سجل الشخصية.','That Digimon entry could not be verified.')
    return f'{title}: {level}\n{url}'


ROUTES = (
    ('germany-power-price', germany_power_price, 'energy-charts'),
    ('aviation-metar', aviation_metar, 'Aviation Weather Center'),
    ('obis-occurrence', obis_occurrence, 'OBIS'),
    ('worms-species', worms_species, 'WoRMS'),
    ('itis-taxonomy', itis_taxonomy, 'ITIS'),
    ('inaturalist-taxon', inaturalist_taxon, 'iNaturalist'),
    ('chess-player', chess_player, 'Chess.com'),
    ('lichess-player', lichess_player, 'Lichess'),
    ('digimon-entry', digimon_entry, 'Digimon API'),
)
