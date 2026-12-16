"""Historical lookup routes: public reference fields only."""
from __future__ import annotations

import re
from urllib.parse import quote

from app import public_provider_http
from app.catalog_common import clean, fail, need


def cocktail_recipe(text: str) -> str | None:
    m = re.fullmatch(r"(cocktail|كوكتيل)\s*:\s*([a-z][a-z '-]{1,34})", text.strip(), re.I)
    if not m:
        return None
    name = m[2].strip()
    try:
        data = public_provider_http.get('https://www.thecocktaildb.com/api/json/v1/1/search.php', {'s': name})
        need(isinstance(data, dict) and isinstance(data.get('drinks'), list))
        matched = [r for r in data['drinks'] if isinstance(r, dict) and clean(r.get('strDrink'), 45).casefold() == name.casefold()]
        need(len(matched) == 1)
        item = matched[0]
        ident = item.get('idDrink')
        need(isinstance(ident, str) and bool(re.fullmatch('[0-9]{4,8}', ident)))
        ingredients = [(clean(item.get(f'strMeasure{i}'), 32), clean(item.get(f'strIngredient{i}'), 48)) for i in range(1, 16)]
        ingredients = [f'{measure} {ingredient}'.strip() for measure, ingredient in ingredients if ingredient]
        need(bool(ingredients))
    except (ValueError, TypeError):
        return fail(m[1] == 'كوكتيل', 'ما قدرت أتأكد من هالوصفة.', 'That recipe could not be verified.')
    return f'{name.title()}: {", ".join(ingredients)}\nhttps://www.thecocktaildb.com/'


def rxnorm_drug(text: str) -> str | None:
    m = re.fullmatch(r'(rxnorm|دواء مرجعي)\s*:\s*([a-z][a-z0-9 -]{2,29})', text.strip(), re.I)
    if not m:
        return None
    ar, name = m[1] == 'دواء مرجعي', m[2].strip()
    try:
        row = public_provider_http.get('https://rxnav.nlm.nih.gov/REST/rxcui.json', {'name':name, 'search':0})
        need(isinstance(row, dict) and isinstance(row.get('idGroup'), dict))
        ids = row['idGroup'].get('rxnormId')
        need(isinstance(ids, list) and 1 <= len(ids) <= 10 and all(isinstance(i, str) and re.fullmatch('[1-9][0-9]{0,9}', i) for i in ids))
    except (ValueError, TypeError):
        return fail(ar, 'ما قدرت أتأكد من معرّف هالدواء بـ RxNorm.', 'That drug identifier could not be verified in RxNorm.')
    note = 'معرّف مرجعي فقط، مو معلومة علاج أو جرعة.' if ar else 'Reference identifier only, not treatment or dosing advice.'
    return f'{name}: RxNorm {", ".join(ids)}\nhttps://mor.nlm.nih.gov/RxNav/\n{note}'


def pubmed_article(text: str) -> str | None:
    m = re.fullmatch(r'(pubmed|مقال ببميد)\s*:\s*([1-9][0-9]{0,8})', text.strip(), re.I)
    if not m:
        return None
    ar, pmid = m[1] == 'مقال ببميد', m[2]
    try:
        row = public_provider_http.get('https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi', {'db':'pubmed','id':pmid,'retmode':'json'})
        need(isinstance(row, dict) and isinstance(row.get('result'), dict))
        result = row['result']
        item = result.get(pmid)
        need(result.get('uids') == [pmid] and isinstance(item, dict) and item.get('uid') == pmid)
        title = clean(item.get('title'), 200)
        pubdate = item.get('pubdate')
        need(bool(title) and isinstance(pubdate, str) and bool(re.match(r'[0-9]{4}(?:\s|$)', pubdate)))
    except (ValueError, TypeError):
        return fail(ar, 'ما قدرت أتأكد من مرجع هالمقال بـ PubMed.', 'That article citation could not be verified in PubMed.')
    note = 'عنوان وتاريخ النشر فقط، مو نص المقال أو توصية طبية.' if ar else 'Citation only, not the article text or medical advice.'
    return f'{title} ({pubdate[:4]})\nhttps://pubmed.ncbi.nlm.nih.gov/{pmid}/\n{note}'


_FLOOD_LEVELS = {1:'Severe flood warning', 2:'Flood warning', 3:'Flood alert', 4:'Warning no longer in force'}


