from __future__ import annotations

import logging
import os
from typing import Any

logger = logging.getLogger("a30.posthog")

project_token = os.getenv("POSTHOG_PROJECT_TOKEN", "").strip()
posthog_host = os.getenv("POSTHOG_HOST", "https://us.i.posthog.com").strip() or "https://us.i.posthog.com"

posthog_client = None
PosthogASGIMiddleware = None

_DROP_PROPS = ("$ip", "$exception_values", "$raw_user_agent")


def scrub_event(msg: dict[str, Any]) -> dict[str, Any]:
    """PostHog before_send: no client IP, no query strings or fragments in URLs, and no
    exception message text (it can echo request content, emails or tokens). Exception
    types, stack frames and function names stay, so errors remain diagnosable."""
    props = msg.get("properties")
    if not isinstance(props, dict):
        return msg
    for key in _DROP_PROPS:
        props.pop(key, None)
    for key in ("$current_url", "$request_path"):
        val = props.get(key)
        if isinstance(val, str):
            props[key] = val.split("?", 1)[0].split("#", 1)[0]
    for exc in props.get("$exception_list") or []:
        if isinstance(exc, dict) and "value" in exc:
            exc["value"] = ""
    return msg

if project_token:
    try:
        from posthog import Posthog
        from posthog.integrations.asgi import PosthogASGIMiddleware as _PosthogASGIMiddleware

        posthog_client = Posthog(
            project_api_key=project_token,
            host=posthog_host,
            enable_exception_autocapture=True,
            before_send=scrub_event,
            disable_geoip=True,
        )
        PosthogASGIMiddleware = _PosthogASGIMiddleware
    except Exception:
        logger.warning("PostHog initialization failed; application analytics is disabled.", exc_info=True)
elif os.getenv("APP_ENV", "development").lower() != "production":
    logger.warning("POSTHOG_PROJECT_TOKEN is not configured; application analytics events will be missed.")


def capture_event(event: str, distinct_id: str, properties: dict[str, Any] | None = None) -> None:
    """Send a minimal server-side event without allowing analytics failures to affect requests."""
    if posthog_client is None or not distinct_id:
        return
    try:
        posthog_client.capture(
            distinct_id=distinct_id,
            event=event,
            properties=properties or {},
        )
    except Exception:
        logger.warning("PostHog event capture failed for %s.", event, exc_info=True)
