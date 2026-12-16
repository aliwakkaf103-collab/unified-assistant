"""Real client address and per-user key for rate limiting.

Behind Render, public traffic arrives through Cloudflare and Render's load
balancer, so the socket peer is an internal 10.x address shared by every caller.
Keying limits on it makes each per-IP limit global (one caller can lock out all).

The one header we trust is CF-Connecting-IP: Cloudflare sets it on public
requests and rejects a request whose client already supplied it (Cloudflare
error 1000), so a public client cannot choose its value. X-Forwarded-For is
never used: Cloudflare appends to it, so its leftmost entries are client-chosen.

Safe fallbacks: the header is only read when the socket peer is a private or
loopback address (a direct public hit gets no trust), it must parse as one IP,
and anything else falls back to the socket address. IPv6 callers are bucketed
by /64 so rotating addresses inside one prefix does not dodge a limit.

TRUST_CLIENT_IP_HEADER overrides the header name; set it empty to disable.
Default: CF-Connecting-IP in staging/production, disabled elsewhere.
"""

from __future__ import annotations

import ipaddress
import os
from typing import Any

from app.security import decode_access_token


def _header_name() -> str:
    raw = os.getenv("TRUST_CLIENT_IP_HEADER")
    if raw is not None:
        return raw.strip()
    return "CF-Connecting-IP" if os.getenv("APP_ENV", "development").lower() in {"staging", "production"} else ""


def _normalize(value: str) -> str | None:
    try:
        ip = ipaddress.ip_address(value.strip())
    except ValueError:
        return None
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped:
            return str(ip.ipv4_mapped)
        return str(ipaddress.ip_network(f"{ip}/64", strict=False).network_address) + "/64"
    return str(ip)


def client_ip(request: Any) -> str:
    peer = request.client.host if request.client else "unknown"
    name = _header_name()
    if not name:
        return peer
    try:
        peer_ip = ipaddress.ip_address(peer)
    except ValueError:
        return peer
    if not (peer_ip.is_private or peer_ip.is_loopback or peer_ip.is_link_local):
        return peer
    value = request.headers.get(name)
    if not value:
        return peer
    return _normalize(value) or peer


def user_key(request: Any) -> str | None:
    """'user:<id>' when the request carries a validly signed access token, else None."""
    auth = request.headers.get("authorization", "")
    token = auth[7:].strip() if auth.lower().startswith("bearer ") else request.cookies.get("ai_access_token")
    if not token:
        return None
    claims = decode_access_token(token)
    sub = claims.get("sub") if claims else None
    return f"user:{sub}" if sub else None
