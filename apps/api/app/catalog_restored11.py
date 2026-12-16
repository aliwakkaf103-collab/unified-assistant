"""Reviewed public registry and reference restorations, wave 11."""
from __future__ import annotations
import re
from app import public_provider_http
from app.catalog_common import clean, fail, need, num

def hackage_package(text: str) -> str | None:
    m = re.fullmatch(r'(hackage package|حزمة هاكل)\s*:\s*([a-z0-9][a-z0-9-]{1,39})', text.strip(), re.I)
    if not m:
        return None
    ar, name = 'حزمة' in m[1], m[2]
    try:
        row = public_provider_http.get(f'https://hackage.haskell.org/package/{name}/preferred', {})
        need(isinstance(row, dict) and isinstance(row.get('normal-version'), list) and row['normal-version'])
        versions = row['normal-version']
        need(all(isinstance(v, str) and len(v) <= 24 and re.fullmatch(r'[0-9]+(?:[.][0-9]+){1,6}', v) for v in versions))
        latest = max(versions, key=lambda part: tuple(int(i) for i in part.split('.')))
    except (ValueError, TypeError, AttributeError, KeyError):
        return fail(ar, 'ما قدرت أتأكد من هالحزمة من Hackage.', 'That Hackage package could not be verified.')
    line = (f'{name}: أحدث إصدار مفضل {latest}' if ar else f'{name}: latest preferred {latest}')
    return f'{line}\nhttps://hackage.haskell.org/package/{name}\n' + ('المصدر: Hackage.' if ar else 'Source: Hackage.')


def dockerhub_tag(text: str) -> str | None:
    m = re.fullmatch(r'(docker tag|صورة دوكر)\s*:\s*([a-z0-9][a-z0-9-]{1,39})', text.strip(), re.I)
    if not m:
        return None
    ar, name = 'صورة' in m[1], m[2]
    try:
        row = public_provider_http.get(f'https://hub.docker.com/v2/repositories/library/{name}/tags/latest', {})
        need(isinstance(row, dict) and isinstance(row.get('images'), list) and row['images'])
        digests = [i.get('digest') for i in row['images'] if isinstance(i, dict)]
        need(digests and all(isinstance(d, str) and re.fullmatch(r'sha256:[0-9a-f]{64}', d) for d in digests))
        archs = sorted({clean(i.get('architecture'), 12) for i in row['images'] if isinstance(i, dict)})
    except (ValueError, TypeError, AttributeError, KeyError):
        return fail(ar, 'ما قدرت أتأكد من هالصورة من Docker Hub.', 'That Docker Hub tag could not be verified.')
    line = (f'library/{name}:latest — المعماريات: {", ".join(a for a in archs if a)}' if ar else
            f'library/{name}:latest — architectures: {", ".join(a for a in archs if a)}')
    return f'{line}\nhttps://hub.docker.com/_/{name}\n' + ('المصدر: Docker Hub الرسمي.' if ar else 'Source: Docker Hub official images.')


def npm_package(text: str) -> str | None:
    m = re.fullmatch(r'(npm package|حزمة ان بي ام)\s*:\s*([a-z0-9][a-z0-9._~-]{1,59})', text.strip(), re.I)
    if not m:
        return None
    ar, name = 'حزمة' in m[1], m[2]
    if '..' in name:
        return None
    try:
        row = public_provider_http.get(f'https://registry.npmjs.org/{name}/latest', {})
        need(isinstance(row, dict) and row.get('name') == name)
        version = row.get('version')
        need(isinstance(version, str) and re.fullmatch(r'[0-9][A-Za-z0-9.+-]{0,30}', version))
        license_id = clean(row.get('license'), 40)
    except (ValueError, TypeError, AttributeError, KeyError):
        return fail(ar, 'ما قدرت أتأكد من هالحزمة من npm.', 'That npm package could not be verified.')
    line = (f'{name}: أحدث إصدار {version}' + (f'، الرخصة {license_id}' if license_id else '') if ar else
            f'{name}: latest {version}' + (f', license {license_id}' if license_id else ''))
    return f'{line}\nhttps://www.npmjs.com/package/{name}\n' + ('المصدر: سجل npm.' if ar else 'Source: the npm registry.')


def vam_object(text: str) -> str | None:
    m = re.fullmatch(r'(vam object|قطعة متحف لندن)\s*:\s*([A-Z0-9]{4,12})', text.strip(), re.I)
    if not m:
        return None
    ar, ident = 'قطعة' in m[1], m[2].upper()
    try:
        row = public_provider_http.get(f'https://api.vam.ac.uk/v2/object/{ident}', {})
        need(isinstance(row, dict) and isinstance(row.get('record'), dict))
        record = row['record']
        need(record.get('systemNumber') == ident)
        title = clean(record.get('_primaryTitle'), 120) or clean(record.get('objectType'), 60)
        maker = clean((record.get('_primaryMaker') or {}).get('name'), 80) if isinstance(record.get('_primaryMaker'), dict) else ''
        need(bool(title))
    except (ValueError, TypeError, AttributeError, KeyError):
        return fail(ar, 'ما قدرت أتأكد من هالقطعة بمتحف V&A.', 'That object could not be verified at the V&A.')
    line = f'{title}' + (f' — {maker}' if maker else '')
    return f'{line}\nhttps://collections.vam.ac.uk/item/{ident}\n' + ('المصدر: متحف فيكتوريا وألبرت.' if ar else 'Source: the Victoria & Albert Museum.')


