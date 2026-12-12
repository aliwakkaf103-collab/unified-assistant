"""Registry of transactional mail templates (G05).

Every transactional email the platform sends is registered here with a stable
kind, a subject builder and a plain-text body builder. Callers render through
``render_template`` so subjects/bodies live in one audited place instead of
being inlined across services. ``available_templates`` powers introspection
(admin panels, tests, docs) without sending anything.

Templates are plain text only (free-tier durable constraint) and return
``RenderedMail`` so the sender can drop it straight into an EmailMessage.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable


@dataclass(frozen=True)
class RenderedMail:
    kind: str
    subject: str
    body: str


@dataclass(frozen=True)
class MailTemplate:
    kind: str
    description: str
    # renderer(context) -> (subject, body)
    renderer: Callable[..., tuple[str, str]]


FSI, PDI = "\u2068", "\u2069"  # first-strong isolate, pop directional isolate


def _iso(text: str) -> str:
    """Isolate a run so its own first strong letter sets its direction (P02 pattern).

    User-controlled values (names, tenant names) are wrapped so mixed
    Arabic/English lines keep their word order in mail clients.
    """
    return f"{FSI}{text}{PDI}" if text.strip() else text


def _display_name(ctx: dict[str, Any]) -> str:
    return (str(ctx.get("display_name") or "")).strip() or "there"


def _render_login_code(ctx: dict[str, Any]) -> tuple[str, str]:
    purpose = str(ctx.get("purpose") or "login")
    code = str(ctx["code"])
    name = _display_name(ctx)
    if purpose == "register":
        subject = "Your A30 verification code"
        what = "verification"
    else:
        subject = "Your A30 sign-in code"
        what = "sign-in"
    body = (
        f"Hello {_iso(name)},\n\n"
        f"Your A30 AI Executive {what} code is: {code}\n\n"
        "It expires in 10 minutes and can only be used once. "
        "If you did not request it, you can ignore this email.\n"
    )
    return subject, body


def _render_password_reset(ctx: dict[str, Any]) -> tuple[str, str]:
    name = _display_name(ctx)
    reset_url = str(ctx["reset_url"])
    subject = "Reset your A30 AI Executive password"
    body = (
        f"Hello {_iso(name)},\n\n"
        "We received a request to reset your A30 AI Executive password. "
        "Use the secure link below within 30 minutes. It can only be used once.\n\n"
        f"{reset_url}\n\n"
        "If you did not request this, you can ignore this email. Your password will not change.\n"
    )
    return subject, body


def _render_welcome(ctx: dict[str, Any]) -> tuple[str, str]:
    """Welcome mail after successful registration (Arabic-first, G02)."""
    name = _display_name(ctx)
    tenant = (str(ctx.get("tenant_name") or "")).strip()
    subject = "مرحباً بك في A30 AI Executive"
    lines = [
        f"مرحباً {_iso(name)}،",
        "",
        "تم إنشاء حسابك في A30 AI Executive بنجاح.",
    ]
    if tenant:
        lines.append(f"مساحة العمل الخاصة بك: {_iso(tenant)}")
    lines += [
        "",
        "يمكنك الآن تسجيل الدخول والبدء باستخدام مساعدك التنفيذي.",
        "إذا لم تقم بإنشاء هذا الحساب، يمكنك تجاهل هذه الرسالة.",
        "",
        "— فريق A30",
    ]
    return subject, "\n".join(lines) + "\n"


_REGISTRY: dict[str, MailTemplate] = {
    t.kind: t
    for t in (
        MailTemplate("login_code", "One-time sign-in code", _render_login_code),
        MailTemplate("register_code", "One-time registration verification code", _render_login_code),
        MailTemplate("password_reset", "Password reset link", _render_password_reset),
        MailTemplate("welcome", "Post-registration welcome (Arabic)", _render_welcome),
    )
}


def available_templates() -> list[dict[str, str]]:
    """Stable, serialisable description of every registered template."""
    return [
        {"kind": t.kind, "description": t.description}
        for t in sorted(_REGISTRY.values(), key=lambda t: t.kind)
    ]


def render_template(kind: str, **ctx: Any) -> RenderedMail:
    """Render one registered template. Raises KeyError for unknown kinds."""
    if kind == "register_code":
        # Registration codes share the login-code layout with a register purpose.
        ctx = {**ctx, "purpose": "register"}
    render_kind = "login_code" if kind == "register_code" else kind
    subject, body = _REGISTRY[render_kind].renderer(ctx)
    return RenderedMail(kind=kind, subject=subject, body=body)
