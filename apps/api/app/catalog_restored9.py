"""Restored public catalog sources, wave 09."""
from __future__ import annotations
import re
from app import public_provider_http
from app.catalog_common import clean, fail, need, num

def small_body(text: str) -> str | None:
    m = re.fullmatch(r'(small body|جسم فضائي صغير)\s*:\s*([0-9]{1,7})', text.strip(), re.I)
    if not m:
        return None
    ar, ident = m[1].startswith('جسم'), m[2]
    try:
        row = public_provider_http.get('https://ssd-api.jpl.nasa.gov/sbdb.api', {'sstr': ident})
        need(isinstance(row, dict) and isinstance(row.get('object'), dict))
        obj = row['object']
        need(str(obj.get('des')) == ident and isinstance(obj.get('fullname'), str))
        name = clean(obj['fullname'], 80)
        need(bool(name) and isinstance(obj.get('orbit_class'), dict))
        kind = clean(obj['orbit_class'].get('name'), 40)
    except (ValueError, TypeError, AttributeError, KeyError):
        return fail(ar, 'ما قدرت أتأكد من هالجسم بقاعدة JPL.', 'That small body could not be verified in the JPL database.')
    line = f'{name}' + (f' — {kind}' if kind else '')
    return f'{line}\nhttps://ssd.jpl.nasa.gov/tools/sbdb_lookup.html#/?sstr={ident}\n' + ('المصدر: قاعدة الأجسام الصغيرة من NASA/JPL.' if ar else 'Source: NASA/JPL Small-Body Database.')


def emsc_quake(text: str) -> str | None:
    if not re.fullmatch(r'(emsc quake|آخر هزة حسب EMSC|اخر هزة حسب EMSC)[؟?]?', text.strip(), re.I):
        return None
    ar = not text.strip().lower().startswith('emsc')
    try:
        row = public_provider_http.get('https://www.seismicportal.eu/fdsnws/event/1/query', {'format': 'json', 'limit': 1})
        need(isinstance(row, dict) and isinstance(row.get('features'), list) and len(row['features']) == 1)
        props = row['features'][0].get('properties')
        need(isinstance(props, dict))
        mag = num(props.get('mag'), -2, 10)
        region = clean(props.get('flynn_region'), 80)
        stamp = props.get('time')
        need(bool(region) and isinstance(stamp, str) and re.fullmatch(r'[0-9T:.Z+-]{16,28}', stamp))
    except (ValueError, TypeError, AttributeError, KeyError, IndexError):
        return fail(ar, 'ما قدرت أتأكد من آخر هزة من EMSC.', 'The latest EMSC earthquake could not be verified.')
    line = (f'آخر هزة مسجلة (EMSC): قوة {mag:g} — {region}، {stamp[:16]}' if ar else
            f'Latest EMSC earthquake: M{mag:g} — {region}, {stamp[:16]}')
    return f'{line}\nhttps://www.seismicportal.eu/\n' + ('سجل رصد من EMSC، مو إنذار.' if ar else 'EMSC catalog record, not an alert.')


def geonet_quakes(text: str) -> str | None:
    if not re.fullmatch(r'(nz quakes|زلازل نيوزيلندا)[؟?]?', text.strip(), re.I):
        return None
    ar = 'نيوزيلندا' in text
    try:
        row = public_provider_http.get('https://api.geonet.org.nz/quake', {'MMI': 3})
        need(isinstance(row, dict) and isinstance(row.get('features'), list) and row['features'])
        first = row['features'][0].get('properties')
        need(isinstance(first, dict))
        mag = num(first.get('magnitude'), -2, 10)
        locality = clean(first.get('locality'), 80)
        need(bool(locality))
    except (ValueError, TypeError, AttributeError, KeyError, IndexError):
        return fail(ar, 'ما قدرت أتأكد من زلازل نيوزيلندا هلّق.', 'New Zealand earthquake data could not be verified.')
    line = (f'آخر زلزال محسوس بنيوزيلندا: قوة {mag:g} — {locality}' if ar else
            f'Latest felt New Zealand quake: M{mag:g} — {locality}')
    return f'{line}\nhttps://www.geonet.org.nz/\n' + ('المصدر: GeoNet نيوزيلندا.' if ar else 'Source: GeoNet New Zealand.')


