from __future__ import annotations

import base64
import hashlib
import os
import secrets
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import urlencode

import httpx


def generate_pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


@dataclass(frozen=True)
class OAuthProviderConfig:
    provider: str
    display_name: str
    auth_url: str
    token_url: str
    revoke_url: str | None
    expected_issuer: str
    allowed_scopes: set[str]


GOOGLE_CONFIG = OAuthProviderConfig(
    provider="google",
    display_name="Google OAuth 2.0",
    auth_url="https://accounts.google.com/o/oauth2/v2/auth",
    token_url="https://oauth2.googleapis.com/token",
    revoke_url="https://oauth2.googleapis.com/revoke",
    expected_issuer="https://accounts.google.com",
    allowed_scopes={
        "openid",
        "email",
        "profile",
        "https://www.googleapis.com/auth/calendar.readonly",
        "https://www.googleapis.com/auth/gmail.readonly",
        "https://www.googleapis.com/auth/gmail.send",
        "https://www.googleapis.com/auth/drive.readonly",
    },
)

MICROSOFT_CONFIG = OAuthProviderConfig(
    provider="microsoft",
    display_name="Microsoft Identity Platform",
    auth_url="https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
    token_url="https://login.microsoftonline.com/common/oauth2/v2.0/token",
    revoke_url=None,
    expected_issuer="https://login.microsoftonline.com/",
    allowed_scopes={"openid", "profile", "email", "offline_access", "User.Read", "Calendars.Read", "Mail.Read"},
)

OAUTH_PROVIDERS: dict[str, OAuthProviderConfig] = {
    "google": GOOGLE_CONFIG,
    "microsoft": MICROSOFT_CONFIG,
}


def get_allowed_redirect_uris() -> set[str]:
    raw = os.getenv(
        "OAUTH_ALLOWED_REDIRECT_URIS",
        "http://localhost:5173/oauth/callback,http://localhost:8000/api/v1/integrations/google/callback",
    )
    return {u.strip() for u in raw.split(",") if u.strip()}


class OAuthAdapter(Protocol):
    config: OAuthProviderConfig

    def build_authorization_url(
        self,
        *,
        client_id: str,
        redirect_uri: str,
        scopes: list[str],
        state: str,
        nonce: str,
        code_challenge: str,
    ) -> str: ...

    def exchange_code(
        self,
        *,
        client_id: str,
        client_secret: str,
        code: str,
        redirect_uri: str,
        code_verifier: str,
    ) -> dict[str, Any]: ...

    def refresh_token(self, *, client_id: str, client_secret: str, refresh_token: str) -> dict[str, Any]: ...

    def revoke_token(self, *, token: str) -> bool: ...


class StandardOAuth2Adapter:
    def __init__(self, config: OAuthProviderConfig) -> None:
        self.config = config

    def validate_request(self, *, redirect_uri: str, scopes: list[str]) -> None:
        if redirect_uri not in get_allowed_redirect_uris():
            raise ValueError(f"Redirect URI '{redirect_uri}' is not in OAUTH_ALLOWED_REDIRECT_URIS")
        if not scopes:
            raise ValueError("At least one OAuth scope is required")
        disallowed = [s for s in scopes if s not in self.config.allowed_scopes]
        if disallowed:
            raise ValueError(f"Disallowed OAuth scopes requested: {', '.join(disallowed)}")

    def build_authorization_url(
        self,
        *,
        client_id: str,
        redirect_uri: str,
        scopes: list[str],
        state: str,
        nonce: str,
        code_challenge: str,
    ) -> str:
        self.validate_request(redirect_uri=redirect_uri, scopes=scopes)
        params = {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",  # Authorization Code Flow only (never implicit token)
            "scope": " ".join(scopes),
            "state": state,
            "nonce": nonce,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            "access_type": "offline",
            "prompt": "consent",
        }
        return f"{self.config.auth_url}?{urlencode(params)}"

    def exchange_code(
        self,
        *,
        client_id: str,
        client_secret: str,
        code: str,
        redirect_uri: str,
        code_verifier: str,
    ) -> dict[str, Any]:
        return _post_token(
            self.config.token_url,
            {
                "grant_type": "authorization_code",
                "client_id": client_id,
                "client_secret": client_secret,
                "code": code,
                "redirect_uri": redirect_uri,
                "code_verifier": code_verifier,
            },
            20.0,
        )

    def refresh_token(self, *, client_id: str, client_secret: str, refresh_token: str) -> dict[str, Any]:
        return _post_token(
            self.config.token_url,
            {
                "grant_type": "refresh_token",
                "client_id": client_id,
                "client_secret": client_secret,
                "refresh_token": refresh_token,
            },
            20.0,
        )

    def revoke_token(self, *, token: str) -> bool:
        if not self.config.revoke_url:
            return False
        with httpx.Client(timeout=15.0) as client:
            try:
                resp = client.post(self.config.revoke_url, data={"token": token})
            except httpx.HTTPError:
                return False
            return resp.status_code in {200, 204}


class OAuthTokenError(RuntimeError):
    """Token endpoint failure with a short, safe message (never the provider body)."""

    def __init__(self, kind: str, status: int | None = None, error: str = "", response: Any = None) -> None:
        self.kind = kind  # invalid_grant | rejected | unavailable | bad_response | network
        self.status = status
        self.error = error[:60]
        self.response = response
        super().__init__(f"oauth token endpoint: {kind}" + (f" ({status})" if status else ""))


def _token_json(resp: Any) -> dict[str, Any]:
    status = int(getattr(resp, "status_code", 200))
    try:
        body = resp.json()
    except ValueError:
        body = None
    if status >= 400:
        err = str(body.get("error", "")) if isinstance(body, dict) else ""
        if err == "invalid_grant":
            raise OAuthTokenError("invalid_grant", status, err, resp)
        if status >= 500 or status == 429:
            raise OAuthTokenError("unavailable", status, err, resp)
        raise OAuthTokenError("rejected", status, err, resp)
    if not isinstance(body, dict) or not body.get("access_token"):
        raise OAuthTokenError("bad_response", status)
    return body


def _post_token(url: str, data: dict[str, str], timeout: float) -> dict[str, Any]:
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(url, data=data)
    except httpx.HTTPError as exc:
        raise OAuthTokenError("network") from exc
    return _token_json(resp)


def get_oauth_adapter(provider: str) -> StandardOAuth2Adapter:
    cfg = OAUTH_PROVIDERS.get(provider.lower())
    if not cfg:
        raise ValueError(f"Unsupported OAuth provider: {provider}")
    return StandardOAuth2Adapter(cfg)
