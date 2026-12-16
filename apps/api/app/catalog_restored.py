"""Restored bounded public reference lookups."""
from __future__ import annotations

import re

from app import public_provider_http
from app.catalog_common import clean, fail, need, num

def go_module(text: str) -> str | None:
    m = re.fullmatch(r'(go module|حزمة جو)\s*:\s*([a-z0-9][a-z0-9./~_-]{4,78})', text.strip(), re.I)
    if not m:
        return None
    ar, module = 'حزمة' in m[1], m[2]
    if '..' in module or module.endswith(('/', '.')) or '//' in module:
        return None
    try:
        row = public_provider_http.get(f'https://proxy.golang.org/{module}/@latest', {})
        need(isinstance(row, dict))
        version = row.get('Version')
        need(isinstance(version, str) and re.fullmatch(r'v[0-9][A-Za-z0-9.+-]{0,39}', version))
        stamp = row.get('Time')
        need(isinstance(stamp, str) and re.fullmatch(r'[0-9T:.Z+-]{16,32}', stamp))
    except (ValueError, TypeError):
        return fail(ar, 'ما قدرت أتأكد من هالحزمة من مرآة Go.', 'That Go module could not be verified on the Go module mirror.')
    line = (f'الحزمة {module}: أحدث إصدار {version}' if ar else f'{module}: latest {version}')
    return f'{line}\nhttps://pkg.go.dev/{module}\n' + ('المصدر: مرآة وحدات Go الرسمية.' if ar else 'Source: the Go module mirror.')


def homebrew_formula(text: str) -> str | None:
    m = re.fullmatch(r'(brew formula|صيغة هوم برو)\s*:\s*([a-z0-9][a-z0-9@.+-]{1,39})', text.strip(), re.I)
    if not m:
        return None
    ar, name = 'صيغة' in m[1], m[2]
    try:
        row = public_provider_http.get(f'https://formulae.brew.sh/api/formula/{name}.json', {})
        need(isinstance(row, dict) and row.get('name') == name)
        stable = (row.get('versions') or {}).get('stable') if isinstance(row.get('versions'), dict) else None
        need(isinstance(stable, str) and re.fullmatch(r'[A-Za-z0-9._+-]{1,40}', stable))
        license_id = clean(row.get('license'), 40)
    except (ValueError, TypeError):
        return fail(ar, 'ما قدرت أتأكد من هالصيغة من Homebrew.', 'That Homebrew formula could not be verified.')
    line = (f'{name}: الإصدار المستقر {stable}' + (f'، الرخصة {license_id}' if license_id else '') if ar else
            f'{name}: stable {stable}' + (f', license {license_id}' if license_id else ''))
    return f'{line}\nhttps://formulae.brew.sh/formula/{name}\n' + ('المصدر: Homebrew Formulae.' if ar else 'Source: Homebrew Formulae.')


def hex_package(text: str) -> str | None:
    m = re.fullmatch(r'(hex package|حزمة هكس)\s*:\s*([a-z0-9_]{2,40})', text.strip(), re.I)
    if not m:
        return None
    ar, name = 'حزمة' in m[1], m[2]
    try:
        row = public_provider_http.get(f'https://hex.pm/api/packages/{name}', {})
        need(isinstance(row, dict) and row.get('name') == name)
        releases = row.get('releases')
        need(isinstance(releases, list) and releases and isinstance(releases[0], dict))
        version = releases[0].get('version')
        need(isinstance(version, str) and re.fullmatch(r'[0-9][A-Za-z0-9.+-]{0,30}', version))
        downloads = num(row.get('downloads', {}).get('all', 0) if isinstance(row.get('downloads'), dict) else 0, 0, 1e13)
    except (ValueError, TypeError, IndexError):
        return fail(ar, 'ما قدرت أتأكد من هالحزمة من Hex.', 'That Hex package could not be verified.')
    line = (f'{name}: إصدار مدرج {version}، التنزيلات {downloads:,}' if ar else f'{name}: listed release {version}, downloads {downloads:,}')
    return f'{line}\nhttps://hex.pm/packages/{name}\n' + ('المصدر: Hex.pm.' if ar else 'Source: Hex.pm.')


