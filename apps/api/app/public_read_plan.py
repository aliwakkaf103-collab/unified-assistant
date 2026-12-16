"""Deterministic, bounded connector-first routing for the public-read rehearsal."""
from dataclasses import dataclass
from enum import Enum
import re
import unicodedata

DOCS = 'https://playwright.dev/docs/test-assertions'
_TAG = '0.115.0'
RELEASE_API = f'https://api.github.com/repos/fastapi/fastapi/releases/tags/{_TAG}'
_RELEASE_WEB = f'https://github.com/fastapi/fastapi/releases/tag/{_TAG}'
_RELEASE_FORMS = (
    r'(?:can you |could you |please )?(?:check|look up|verify|find|get) (?:the )?(?:public )?(?:github )?release (?:for|of) fastapi 0\.115\.0(?: on github)?',
    r'(?:can you |could you |please )?(?:check|look up|verify|find|get) (?:the )?fastapi 0\.115\.0 (?:public )?release(?: on github)?',
    r'(?:فيك |ممكن |بدي )?(?:تتاكدلي|تتاكد لي|تتاكد|اتحقق|تشيك|شيك|تجيبلي|جيبلي|شوفلي|تحقق من) (?:من )?(?:اصدار|نسخة) fastapi 0\.115\.0 (?:ع |على |عند )?(?:غيت هاب|جيت هاب|github)',
)
_TARGET = r'(?:https://)?' + re.escape(DOCS.removeprefix('https://')) + r'/?'
_DOC_FORMS = (
    rf'(?:can you |could you |please )?(?:open|visit|read) {_TARGET} (?:and )?(?:tell me|give me|read|check) (?:its |the )?(?:page )?title',
    rf'(?:what is|what\x27s) the (?:page )?title (?:at|of|on) {_TARGET}',
    rf'(?:فيك |ممكن )?(?:تفتح|افتح|افتحي|تفوت ع|فوت ع) {_TARGET} (?:وتقلي|وقلي|وقل لي|وتقل لي|وتجيبلي) (?:شو )?عنوان الصفحة',
    rf'(?:شو |ايش )?عنوان (?:الصفحة |صفحة )?(?:ع |على |تبع )?{_TARGET}',
)


class Route(str,Enum):
    CONNECTOR='connector'
    BROWSER='browser'
    HOLD='hold'


@dataclass(frozen=True)
class Plan:
    route: Route
    ar: bool
    reason: str = ''


@dataclass(frozen=True)
class ReleaseFixture:
    """Available local connector data. No socket, credentials or mutable account."""
    record: str | None

    def read(self,url,params):
        if url!=RELEASE_API or params!={} or self.record is None:
            raise ValueError('Exact public release fixture unavailable')
        return {'tag_name':_TAG,'draft':False,'name':self.record,'html_url':_RELEASE_WEB}


def _clean(text: str) -> str:
    return ' '.join(''.join(c for c in text.lower() if unicodedata.category(c)!='Mn').split()).translate(
        str.maketrans({'أ':'ا','إ':'ا','آ':'ا','’':"'"})).rstrip('؟?! .')


def select(text: str, *, connector: bool, browser: bool) -> Plan | None:
    """Only use browser on an independently approved exact read, never provider failure."""
    clean=_clean(text)
    ar=bool(re.search('[\u0600-\u06ff]',clean))
    identified_release=any(re.fullmatch(pattern,clean) for pattern in _RELEASE_FORMS)
    identified_doc=any(re.fullmatch(pattern,clean) for pattern in _DOC_FORMS)
    if '\n' not in text and '\r' not in text and len(text)<=220:
        # A matching connector is authoritative for its operation. A missing or
        # denied known connector is a hold, not a browser invitation.
        if identified_release:
            return Plan(Route.CONNECTOR if connector else Route.HOLD,ar,'connector_unavailable' if not connector else '')
        if identified_doc:
            return Plan(Route.BROWSER if browser else Route.HOLD,ar,'browser_denied' if not browser else '')
    if (identified_doc or identified_release or re.search(r'https?://|playwright\.dev/|\bfastapi\b|github|غيت هاب|جيت هاب',clean)
            or re.match(r'(?:open|visit|browse|fetch|read|افتح|افتحي|فوت ع)\b',clean)):
        return Plan(Route.HOLD,ar,'unapproved_target_or_operation')
    return None  # Non-lookup conversation remains normal chat.
