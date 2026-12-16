"""Bounded title validation for fixed public reference pages."""
from __future__ import annotations

from html.parser import HTMLParser
import re

from app import public_provider_http
from app.catalog_common import clean,fail,need


class _PageTitles(HTMLParser):
    """Read completed head titles as data; do not run scripts or fetch links."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.in_head=False
        self.current=None
        self.titles=[]
        self.og_urls=[]

    def handle_starttag(self,tag,attrs):
        if tag=='head':
            self.in_head=True
        elif tag=='title' and self.in_head and self.current is None:
            self.current=[]
        elif tag=='meta' and self.in_head:
            props=[v for k,v in attrs if k=='property']
            if 'og:url' in props:
                values=[v for k,v in attrs if k=='content']
                self.og_urls.append(values[0] if len(props)==1 and len(values)==1 else None)

    def handle_endtag(self,tag):
        if tag=='head':
            self.in_head=False
            self.current=None
        elif tag=='title' and self.current is not None:
            self.titles.append(''.join(self.current))
            self.current=None

    def handle_data(self,value):
        if self.current is not None:
            self.current.append(value)


def exact_page_title(url: str,expected: str, *, expected_og_url: str | None = None) -> bool:
    raw=public_provider_http.get(url,{},text=True)
    need(isinstance(raw,str) and len(raw)<=225000)
    p=_PageTitles()
    try:
        p.feed(raw)
        p.close()
    except (ValueError,AssertionError):
        raise ValueError('The page title could not be parsed.') from None
    return (p.current is None and len(p.titles)==1 and clean(p.titles[0],180)==expected
            and (expected_og_url is None or p.og_urls==[expected_og_url]))


def fixed_document_reference(text: str, pattern: str, url: str, title: str, label: str, *, expected_og_url: str | None = None) -> str | None:
    if not re.fullmatch(pattern+r'[؟?]?',text.strip(),re.I):
        return None
    ar=bool(re.search(r'[\u0600-\u06ff]',text))
    try:
        need(exact_page_title(url,title,expected_og_url=expected_og_url))
    except (TypeError,ValueError):
        return fail(ar,'ما قدرت أتأكد من صفحة التوثيق الرسمية.', 'The official documentation page could not be verified.')
    return f'{label}\n{url}'
