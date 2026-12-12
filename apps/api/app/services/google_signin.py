"""Sign in with Google: state tokens, code exchange, and identity verification.

Only basic identity scopes (openid, email, profile) are requested, so the
consent screen shows no unverified-app warning and no user cap applies. All
traffic is plain HTTPS, which works on Render's free tier. The module is
dependency-free (stdlib urllib) and every network call is injectable for tests.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import time
import urllib.parse
import urllib.request
from typing import Any, Callable
from uuid import uuid4

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_TOKENINFO_URL = "https://oauth2.googleapis.com/tokeninfo"
STATE_TTL_SECONDS = 600
SCOPES = "openid email profile"


def google_signin_config() -> dict[str, str] | None:
    client_id = os.getenv("GOOGLE_SIGNIN_CLIENT_ID", "").strip()
    client_secret = os.getenv("GOOGLE_SIGNIN_CLIENT_SECRET", "").strip()
    redirect_uri = os.getenv("GOOGLE_SIGNIN_REDIRECT_URI", "").strip()
    if not client_id or not client_secret or not redirect_uri:
        return None
    return {"client_id": client_id, "client_secret": client_secret, "redirect_uri": redirect_uri}


def _sign(payload: str, secret: str) -> str:
    return hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()


_CN_RE = re.compile(r"^[0-9a-f]{64}$")


def is_valid_challenge(cn: str | None) -> bool:
    """A browser challenge is the lowercase hex sha256 of a secret nonce the web app keeps."""
    return bool(cn) and bool(_CN_RE.match(cn or ""))


def challenge_for(nonce: str) -> str:
    return hashlib.sha256(nonce.encode()).hexdigest()


def nonce_matches(nonce: str | None, cn: str | None) -> bool:
    if not nonce or not is_valid_challenge(cn):
        return False
    return hmac.compare_digest(challenge_for(nonce), cn or "")


APP_SUFFIX = "_a"


def issue_state(secret: str, cn: str | None = None, app: bool = False) -> str:
    """Signed state that carries the browser challenge (cn) so the sign-in can only be finished by the browser that started it."""
    nonce = uuid4().hex
    exp = str(int(time.time()) + STATE_TTL_SECONDS)
    cn_field = (cn or "-") + (APP_SUFFIX if app and cn else "")
    payload = f"{nonce}.{exp}.{cn_field}"
    return f"{payload}.{_sign(payload, secret)}"


def parse_state(state: str, secret: str) -> str | None:
    """Return the challenge inside a valid, unexpired state, or None. '-' means the state carries none."""
    parsed = parse_state_full(state, secret)
    return parsed[0] if parsed else None


def parse_state_full(state: str, secret: str) -> tuple[str, bool] | None:
    """(challenge, started_from_the_android_app) for a valid, unexpired state, else None."""
    try:
        nonce, exp, cn, sig = state.split(".")
    except ValueError:
        return None
    payload = f"{nonce}.{exp}.{cn}"
    if not hmac.compare_digest(_sign(payload, secret), sig):
        return None
    try:
        if int(exp) < int(time.time()):
            return None
    except ValueError:
        return None
    app = cn.endswith(APP_SUFFIX)
    return (cn[: -len(APP_SUFFIX)] if app else cn), app


def verify_state(state: str, secret: str) -> bool:
    return parse_state(state, secret) is not None


def build_authorization_url(*, client_id: str, redirect_uri: str, state: str) -> str:
    query = urllib.parse.urlencode(
        {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": SCOPES,
            "state": state,
            "access_type": "online",
            "prompt": "select_account",
        }
    )
    return f"{GOOGLE_AUTH_URL}?{query}"


def _http_post_form(url: str, fields: dict[str, str], timeout: float = 10.0) -> dict[str, Any]:
    body = urllib.parse.urlencode(fields).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - fixed Google hosts only  # nosec B310 - fixed https host constant, no user-supplied scheme or host
        return json.loads(resp.read().decode())


def _http_get_json(url: str, timeout: float = 10.0) -> dict[str, Any]:
    with urllib.request.urlopen(url, timeout=timeout) as resp:  # noqa: S310 - fixed Google hosts only  # nosec B310 - fixed https host constant, no user-supplied scheme or host
        return json.loads(resp.read().decode())


def exchange_code(
    *,
    code: str,
    config: dict[str, str],
    http_post: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    http_post = http_post or _http_post_form
    return http_post(
        GOOGLE_TOKEN_URL,
        {
            "code": code,
            "client_id": config["client_id"],
            "client_secret": config["client_secret"],
            "redirect_uri": config["redirect_uri"],
            "grant_type": "authorization_code",
        },
    )


def verify_id_token(
    *,
    id_token: str,
    client_id: str,
    http_get: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, str] | None:
    """Return {sub, email, name} when the token is genuine, ours, fresh and email-verified."""
    http_get = http_get or _http_get_json
    info = http_get(f"{GOOGLE_TOKENINFO_URL}?{urllib.parse.urlencode({'id_token': id_token})}")
    if info.get("aud") != client_id:
        return None
    if str(info.get("email_verified")) not in {"true", "True", True}:
        return None
    try:
        if int(info.get("exp", "0")) < int(time.time()):
            return None
    except (TypeError, ValueError):
        return None
    email = str(info.get("email") or "").strip().lower()
    sub = str(info.get("sub") or "").strip()
    if not email or not sub:
        return None
    return {"sub": sub, "email": email, "name": str(info.get("name") or "")}
