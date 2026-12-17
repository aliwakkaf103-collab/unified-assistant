"""One Swiss public library OAI record; never fetch images, scans or book text."""
from __future__ import annotations

import re
from xml.etree import ElementTree

from app import public_provider_http
from app.catalog_common import fail, need

_SOURCE = 'https://www.e-rara.ch/oai/'
_REFERENCE = 'https://www.e-rara.ch/zut/content/titleinfo/620571'
_QUERY = {'verb': 'GetRecord', 'metadataPrefix': 'oai_dc', 'identifier': '620571'}
_NS = {'o': 'http://www.openarchives.org/OAI/2.0/', 'od': 'http://www.openarchives.org/OAI/2.0/oai_dc/',
       'dc': 'http://purl.org/dc/elements/1.1/'}
_PATTERN = re.compile(r'(e-rara lalande astronomy reference|مرجع لالاند للفلك من إي رارا)[؟?]?', re.I)
_TITLE = 'Astronomie'
_AUTHOR = 'Lalande, Joseph Jérôme Le Français de'
_DOI = '10.3931/e-rara-1931'


def erara_lalande_astronomy_reference(text: str) -> str | None:
    if not _PATTERN.fullmatch(text.strip()):
        return None
    ar = bool(re.search(r'[\u0600-\u06ff]', text))
    try:
        xml = public_provider_http.get(_SOURCE, dict(_QUERY), text=True)
        need(isinstance(xml, str) and 0 < len(xml) < 16_000 and not re.search(r'<!\s*(DOCTYPE|ENTITY)\b', xml, re.I))
        root = ElementTree.fromstring(xml)
        need(root.tag == f'{{{_NS["o"]}}}OAI-PMH' and not root.findall('o:error', _NS))
        requests = root.findall('o:request', _NS)
        need(len(requests) == 1 and requests[0].attrib == _QUERY and requests[0].text == _SOURCE)
        records = root.findall('o:GetRecord/o:record', _NS)
        need(len(records) == 1)
        record = records[0]
        header = record.findall('o:header', _NS)
        need(len(header) == 1 and 'status' not in header[0].attrib)
        need([element.text for element in header[0].findall('o:identifier', _NS)] == ['oai:www.e-rara.ch:620571'])
        metadata = record.findall('o:metadata/od:dc', _NS)
        need(len(metadata) == 1)
        dc = metadata[0]
        need([e.text for e in dc.findall('dc:title', _NS)] == [_TITLE])
        need([e.text for e in dc.findall('dc:creator', _NS)] == [_AUTHOR])
        need([e.text for e in dc.findall('dc:identifier', _NS)].count(f'doi:{_DOI}') == 1)
    except (ValueError, TypeError, ElementTree.ParseError):
        return fail(ar, 'ما قدرت أتأكد من سجل كتاب الفلك للالاند بمكتبة إي رارا.',
                    'The e-rara catalog entry for Lalande’s astronomy book could not be verified.')
    note = ('بيانات الفهرس فقط؛ ما نزلت نسخ أو نص الكتاب.' if ar else 'Catalog metadata only; no scans or book text downloaded.')
    return f'{_TITLE} | {_AUTHOR} | DOI {_DOI}\n{_REFERENCE}\n{note}'


ROUTES = (('erara-lalande-astronomy-reference', erara_lalande_astronomy_reference, 'Swiss e-rara catalog'),)
