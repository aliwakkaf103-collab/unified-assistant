"""Additional low-scope public registries, with metadata-only outputs."""
from __future__ import annotations

import re
from datetime import datetime

from app import public_provider_http
from app.catalog_common import clean,fail,need


def hubeau_station(text: str) -> str | None:
    m=re.fullmatch(r'(hubeau station|محطة رصد نهر فرنسية)\s*:\s*([a-z][0-9]{9})',text.strip(),re.I)
    if not m:
        return None
    ar=m[1].startswith('محطة'); station=m[2].upper()
    source='https://hubeau.eaufrance.fr/api/v2/hydrometrie/referentiel/stations'
    try:
        row=public_provider_http.get(source,{'code_station':station,'size':1})
        need(isinstance(row,dict) and row.get('count')==1 and isinstance(row.get('data'),list) and len(row['data'])==1 and isinstance(row['data'][0],dict))
        item=row['data'][0]
        need(item.get('code_station')==station and type(item.get('en_service')) is bool)
        title=clean(item.get('libelle_station'),100)
        need(bool(title))
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من سجل هالمحطة على Hub’Eau.', 'That river station record could not be verified in Hub’Eau.')
    state=('بالخدمة' if item['en_service'] else 'خارج الخدمة') if ar else ('listed in service' if item['en_service'] else 'listed out of service')
    note='سجل المحطة فقط، مو قياس لنهر أو تحذير فيضان.' if ar else 'Station register only, not a river measurement or flood alert.'
    return f'{title} ({station}): {state}.\n{source}?code_station={station}&size=1\n{note}'


def apple_album_metadata(text: str) -> str | None:
    m=re.fullmatch(r'(apple us album|ألبوم آبل بالسجل الأميركي)\s*:\s*([1-9][0-9]{2,12})',text.strip(),re.I)
    if not m:
        return None
    ar=m[1].startswith('ألبوم');ident=m[2]
    source='https://itunes.apple.com/lookup'
    try:
        row=public_provider_http.get(source,{'id':ident,'entity':'album','country':'us'})
        need(isinstance(row,dict) and row.get('resultCount')==1 and isinstance(row.get('results'),list) and len(row['results'])==1 and isinstance(row['results'][0],dict))
        item=row['results'][0]
        need(str(item.get('collectionId'))==ident and item.get('collectionType')=='Album' and item.get('wrapperType')=='collection' and item.get('country')=='USA')
        label=clean(item.get('collectionName'),105); timestamp=item.get('releaseDate')
        need(bool(label) and isinstance(timestamp,str) and bool(re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z',timestamp)))
        stamp=datetime.fromisoformat(timestamp.replace('Z','+00:00')).date()
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من هالألبوم بسجل آبل الأميركي.', 'That album could not be verified in Apple’s U.S. catalog.')
    note='بيانات من السجل الأميركي. مو تأكيد للتشغيل أو السعر ببلدك.' if ar else 'U.S. catalog metadata, not price or availability in your country.'
    return f'{label} ({stamp})\n{source}?id={ident}&entity=album&country=us\n{note}'


def cran_package_metadata(text: str) -> str | None:
    m=re.fullmatch(r'(cran package|حزمة كران)\s*:\s*([A-Za-z][A-Za-z0-9.]{1,39})',text.strip(),re.I)
    if not m:
        return None
    ar=m[1].startswith('حزمة'); key=m[2]
    path=f'https://cran.r-project.org/web/packages/{key}/DESCRIPTION'
    try:
        need('..' not in key and not key.endswith('.'))
        row=public_provider_http.get(path,{},text=True)
        need(isinstance(row,str) and 1<=len(row)<=64000)
        fields={}
        for match in re.finditer(r'^(Package|Version|License):[ \t]*([^\r\n]+)$',row,re.M):
            field=match[1]
            need(field not in fields)
            fields[field]=match[2].strip()
        need(fields.get('Package')==key and bool(re.fullmatch(r'[0-9]+(?:[.-][0-9]+){1,5}',fields.get('Version',''))))
        license_tag=clean(fields.get('License'),90)
        need(bool(license_tag))
    except (ValueError,TypeError):
        return fail(ar,'ما قدرت أتأكد من الحزمة على سجل CRAN.', 'That package could not be verified in the official CRAN catalog.')
    note='بيانات الحزمة فقط، ما نزلنا أو شغّلنا شي.' if ar else 'Package metadata only, no download or execution.'
    return f'{key} {fields["Version"]}: {license_tag}\n{path}\n{note}'


ROUTES=(
    ('hubeau-station',hubeau_station,'Hub’Eau hydrometry register'),
    ('apple-us-album',apple_album_metadata,'Apple U.S. catalog'),
    ('cran-package',cran_package_metadata,'CRAN'),
)