def us_zipcode(text: str) -> str | None:
    m = re.fullmatch(r'(us zip|رمز بريدي أمريكي)\s*:\s*([0-9]{5})', text.strip(), re.I)
    if not m:
        return None
    ar, code = 'رمز' in m[1], m[2]
    try:
        row = public_provider_http.get(f'https://api.zippopotam.us/us/{code}', {})
        need(isinstance(row, dict) and row.get('post code') == code and isinstance(row.get('places'), list) and row['places'])
        place = row['places'][0]
        need(isinstance(place, dict))
        city = clean(place.get('place name'), 60)
        state = clean(place.get('state'), 40)
        need(bool(city) and bool(state))
    except (ValueError, TypeError, IndexError):
        return fail(ar, 'ما قدرت أتأكد من هالرمز البريدي.', 'That US ZIP code could not be verified.')
    line = (f'الرمز {code}: {city}، {state}' if ar else f'ZIP {code}: {city}, {state}')
    return f'{line}\nhttps://www.zippopotam.us/\n' + ('المصدر: Zippopotam.us.' if ar else 'Source: Zippopotam.us.')


def uk_postcode(text: str) -> str | None:
    m = re.fullmatch(r'(uk postcode|رمز بريدي بريطاني)\s*:\s*([A-Za-z0-9]{5,8})', text.strip(), re.I)
    if not m:
        return None
    ar, code = 'رمز' in m[1], m[2].upper()
    try:
        row = public_provider_http.get(f'https://api.postcodes.io/postcodes/{code}', {})
        need(isinstance(row, dict) and row.get('status') == 200 and isinstance(row.get('result'), dict))
        result = row['result']
        district = clean(result.get('admin_district'), 60)
        country = clean(result.get('country'), 40)
        postcode = clean(result.get('postcode'), 10)
        need(bool(postcode) and postcode.replace(' ', '').upper() == code and bool(country))
    except (ValueError, TypeError):
        return fail(ar, 'ما قدرت أتأكد من هالرمز البريدي البريطاني.', 'That UK postcode could not be verified.')
    line = (f'الرمز {postcode}: {district or "—"}، {country}' if ar else f'{postcode}: {district or "—"}, {country}')
    return f'{line}\nhttps://postcodes.io/\n' + ('المصدر: Postcodes.io (بيانات رسمية بريطانية).' if ar else 'Source: Postcodes.io official UK data.')


def metacpan_release(text: str) -> str | None:
    m = re.fullmatch(r'(cpan release|حزمة بيرل)\s*:\s*([A-Za-z][A-Za-z0-9-]{1,39})', text.strip(), re.I)
    if not m:
        return None
    ar, name = 'حزمة' in m[1], m[2]
    try:
        row = public_provider_http.get(f'https://fastapi.metacpan.org/v1/release/{name}', {})
        need(isinstance(row, dict) and isinstance(row.get('archive'), str) and row['archive'].startswith(name))
        abstract = clean(row.get('abstract'), 120)
        author = clean(row.get('author'), 30)
        need(bool(abstract))
    except (ValueError, TypeError):
        return fail(ar, 'ما قدرت أتأكد من هالحزمة من MetaCPAN.', 'That CPAN release could not be verified.')
    line = f'{name}: {abstract}' + (f' (by {author})' if author else '')
    return f'{line}\nhttps://metacpan.org/dist/{name}\n' + ('المصدر: MetaCPAN.' if ar else 'Source: MetaCPAN.')


def datamuse_words(text: str) -> str | None:
    m = re.fullmatch(r'(similar words|كلمات مشابهة)\s*:\s*([a-z][a-z-]{1,30})', text.strip(), re.I)
    if not m:
        return None
    ar, word = 'كلمات' in m[1], m[2]
    try:
        rows = public_provider_http.get('https://api.datamuse.com/words', {'ml': word, 'max': 3})
        need(isinstance(rows, list) and 1 <= len(rows) <= 3)
        words = [r.get('word') for r in rows if isinstance(r, dict)]
        need(words and all(isinstance(w, str) and re.fullmatch(r"[A-Za-z][A-Za-z '-]{0,40}", w) for w in words))
    except (ValueError, TypeError):
        return fail(ar, 'ما قدرت أجيب كلمات مشابهة هلّق.', 'Similar words are unavailable right now.')
    line = (f'كلمات بمعنى قريب من {word}: ' if ar else f'Words similar to {word}: ') + ', '.join(words)
    return f'{line}\nhttps://api.datamuse.com/\n' + ('المصدر: Datamuse (إنجليزي).' if ar else 'Source: Datamuse.')


ROUTES = (
    ('go-module-version', go_module, 'Go module mirror'),
    ('homebrew-formula', homebrew_formula, 'Homebrew Formulae'),
    ('hex-package', hex_package, 'Hex.pm'),
    ('us-zipcode', us_zipcode, 'Zippopotam.us'),
    ('uk-postcode', uk_postcode, 'Postcodes.io'),
    ('metacpan-release', metacpan_release, 'MetaCPAN'),
    ('datamuse-words', datamuse_words, 'Datamuse'),
)
