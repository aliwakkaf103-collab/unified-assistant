"""Narrow Gmail Drafts protocol for an already claimed, reviewed proposal.

Not wired into live chat, OAuth, owner transactional mail, or a generic HTTP tool.
The application must supply the exact test connection and enforce a verified,
committed one-use review before calling. This module never acquires credentials.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass, field
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
import re

import httpx

from app.gmail_draft_journey import Draft, Outcome, Receipt, Route
from app.gmail_draft_review import ClaimedReview

_PROFILE = "https://gmail.googleapis.com/gmail/v1/users/me/profile"
_DRAFTS = "https://gmail.googleapis.com/gmail/v1/users/me/drafts"
_COMPOSE = "https://www.googleapis.com/auth/gmail.compose"
_DRAFT_ID = re.compile(r"[A-Za-z0-9_-]{1,180}\Z")
_MAX_RAW = 48_000


@dataclass(frozen=True)
class OwnedConnection:
    """Created by an authenticated account resolver, never by the model/page."""
    tenant_id: str
    user_id: str
    account_id: str
    account_address: str
    scopes: frozenset[str]
    access_token: str = field(repr=False)


def _mime(draft: Draft) -> bytes:
    msg = EmailMessage(policy=policy.SMTP)
    msg['To'] = draft.recipient
    msg['Subject'] = draft.subject
    msg.set_content(draft.body, subtype='plain', charset='utf-8', cte='base64')
    return msg.as_bytes()


def _readback(raw: object, draft: Draft) -> bool:
    if not isinstance(raw,str) or not raw or len(raw) > _MAX_RAW:
        return False
    try:
        if not re.fullmatch(r"[A-Za-z0-9_-]+={0,2}",raw):
            return False
        data = base64.urlsafe_b64decode(raw + '=' * (-len(raw) % 4))
        message = BytesParser(policy=policy.default).parsebytes(data)
        expected = BytesParser(policy=policy.default).parsebytes(_mime(draft))
        receivers = message.get_all('To', [])
        subjects = message.get_all('Subject', [])
        if (message.is_multipart() or message.get_content_type() != 'text/plain' or message.get_filename()
                or message.get('Cc') is not None or message.get('Bcc') is not None
                or len(receivers) != 1 or len(subjects) != 1):
            return False
        return (not message.defects and not receivers[0].defects and not subjects[0].defects
                and len(receivers[0].addresses) == 1
                and receivers[0].addresses[0].addr_spec == draft.recipient
                and str(subjects[0]) == draft.subject
                and message.get_content().replace('\r\n','\n') == expected.get_content().replace('\r\n','\n'))
    except (AttributeError,ValueError,TypeError,UnicodeError,LookupError):
        return False


def save_verified_draft(client: httpx.Client, claim: ClaimedReview, connection: OwnedConnection) -> Receipt:
    """One fixed create + readback. Any uncertainty after POST consumes the attempt.

    The caller supplies a TLS-verifying, non-retrying dedicated client. Requests
    never follow redirects. Tests use MockTransport; a synthetic proposal never
    enters this adapter. Browser routing, if needed, happens before review.
    """
    p = claim.proposal
    b = p.binding

    def receipt(outcome: Outcome, draft_id: str = '') -> Receipt:
        return Receipt(p.id, p.digest, b, p.route, p.synthetic, outcome, draft_id)

    if (p.synthetic or p.route is not Route.CONNECTOR or not claim.claim_id
            or connection.tenant_id != b.tenant_id or connection.user_id != b.actor_id
            or connection.account_id != b.account_id or connection.account_address != p.account_address
            or connection.scopes != {_COMPOSE} or not connection.access_token):
        return receipt(Outcome.NOT_STARTED)
    headers = {'Authorization': f'Bearer {connection.access_token}', 'Accept':'application/json'}
    try:
        profile = client.get(_PROFILE,headers=headers,follow_redirects=False,timeout=8.0)
        if profile.status_code != 200 or profile.json().get('emailAddress') != p.account_address:
            return receipt(Outcome.NOT_STARTED)
        body = {'message': {'raw':base64.urlsafe_b64encode(_mime(p.draft)).decode('ascii')}}
    except (httpx.HTTPError,ValueError,AttributeError,TypeError):
        return receipt(Outcome.NOT_STARTED)

    draft_id = ''
    try:
        response = client.post(_DRAFTS,headers=headers,json=body,follow_redirects=False,timeout=8.0)
        if response.status_code not in {200,201}:
            return receipt(Outcome.UNKNOWN)
        identifier = response.json().get('id')
        if not isinstance(identifier,str) or not _DRAFT_ID.fullmatch(identifier):
            return receipt(Outcome.UNKNOWN)
        draft_id = identifier
        verified = client.get(f'{_DRAFTS}/{draft_id}',headers=headers,params={'format':'raw'},follow_redirects=False,timeout=8.0)
        if verified.status_code == 200:
            parsed = verified.json()
            msg = parsed.get('message',{})
            if parsed.get('id') == draft_id and 'DRAFT' in msg.get('labelIds',[]) and _readback(msg.get('raw'),p.draft):
                return receipt(Outcome.VERIFIED,draft_id)
    except (httpx.HTTPError,ValueError,AttributeError,TypeError):
        pass  # No retry, route switch, or exception details with user draft data.
    return receipt(Outcome.UNKNOWN,draft_id)
