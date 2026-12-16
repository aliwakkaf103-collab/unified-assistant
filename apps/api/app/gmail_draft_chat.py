"""Shared web/Telegram entry for a local-only draft preview fixture.

Disabled in a normal app and unconditionally disabled on staging/production.
The explicit review transaction and provider adapters are not called from chat.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import os
import re
import time
from typing import TYPE_CHECKING
from uuid import uuid4

from app.config import settings
from app.gmail_draft_journey import Binding, Intent, Preview, Readiness, choose_route, is_mailbox, preview, recognize, validated_draft
from app.gmail_draft_review import open_review

if TYPE_CHECKING:
    from app.gmail_draft_local_save import LocalDraftMailbox

APPROVAL_MARK = 'local_gmail_draft_approval'
HISTORY_MARK = 'local_gmail_draft_preview'
HISTORY_PLACEHOLDER = '[Local Gmail draft rehearsal content omitted from model history.]'


@dataclass(frozen=True)
class LocalPreviewFixture:
    tenant_id: str
    user_id: str
    account_id: str
    account_address: str
    connector: Readiness
    browser: Readiness
    browser_permitted: bool
    mailbox: LocalDraftMailbox | None = None
    telegram_bot_id: int | None = None

    def __post_init__(self):
        if not is_mailbox(self.account_address) or not self.account_address.endswith('.invalid'):
            raise ValueError('The local preview only accepts an inert fixture mailbox')


def configured_fixture(request, ctx) -> LocalPreviewFixture | None:
    if request is None or os.getenv('APP_ENV',settings.app_env).lower() not in {'development','test'}:
        return None
    app = request.scope.get('app')
    value = getattr(getattr(app,'state',None),'gmail_draft_preview_fixture',None)
    if type(value) is not LocalPreviewFixture or (value.tenant_id,value.user_id) != (ctx.tenant_id,ctx.user_id):
        return None
    return value


def action_intent(request, ctx, text: str, *, direct_owner_text: bool) -> Intent | None:
    if not configured_fixture(request,ctx):
        return None
    intent = recognize(text,direct_owner_text=direct_owner_text)
    return intent if intent in {Intent.GMAIL_DRAFT,Intent.UNSUPPORTED,Intent.UNTRUSTED} else None


_HEADER = re.compile(r'^(to|recipient|إلى|الى|المستلم|subject|الموضوع|العنوان|body|النص)[ \t]*:[ \t]*',re.I)
_KEYS = {'to':'recipient','recipient':'recipient','إلى':'recipient','الى':'recipient','المستلم':'recipient',
         'subject':'subject','الموضوع':'subject','العنوان':'subject','body':'body','النص':'body'}


def _fields(text: str) -> dict[str,str]:
    """Accept explicitly supplied fields, not addresses or instructions in copied prose."""
    parts = text.split('\n')
    fields = {}
    for idx,line in enumerate(parts[1:],1):
        found = _HEADER.match(line)
        if found:
            key = _KEYS[found.group(1).lower()]
            if key in fields:
                raise ValueError('duplicate field')
            fields[key] = line[found.end():]
            if key == 'body':
                if idx + 1 < len(parts):
                    fields[key] += '\n' + '\n'.join(parts[idx + 1:])
                break
        elif line.strip():
            raise ValueError('ambiguous field')
    return fields


def _context_id(request, linked_chat: str | None) -> str | None:
    if linked_chat:
        return 'telegram:' + linked_chat
    # Authentication has already verified this token before the web endpoint.
    auth = request.headers.get('Authorization','')
    token = auth[7:].strip() if auth.lower().startswith('bearer ') else request.cookies.get('ai_access_token','')
    if not token:
        return None
    return 'web:' + sha256(token.encode()).hexdigest()


@dataclass(frozen=True)
class ChatPreview:
    reply: str
    review_id: str = ''
    route: str = ''
    action_enabled: bool = False


def prepare_chat_preview(conn, request, ctx, conversation_id: str, message_id: str, text: str,
                         *, direct_owner_text: bool, linked_chat: str | None, has_attachments: bool) -> ChatPreview | None:
    chosen = configured_fixture(request,ctx)
    intent = action_intent(request,ctx,text,direct_owner_text=direct_owner_text and not has_attachments)
    if chosen is None or intent is None:
        return None
    from app.answer_quality import is_arabic
    from app.gmail_draft_local_save import LocalDraftMailbox

    ar = is_arabic(text.split('\n',1)[0])
    if intent is Intent.UNTRUSTED:
        return ChatPreview('ما رح أستخدم نص منقول أو مرفق. اكتبلي طلب المسودة برسالة مباشرة.' if ar else
                           'Nothing saved. Type the draft request as your own direct message, without an attachment.')
    if intent is Intent.UNSUPPORTED:
        return ChatPreview('هالتجربة بتحضّر مسودة بس، وما بتبعت شي.' if ar else 'This rehearsal only prepares a draft. It never sends.')
    try:
        fields = _fields(text)
        if set(fields) != {'recipient','subject','body'}:
            raise ValueError('missing field')
        data = validated_draft(fields['recipient'],fields['subject'],fields['body'])
    except ValueError:
        return ChatPreview('لمين بدك المسودة؟ ابعتلي عنوان البريد والموضوع والنص اللي بدك ياه. ما حفظت شي لسا.' if ar else
                           'Who is the draft for? Give me the recipient address, subject and text. Nothing has been saved.')
    if not data.recipient.endswith('.invalid'):
        return ChatPreview('للتجربة المحلية، منستخدم بس عنوان بريد تجريبي. ما حفظت شي.' if ar else
                           'Use an inert test address for this local rehearsal. Nothing has been saved.')
    route = choose_route(chosen.connector,chosen.browser,browser_permitted=chosen.browser_permitted)
    if route is None:
        return ChatPreview('المسودة مو محفوظة. بدنا ربط شغّال أو إذن لمتصفح تجريبي على نفس الحساب.' if ar else
                           'Nothing saved. This needs a working connector or approved browser access to the same test account.')
    context = _context_id(request,linked_chat)
    if context:
        now = int(time.time())
        p = Preview(str(uuid4()),Binding(ctx.tenant_id,ctx.user_id,conversation_id,context,chosen.account_id),
                    data,route,chosen.account_address,now + 600,True)
        if open_review(conn,p,request_id=message_id,now=now):
            return ChatPreview(preview(p,ar=ar),p.id,p.route.value,type(chosen.mailbox) is LocalDraftMailbox)
    return ChatPreview('ما تم تجهيز المعاينة. هالتجربة بمحادثة خاصة بحساب الاختبار بس.' if ar else
                       'No preview created. Use the test account’s own private conversation for this rehearsal.')