def england_floods(text: str) -> str | None:
    if not re.fullmatch(r'(england floods|فيضانات إنكلترا|فيضانات انكلترا)[؟?]?', text.strip(), re.I):
        return None
    ar = 'فيضانات' in text
    try:
        row = public_provider_http.get('https://environment.data.gov.uk/flood-monitoring/id/floods', {})
        need(isinstance(row, dict) and isinstance(row.get('items'), list) and len(row['items']) <= 500)
        counts = dict.fromkeys(_FLOOD_LEVELS, 0)
        for item in row['items']:
            need(isinstance(item, dict))
            level = item.get('severityLevel')
            need(type(level) is int and level in counts and item.get('severity') == _FLOOD_LEVELS[level])
            counts[level] += 1
    except (ValueError, TypeError):
        return fail(ar, 'ما قدرت أتأكد من نشرة الفيضانات هلّق. افحص الموقع الرسمي.', 'Flood bulletin unavailable. Use the official flood service.')
    detail = (f"نشرة إنكلترا: {counts[1]} تحذير شديد، {counts[2]} تحذير، {counts[3]} تنبيه." if ar else
              f"England bulletin: {counts[1]} severe warnings, {counts[2]} warnings, {counts[3]} alerts.")
    caveat = 'للخطر المحلي والإرشادات اتبع خدمة التحذير الرسمية.' if ar else 'Use the official service for local risk and instructions.'
    return f'{detail}\nhttps://check-for-flooding.service.gov.uk/\n{caveat}'


_JPS = 'The Holy Scriptures: A New Translation (JPS 1917)'


def sefaria_text(text: str) -> str | None:
    m = re.fullmatch(r'(sefaria text|نص تراثي يهودي)\s*:\s*([A-Za-z]{2,22})\.([1-9][0-9]{0,2})\.([1-9][0-9]{0,2})', text.strip(), re.I)
    if not m:
        return None
    ref = f'{m[2]}.{m[3]}.{m[4]}'
    try:
        row = public_provider_http.get(f'https://www.sefaria.org/api/v3/texts/{ref}', {'version':'english|' + _JPS})
        need(isinstance(row, dict) and isinstance(row.get('ref'), str) and row['ref'].casefold() == f'{m[2]} {m[3]}:{m[4]}'.casefold())
        need(row.get('sections') == row.get('toSections') == [m[3], m[4]])
        versions = row.get('versions')
        need(isinstance(versions, list) and len(versions) == 1 and isinstance(versions[0], dict))
        version = versions[0]
        need(version.get('versionTitle') == _JPS and version.get('license') == 'Public Domain')
        passage = clean(version.get('text'), 360)
        need(bool(passage))
    except (ValueError, TypeError):
        return fail(m[1] == 'نص تراثي يهودي', 'ما قدرت أتأكد من هالآية بنسخة Sefaria المحددة.', 'That verse was not verified in the selected Sefaria edition.')
    return f'{row["ref"]}: {passage}\nhttps://www.sefaria.org/{ref}\nJPS 1917 (public domain).'


def bible_verse(text: str) -> str | None:
    m = re.fullmatch(r'(bible verse|آية إنجيلية)\s*:\s*((?:[123] )?[a-zA-Z]+(?: [a-zA-Z]+){0,2}) ([1-9][0-9]{0,2}):([1-9][0-9]{0,2})', text.strip(), re.I)
    if not m:
        return None
    ref = f'{m[2]} {m[3]}:{m[4]}'
    try:
        row = public_provider_http.get(f'https://bible-api.com/{quote(ref,safe="")}', {'translation':'web'})
        need(isinstance(row, dict) and row.get('translation_id') == 'web' and isinstance(row.get('reference'), str) and row['reference'].casefold() == ref.casefold())
        verses = row.get('verses')
        need(isinstance(verses, list) and len(verses) == 1 and isinstance(verses[0], dict))
        verse = verses[0]
        need(verse.get('chapter') == int(m[3]) and verse.get('verse') == int(m[4]))
        passage = clean(verse.get('text'), 360)
        need(bool(passage))
    except (ValueError, TypeError):
        return fail(m[1] == 'آية إنجيلية', 'ما قدرت أتأكد من هالآية.', 'That verse could not be verified.')
    return f'{row["reference"]}: {passage}\nhttps://bible-api.com/\nWorld English Bible (public domain).'


ROUTES = (
    ('cocktail-recipe', cocktail_recipe, 'TheCocktailDB'),
    ('rxnorm-drug', rxnorm_drug, 'RxNorm'),
    ('pubmed-article', pubmed_article, 'PubMed'),
    ('england-floods', england_floods, 'UK Environment Agency'),
    ('sefaria-text', sefaria_text, 'Sefaria'),
    ('bible-verse', bible_verse, 'Bible-API'),
)
