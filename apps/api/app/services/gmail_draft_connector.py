"""Credential-free rehearsal of the official Gmail Drafts protocol.

No live transport, OAuth, chat route, or arbitrary HTTP request is exposed.
The only accepted provider is an in-process mock, with a fixed inert sentinel.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
import re
import json
import sqlite3

import httpx

from app.gmail_draft_journey import Binding, Draft, Outcome, Preview, Receipt, Route
from app.gmail_draft_review import claim_review, finish_with_receipt

_PROFILE = "https://gmail.googleapis.com/gmail/v1/users/me/profile"
_DRAFTS = "https://gmail.googleapis.com/gmail/v1/users/me/drafts"
_COMPOSE = "https://www.googleapis.com/auth/gmail.compose"
_DRAFT_ID = re.compile(r"[A-Za-z0-9_-]{1,180}\Z")
_MAX_RAW = 48_000
_FIXTURE_AUTH = "Bearer mock-token-not-live"


@dataclass(frozen=True)
class OwnedConnection:
    """Connection identity metadata only. No token field or credential access."""
    tenant_id: str
    user_id: str
    account_id: str
    account_address: str
    scopes: frozenset[str]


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
        unexpected_recipient = any(k.lower().startswith('resent-') or k.lower() in {'cc','bcc'} for k in message.keys())
        if (message.is_multipart() or message.get_content_type() != 'text/plain' or message.get_filename()
                or message.get_content_disposition() == 'attachment' or unexpected_recipient
                or len(receivers) != 1 or len(subjects) != 1):
            return False
        return (not message.defects and not receivers[0].defects and not subjects[0].defects
                and len(receivers[0].addresses) == 1
                and receivers[0].addresses[0].addr_spec == draft.recipient
                and str(subjects[0]) == draft.subject
                and message.get_content().replace('\r\n','\n') == expected.get_content().replace('\r\n','\n'))
    except (AttributeError,ValueError,TypeError,UnicodeError,LookupError):
        return False


def _receipt(p: Preview, outcome: Outcome, draft_id: str = '') -> Receipt:
    return Receipt(p.id, p.digest, p.binding, p.route, p.synthetic, outcome, draft_id)


class _ExactDraftTransport(httpx.BaseTransport):
    """An independent allowlist at the transport, before the mock provider.

    Not a raw fetch API: allow one profile read, then one exact create, then one
    read of the exact draft id returned by that create. Match the full URLs.
    """

    def __init__(self, provider: httpx.MockTransport, exact_body: dict, account_address: str):
        if type(provider) is not httpx.MockTransport:
            raise TypeError('Only an in-process fixture provider is permitted')
        self._provider = provider
        self._body = json.dumps(exact_body, separators=(',', ':')).encode('ascii')
        self._account_address = account_address
        self._profile_ok = False
        self._step = 0
        self._draft_id = None

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        target = str(request.url)
        method = request.method
        auth_ok = (request.headers.get_list('authorization') == [_FIXTURE_AUTH]
                   and request.headers.get_list('host') == ['gmail.googleapis.com']
                   and 'cookie' not in request.headers)
        allowed = False
        if auth_ok and self._step == 0:
            allowed = method == 'GET' and target == _PROFILE and not request.content
        elif auth_ok and self._step == 1 and self._profile_ok:
            allowed = (method == 'POST' and target == _DRAFTS
                       and request.headers.get_list('content-type') == ['application/json']
                       and request.content == self._body)
        elif auth_ok and self._step == 2 and self._draft_id:
            allowed = method == 'GET' and target == f'{_DRAFTS}/{self._draft_id}?format=raw' and not request.content
        if not allowed:
            raise httpx.RequestError('Operation denied by draft transport')
        self._step += 1  # A failed or interrupted upstream call consumes its slot.
        # Rebuild with only our fixed headers; don't forward a caller's HTTP object.
        headers = {'Authorization': _FIXTURE_AUTH, 'Accept': 'application/json'}
        if method == 'POST':
            headers['Content-Type'] = 'application/json'
        upstream = httpx.Request(method, target, headers=headers, content=self._body if method == 'POST' else b'')
        response = self._provider.handle_request(upstream)
        if self._step == 1 and response.status_code == 200:
            try:
                self._profile_ok = response.json().get('emailAddress') == self._account_address
            except (ValueError, AttributeError, TypeError):
                pass
        if method == 'POST' and response.status_code in {200, 201}:
            try:
                candidate = response.json().get('id')
                if isinstance(candidate, str) and _DRAFT_ID.fullmatch(candidate):
                    self._draft_id = candidate
            except (ValueError, AttributeError, TypeError):
                pass
        return response


def save_verified_draft(conn: sqlite3.Connection, proposal: Preview, binding: Binding, *, reviewed_id: str,
                        reviewed_digest: str, now: int, direct_explicit_confirmation: bool,
                        connection: OwnedConnection, provider: httpx.MockTransport) -> Receipt:
    """Fixture-only server entry point. It owns (and commits) the review transaction.

    A caller must reconstruct the trusted preview/binding, not take either from chat.
    A non-synthetic review, real transport, or active transaction is refused.
    """
    p = proposal
    b = p.binding
    not_started = _receipt(p, Outcome.NOT_STARTED)
    if (not p.synthetic or p.route is not Route.CONNECTOR or type(provider) is not httpx.MockTransport
            or type(conn) is not sqlite3.Connection or conn.in_transaction
            or not p.account_address.endswith('.invalid') or not p.draft.recipient.endswith('.invalid')
            or connection.tenant_id != b.tenant_id or connection.user_id != b.actor_id
            or connection.account_id != b.account_id or connection.account_address != p.account_address
            or connection.scopes != {_COMPOSE}):
        return not_started
    try:
        with conn:
            claim = claim_review(conn, p, binding, reviewed_id=reviewed_id, reviewed_digest=reviewed_digest,
                                 now=now, direct_explicit_confirmation=direct_explicit_confirmation)
    except sqlite3.Error:
        return not_started
    if claim is None:
        # The previous execution may already have written. Do not report “not saved.”
        return _receipt(p, Outcome.UNKNOWN)
    try:
        body = {'message': {'raw': base64.urlsafe_b64encode(_mime(p.draft)).decode('ascii')}}
        with httpx.Client(transport=_ExactDraftTransport(provider, body, p.account_address), trust_env=False,
                          follow_redirects=False, timeout=8.0) as client:
            result = _execute(client, p, body)
    except Exception:
        # No exception, response detail, or fixture credential escapes the worker.
        result = _receipt(p, Outcome.UNKNOWN)
    try:
        with conn:
            if not finish_with_receipt(conn, claim, result):
                return _receipt(p, Outcome.UNKNOWN)
    except sqlite3.Error:
        return _receipt(p, Outcome.UNKNOWN)
    return result


def _execute(client: httpx.Client, p: Preview, body: dict) -> Receipt:
    headers = {'Authorization': _FIXTURE_AUTH, 'Accept': 'application/json'}
    try:
        profile = client.get(_PROFILE, headers=headers, follow_redirects=False)
        if profile.status_code != 200 or profile.json().get('emailAddress') != p.account_address:
            return _receipt(p, Outcome.NOT_STARTED)
    except (httpx.HTTPError, ValueError, AttributeError, TypeError):
        return _receipt(p, Outcome.NOT_STARTED)

    draft_id = ''
    try:
        response = client.post(_DRAFTS,headers=headers,json=body,follow_redirects=False)
        if response.status_code not in {200,201}:
            return _receipt(p, Outcome.UNKNOWN)
        identifier = response.json().get('id')
        if not isinstance(identifier,str) or not _DRAFT_ID.fullmatch(identifier):
            return _receipt(p, Outcome.UNKNOWN)
        draft_id = identifier
        verified = client.get(f'{_DRAFTS}/{draft_id}',headers=headers,params={'format':'raw'},follow_redirects=False)
        if verified.status_code == 200:
            parsed = verified.json()
            msg = parsed.get('message',{})
            if parsed.get('id') == draft_id and msg.get('labelIds') == ['DRAFT'] and _readback(msg.get('raw'),p.draft):
                return _receipt(p, Outcome.VERIFIED,draft_id)
    except (httpx.HTTPError,ValueError,AttributeError,TypeError):
        pass  # No retry, route switch, or exception details with user draft data.
    return _receipt(p, Outcome.UNKNOWN)
