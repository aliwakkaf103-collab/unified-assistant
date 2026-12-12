from __future__ import annotations

from app.envutil import env_int
import os
import smtplib
import ssl
from email.message import EmailMessage
from urllib.parse import urlsplit


def _required_config() -> tuple[str, int, str, str, str, bool, bool, str]:
    host = os.getenv("SMTP_HOST", "").strip()
    sender = os.getenv("SMTP_FROM_EMAIL", "").strip()
    app_url = os.getenv("PUBLIC_APP_URL", "").strip().rstrip("/")
    username = os.getenv("SMTP_USERNAME", "").strip()
    password = os.getenv("SMTP_PASSWORD", "")
    port = env_int("SMTP_PORT", 587)
    use_ssl = os.getenv("SMTP_USE_SSL", "false").lower() in {"1", "true", "yes"}
    starttls = os.getenv("SMTP_STARTTLS", "true").lower() in {"1", "true", "yes"}
    if not host or not sender or not app_url:
        raise RuntimeError("SMTP_HOST, SMTP_FROM_EMAIL, and PUBLIC_APP_URL are required.")
    if bool(username) != bool(password):
        raise RuntimeError("SMTP_USERNAME and SMTP_PASSWORD must be configured together.")
    if not use_ssl and not starttls:
        raise RuntimeError("SMTP must use implicit TLS or STARTTLS.")
    parsed = urlsplit(app_url)
    if parsed.scheme not in {"https", "http"} or not parsed.hostname or parsed.username or parsed.password:
        raise RuntimeError("PUBLIC_APP_URL must be a valid absolute HTTP(S) origin.")
    if os.getenv("APP_ENV", "development").lower() in {"staging", "production"} and parsed.scheme != "https":
        raise RuntimeError("PUBLIC_APP_URL must use HTTPS in staging/production.")
    if parsed.query or parsed.fragment:
        raise RuntimeError("PUBLIC_APP_URL must not contain a query string or fragment.")
    return host, port, sender, username, password, use_ssl, starttls, app_url


def is_email_configured() -> bool:
    try:
        _required_config()
        return True
    except (RuntimeError, ValueError):
        return False


def send_password_reset_email(*, recipient: str, display_name: str, token: str) -> None:
    host, port, sender, username, password, use_ssl, starttls, app_url = _required_config()
    reset_url = f"{app_url}/#reset?token={token}"
    name = display_name.strip() or "there"
    message = EmailMessage()
    message["Subject"] = "Reset your A30 AI Executive password"
    message["From"] = sender
    message["To"] = recipient
    message.set_content(
        f"Hello {name},\n\n"
        "We received a request to reset your A30 AI Executive password. "
        "Use the secure link below within 30 minutes. It can only be used once.\n\n"
        f"{reset_url}\n\n"
        "If you did not request this, you can ignore this email. Your password will not change.\n"
    )

    context = ssl.create_default_context()
    if use_ssl:
        with smtplib.SMTP_SSL(host, port, timeout=10, context=context) as smtp:
            if username:
                smtp.login(username, password)
            smtp.send_message(message)
        return

    with smtplib.SMTP(host, port, timeout=10) as smtp:
        smtp.ehlo()
        if starttls:
            smtp.starttls(context=context)
            smtp.ehlo()
        if username:
            smtp.login(username, password)
        smtp.send_message(message)
