"""Shared explicit review-to-save handler for the network-free pilot only."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import sqlite3
import time
from uuid import uuid4

from app.db import db_session
from app.gmail_draft_journey import Binding, Outcome, Preview, Receipt, Route, choose_route, preview
from app.gmail_draft_review import ReviewStatus, claim_review, finish_with_receipt, review_status
from app.helpers import parse_json_field

_ID = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z')
CALLBACK_PREFIX = 'a30draft:'


def _now() -> int:
    return int(time.time())


class LocalDraftMailbox:
    """Fixture database with no SMTP, Gmail, browser or send operation."""

    def __init__(self, new_db: Path):
        # Never use an existing app/account database for this fixture.
        if not new_db.is_absolute() or new_db.exists():
            raise ValueError('A newly allocated isolated fixture mailbox file is required')
        with new_db.open("xb"):
            pass
        self._path = new_db
        with sqlite3.connect(self._path) as conn:
            conn.execute('''CREATE TABLE unsent_drafts (
                review_id TEXT PRIMARY KEY, draft_id TEXT NOT NULL,
                fixture_mailbox TEXT NOT NULL, recipient TEXT NOT NULL, subject TEXT NOT NULL, body TEXT NOT NULL
            )''')

    def save(self, p: Preview) -> Receipt:
        if not p.synthetic or not p.account_address.endswith('.invalid') or not p.draft.recipient.endswith('.invalid'):
            raise ValueError('The fixture supports only inert test mailboxes and recipients')
        draft_id = str(uuid4())
        with sqlite3.connect(self._path) as conn:
            conn.execute('INSERT INTO unsent_drafts VALUES (?,?,?,?,?,?)',
                         (p.id,draft_id,p.account_address,p.draft.recipient,p.draft.subject,p.draft.body))
        # New connection deliberately reads what actually persisted.
        with sqlite3.connect(self._path) as conn:
            actual = conn.execute('SELECT draft_id,fixture_mailbox,recipient,subject,body FROM unsent_drafts WHERE review_id=?',
                                  (p.id,)).fetchone()
        exact = (draft_id,p.account_address,p.draft.recipient,p.draft.subject,p.draft.body)
        return Receipt(p.id,p.digest,p.binding,p.route,True,Outcome.VERIFIED if actual == exact else Outcome.UNKNOWN,
                       draft_id if actual == exact else '')


@dataclass(frozen=True)
class ActionResult:
    status: str
    reply: str


def _reply(status: str, ar: bool) -> ActionResult:
    en,sy = {
        'saved':('Saved one draft in the local test mailbox. Nothing went to Gmail and nothing was sent.',
                 'حفظت مسودة وحدة بصندوق الاختبار المحلي. ما وصل شي لـ Gmail وما انبعت شي.'),
        'already_saved':('That draft is already saved in the local test mailbox. Nothing else was saved or sent.',
                         'هالمسودة محفوظة بصندوق الاختبار. ما انحفظت مرة تانية وما انبعت شي.'),
        'blocked':('Nothing was saved on this attempt. Open a new preview in the same chat or browser session.',
                   'ما انحفظ شي بهالمحاولة. افتح معاينة جديدة بنفس الشات أو جلسة المتصفح.'),
        'unverified':('I did not verify the local save. Check the test mailbox before trying again.',
                      'ما تأكدت من الحفظ المحلي. شيّك صندوق الاختبار قبل أي محاولة تانية.'),
    }[status]
    return ActionResult(status,sy if ar else en)


def _proposal(conn, chosen, request, ctx, conversation_id, review_id, linked_chat):
    from app import gmail_draft_chat as chat
    from app.answer_quality import is_arabic

    # Rebuild only from the original server-marked chat message and journal.
    # Do not accept recipient, body, route, account or digest from the client.
    row = conn.execute('''
        SELECT r.digest, r.expires_at, m.content, m.attachments, a.content AS issued_preview,
               a.attachments AS issued_controls
          FROM gmail_draft_reviews AS r JOIN messages AS m
            ON m.id = r.request_id AND m.tenant_id = r.tenant_id AND m.conversation_id = r.conversation_id
          JOIN messages AS a ON a.tenant_id=m.tenant_id AND a.conversation_id=m.conversation_id
                            AND a.sequence_no=m.sequence_no+1 AND a.sender_type='agent'
         WHERE r.id = ? AND r.tenant_id = ? AND r.actor_id = ? AND r.conversation_id = ?
           AND m.sender_id = r.actor_id AND m.sender_type = 'user'
    ''',(review_id,ctx.tenant_id,ctx.user_id,conversation_id)).fetchone()
    if not row:
        return None,False
    text = str(row['content'])
    ar = is_arabic(text.split('\n',1)[0])
    marker = parse_json_field(row['attachments'],default=[])
    if not isinstance(marker,list) or not any(isinstance(a,dict) and a.get('type') == chat.HISTORY_MARK for a in marker):
        return None,ar
    controls = parse_json_field(row['issued_controls'],default=[])
    if not linked_chat and (not isinstance(controls,list) or not any(isinstance(a,dict)
            and a.get('type') == chat.APPROVAL_MARK and a.get('id') == review_id for a in controls)):
        return None,ar
    try:
        draft = chat.validated_draft(**chat._fields(text))
    except (TypeError,ValueError):
        return None,ar
    context = chat._context_id(request,linked_chat)
    if not context or not draft.recipient.endswith('.invalid'):
        return None,ar
    b = Binding(ctx.tenant_id,ctx.user_id,conversation_id,context,chosen.account_id)
    for route in Route:
        p = Preview(review_id,b,draft,route,chosen.account_address,int(row['expires_at']),True)
        if p.digest == row['digest'] and preview(p,ar=ar) == row['issued_preview']:
            return p,ar
    return None,ar


def web_review_display(conn, request, ctx, conversation_id: str, review_id: str) -> dict | None:
    from app.gmail_draft_chat import APPROVAL_MARK, configured_fixture

    chosen = configured_fixture(request,ctx)
    if chosen is None or type(chosen.mailbox) is not LocalDraftMailbox or not _ID.fullmatch(review_id):
        return None
    p,ar = _proposal(conn,chosen,request,ctx,conversation_id,review_id,None)
    if p is None:
        return None  # Approval belongs to another session, even for the same account.
    state = review_status(conn,p,p.binding,now=_now())
    card = {'type':APPROVAL_MARK,'id':review_id,'status':state.value}
    if state is not ReviewStatus.PENDING:
        presentation = _reply('saved' if state is ReviewStatus.VERIFIED else
                              'unverified' if state is ReviewStatus.UNVERIFIED else 'blocked',ar)
        card['reply'] = presentation.reply
    return card


def explicit_local_save(request, ctx, conversation_id: str, review_id: str, *, linked_chat: str | None = None,
                        observed_preview: str | None = None) -> ActionResult:
    from app.gmail_draft_chat import configured_fixture

    chosen = configured_fixture(request,ctx)
    if chosen is None or type(chosen.mailbox) is not LocalDraftMailbox or not _ID.fullmatch(review_id):
        return _reply('blocked',False)
    with db_session(tenant_id=ctx.tenant_id) as conn:
        if conn.dialect != 'sqlite':
            return _reply('blocked',False)  # A fixture is never a live action path.
        if linked_chat:
            link = conn.execute('''SELECT conversation_id FROM telegram_links
                WHERE tenant_id=? AND user_id=? AND id=? AND revoked_at IS NULL''',
                (ctx.tenant_id,ctx.user_id,linked_chat)).fetchone()
            if not link or str(link['conversation_id']) != conversation_id:
                return _reply('blocked',True)
        p,ar = _proposal(conn,chosen,request,ctx,conversation_id,review_id,linked_chat)
        if p is None or (linked_chat and observed_preview != preview(p,ar=ar)):
            return _reply('blocked',ar)
        now = _now()
        state = review_status(conn,p,p.binding,now=now)
        if state is ReviewStatus.VERIFIED:
            return _reply('already_saved',ar)
        if state is ReviewStatus.UNVERIFIED:
            return _reply('unverified',ar)
        if state is not ReviewStatus.PENDING or choose_route(chosen.connector,chosen.browser,
                browser_permitted=chosen.browser_permitted) is not p.route:
            return _reply('blocked',ar)
        claim = claim_review(conn,p,p.binding,reviewed_id=review_id,reviewed_digest=p.digest,now=now,
                             direct_explicit_confirmation=True)
        if claim is None:
            return _reply('unverified',ar)
    # The one-use claim must be committed before touching even our fake mailbox.
    try:
        receipt = chosen.mailbox.save(p)
    except (ValueError,sqlite3.Error):
        receipt = Receipt(p.id,p.digest,p.binding,p.route,True,Outcome.UNKNOWN)
    with db_session(tenant_id=ctx.tenant_id) as conn:
        recorded = finish_with_receipt(conn,claim,receipt)
    return _reply('saved' if recorded and receipt.outcome is Outcome.VERIFIED else 'unverified',ar)