def _term(text, regex):
    if len(text) > 110:
        return None
    return re.fullmatch(regex, text.strip().rstrip('؟?').strip(), re.I)


def clojars(text):
    m = _term(text, r'(clojars artifact|حزمة كلوجرز)\s*:\s*([a-z0-9][a-z0-9.-]{1,39})')
    if not m or '..' in m[2]:
        return None
    name = m[2].lower()
    url = f'https://clojars.org/api/artifacts/{name}'
    try:
        row = public_provider_http.get(url,{})
        need(isinstance(row,dict) and row.get('jar_name') == name and row.get('group_name') == name)
        v = row.get('latest_version')
        need(isinstance(v,str) and re.fullmatch(r'[0-9][A-Za-z0-9.+-]{0,30}',v))
        downloads=num(row.get('downloads'),0,10**13)
    except (ValueError,TypeError):
        return fail('حزمة' in m[1],'ما قدرت أتأكد من الحزمة.','The Clojars artifact could not be verified.')
    line=f'{name}: الإصدار {v}، التنزيلات {downloads:,}' if 'حزمة' in m[1] else f'{name}: listed version {v}, downloads {downloads:,}'
    return f'{line}\n{url}'


def ibge(text):
    m = _term(text,r'(brazil state|ولاية برازيلية)\s*:\s*([1-9][0-9]?)')
    if not m:
        return None
    url=f'https://servicodados.ibge.gov.br/api/v1/localidades/estados/{m[2]}'
    try:
        row=public_provider_http.get(url,{})
        need(isinstance(row,dict) and type(row.get('id')) is int and row['id']==int(m[2]))
        name, abbrev = clean(row.get('nome'),70), row.get('sigla')
        need(bool(name) and isinstance(abbrev,str) and re.fullmatch(r'[A-Z]{2}',abbrev))
    except (ValueError,TypeError):
        return fail('ولاية' in m[1],'ما قدرت أتأكد من هالولاية.','That Brazilian state could not be verified.')
    return f'{name} ({abbrev})\n{url}'


def openalex(text):
    m = _term(text,r'(openalex work|بحث أكاديمي)\s*:\s*(W[1-9][0-9]{5,11})')
    if not m:
        return None
    ident=m[2].upper()
    try:
        row=public_provider_http.get(f'https://api.openalex.org/works/{ident}',{})
        need(isinstance(row,dict) and row.get('id') == f'https://openalex.org/{ident}')
        title, year=clean(row.get('display_name'),180),row.get('publication_year')
        need(bool(title) and type(year) is int and 1500 <= year <= 2100)
    except (ValueError,TypeError):
        return fail('بحث' in m[1],'ما قدرت أتأكد من المرجع.','That OpenAlex reference could not be verified.')
    return f'{title} ({year})\nhttps://openalex.org/{ident}'


def wiktionary(text):
    m = _term(text,r'(wiktionary entry|معنى كلمة)\s*:\s*([a-z][a-z-]{1,29})')
    if not m:
        return None
    word=m[2].lower()
    try:
        row=public_provider_http.get(f'https://en.wiktionary.org/api/rest_v1/page/definition/{word}',{})
        need(isinstance(row,dict) and isinstance(en:=row.get('en'),list))
        shapes=(entry for entry in en[:10] if isinstance(entry,dict) and isinstance(entry.get('definitions'),list))
        definition=next((value for entry in shapes for item in entry['definitions'][:20]
                         if isinstance(item,dict) and (value:=clean(item.get('definition'),220))), '')
        need(bool(definition))
    except (ValueError,TypeError):
        return fail('معنى' in m[1],'ما لقيت معنى موثّق بهالمصدر.','No verified Wiktionary definition found.')
    return f'{word}: {definition}\nhttps://en.wiktionary.org/wiki/{word}'


def xkcd(text):
    m = _term(text,r'(xkcd|أحدث كوميك|احدث كوميك)')
    if not m:
        return None
    try:
        row=public_provider_http.get('https://xkcd.com/info.0.json',{})
        need(isinstance(row,dict) and type(n:=row.get('num')) is int and 1<=n<=100000)
        title=clean(row.get('safe_title') or row.get('title'),120)
        need(bool(title))
    except (ValueError,TypeError):
        return fail('كوميك' in m[1],'ما قدرت أتأكد من آخر كوميك.','The latest xkcd record could not be verified.')
    return f'xkcd #{n}: {title}\nhttps://xkcd.com/{n}/'


ROUTES = (
    ('hackage-package', hackage_package, 'Hackage'),
    ('dockerhub-tag', dockerhub_tag, 'Docker Hub'),
    ('npm-package-version', npm_package, 'npm Registry'),
    ('vam-object', vam_object, 'Victoria & Albert Museum'),
    ('clojars-artifact', clojars, 'Clojars'),
    ('brazil-state', ibge, 'IBGE'),
    ('openalex-work', openalex, 'OpenAlex'),
    ('wiktionary-entry', wiktionary, 'English Wiktionary'),
    ('xkcd-comic', xkcd, 'xkcd'),
)