def uk_carbon(text: str) -> str | None:
    m = re.fullmatch(r'(uk carbon|كربون بريطانيا)\s*:\s*([0-9]{4}-[0-9]{2}-[0-9]{2})', text.strip(), re.I)
    if not m:
        return None
    ar, day = 'كربون' in m[1], m[2]
    try:
        row = public_provider_http.get(f'https://api.carbonintensity.org.uk/intensity/date/{day}', {})
        need(isinstance(row, dict) and isinstance(row.get('data'), list) and 1 <= len(row['data']) <= 48)
        actuals = [d['intensity']['actual'] for d in row['data']
                   if isinstance(d, dict) and isinstance(d.get('intensity'), dict)
                   and type(d['intensity'].get('actual')) is int and isinstance(d.get('from'), str) and d['from'].startswith(day + 'T')]
        need(bool(actuals) and all(0 <= a <= 1000 for a in actuals))
        avg = sum(actuals) / len(actuals)
    except (ValueError, TypeError, AttributeError, KeyError):
        return fail(ar, 'ما قدرت أتأكد من كثافة الكربون لهاد اليوم.', 'The UK grid carbon intensity for that day could not be verified.')
    line = (f'كثافة كربون الشبكة البريطانية {day}: معدل {avg:.0f} غ CO2/كيلوواط ساعة ({len(actuals)} قراءة فعلية)' if ar else
            f'UK grid carbon intensity {day}: average {avg:.0f} gCO2/kWh ({len(actuals)} reported half-hour readings)')
    return f'{line}\nhttps://carbonintensity.org.uk/\n' + ('المصدر: UK Carbon Intensity API.' if ar else 'Source: UK Carbon Intensity API.')


def tfl_status(text: str) -> str | None:
    if not re.fullmatch(r'(tube status|حالة مترو لندن)[؟?]?', text.strip(), re.I):
        return None
    ar = 'مترو' in text
    try:
        rows = public_provider_http.get('https://api.tfl.gov.uk/Line/Mode/tube/Status', {})
        need(isinstance(rows, list) and 1 <= len(rows) <= 15)
        shown = []
        for line in rows[:3]:
            need(isinstance(line, dict) and isinstance(line.get('name'), str))
            statuses = line.get('lineStatuses')
            need(isinstance(statuses, list) and statuses and isinstance(statuses[0], dict))
            state = clean(statuses[0].get('statusSeverityDescription'), 30)
            shown.append(f"{clean(line['name'], 30)}: {state}")
    except (ValueError, TypeError, AttributeError, KeyError, IndexError):
        return fail(ar, 'ما قدرت أتأكد من حالة المترو هلّق.', 'Tube status could not be verified right now.')
    head = 'حالة مترو لندن (أول 3 خطوط):' if ar else 'London Underground (first 3 lines):'
    return head + '\n' + '\n'.join(shown) + '\nhttps://tfl.gov.uk/\n' + ('المصدر: Transport for London.' if ar else 'Source: Transport for London.')


def mlb_team(text: str) -> str | None:
    m = re.fullmatch(r'(mlb team|فريق بيسبول)\s*:\s*([0-9]{2,3})', text.strip(), re.I)
    if not m:
        return None
    ar, ident = 'فريق' in m[1], m[2]
    try:
        row = public_provider_http.get(f'https://statsapi.mlb.com/api/v1/teams/{ident}', {})
        need(isinstance(row, dict) and isinstance(row.get('teams'), list) and len(row['teams']) == 1)
        team = row['teams'][0]
        need(str(team.get('id')) == ident and isinstance(team.get('name'), str))
        name = clean(team['name'], 60)
        venue = clean((team.get('venue') or {}).get('name'), 60) if isinstance(team.get('venue'), dict) else ''
        need(bool(name))
    except (ValueError, TypeError, AttributeError, KeyError, IndexError):
        return fail(ar, 'ما قدرت أتأكد من هالفريق.', 'That MLB team could not be verified.')
    line = f'{name}' + (f' — {venue}' if venue else '')
    return f'{line}\nhttps://statsapi.mlb.com/api/v1/teams/{ident}\n' + ('المصدر: MLB Stats API.' if ar else 'Source: MLB Stats API.')


def ice_fire_character(text: str) -> str | None:
    m = re.fullmatch(r'(got character|شخصية عرش)\s*:\s*([0-9]{1,4})', text.strip(), re.I)
    if not m:
        return None
    ar, ident = 'شخصية' in m[1], m[2]
    try:
        row = public_provider_http.get(f'https://www.anapioficeandfire.com/api/characters/{ident}', {})
        need(isinstance(row, dict) and row.get('url', '').endswith(f'/{ident}'))
        name = clean(row.get('name'), 80) or clean((row.get('aliases') or [''])[0], 80)
        culture = clean(row.get('culture'), 40)
        need(bool(name))
    except (ValueError, TypeError, AttributeError, KeyError, IndexError, AttributeError):
        return fail(ar, 'ما قدرت أتأكد من هالشخصية.', 'That character could not be verified.')
    line = f'{name}' + (f' — {culture}' if culture else '')
    return f'{line}\nhttps://anapioficeandfire.com/\n' + ('المصدر: An API of Ice and Fire.' if ar else 'Source: An API of Ice and Fire.')


def meal_recipe(text: str) -> str | None:
    m = re.fullmatch(r"(meal|وصفة أكل)\s*:\s*([A-Za-z][A-Za-z '-]{2,40})", text.strip(), re.I)
    if not m:
        return None
    ar, name = 'وصفة' in m[1], m[2].strip()
    try:
        row = public_provider_http.get('https://www.themealdb.com/api/json/v1/1/search.php', {'s': name})
        need(isinstance(row, dict) and isinstance(row.get('meals'), list) and row['meals'])
        meal = row['meals'][0]
        shown = clean(meal.get('strMeal'), 80)
        area = clean(meal.get('strArea'), 30)
        category = clean(meal.get('strCategory'), 30)
        ident = meal.get('idMeal')
        need(bool(shown) and isinstance(ident, str) and ident.isdigit())
    except (ValueError, TypeError, AttributeError, KeyError, IndexError):
        return fail(ar, 'ما لقيت وصفة موثّقة بهالاسم.', 'No verified meal under that name.')
    line = f'{shown}' + (f' — {area}, {category}' if area and category else '')
    return f'{line}\nhttps://www.themealdb.com/meal/{ident}\n' + ('المصدر: TheMealDB.' if ar else 'Source: TheMealDB.')


def poetrydb_poems(text: str) -> str | None:
    m = re.fullmatch(r"(poems by|قصائد)\s*:\s*([A-Za-z][A-Za-z .'-]{2,40})", text.strip(), re.I)
    if not m:
        return None
    ar = 'قصائد' in m[1]
    # Only the reviewed public-author example is sent; no free-form identity lookup.
    if m[2].strip().casefold()!='emily dickinson':
        return fail(ar,'هالمرجع محدد بفهرس قصائد إميلي ديكنسون. ما أرسلت الاسم.',
                    'This reference is limited to the Emily Dickinson catalog. No name was sent.')
    author='Emily Dickinson'
    url='https://poetrydb.org/author/Emily%20Dickinson/title'
    try:
        rows = public_provider_http.get(url, {})
        need(isinstance(rows, list) and 1 <= len(rows) <= 500)
        titles = [clean(r.get('title'), 80) for r in rows[:3] if isinstance(r, dict)]
        need(titles and all(titles))
    except (ValueError, TypeError, AttributeError, KeyError):
        return fail(ar, 'ما لقيت قصائد موثّقة لهاد الشاعر.', 'No verified poems for that author.')
    head = (f'من قصائد {author} ({len(rows)} بالفهرس):' if ar else f'Poems by {author} ({len(rows)} indexed):')
    return head + '\n' + '\n'.join(titles) + f'\n{url}\n' + ('المصدر: فهرس PoetryDB.' if ar else 'Source: PoetryDB title index.')

ROUTES = (
    ('nasa-small-body', small_body, 'NASA/JPL Small-Body Database'),
    ('emsc-quake', emsc_quake, 'EMSC Seismic Portal'),
    ('geonet-quakes', geonet_quakes, 'GeoNet'),
    ('uk-carbon-intensity', uk_carbon, 'National Grid ESO'),
    ('tfl-status', tfl_status, 'Transport for London'),
    ('mlb-team', mlb_team, 'MLB Stats API'),
    ('ice-and-fire-character', ice_fire_character, 'An API of Ice and Fire'),
    ('meal-recipe', meal_recipe, 'TheMealDB'),
    ('poetrydb-poems', poetrydb_poems, 'PoetryDB'),
)
