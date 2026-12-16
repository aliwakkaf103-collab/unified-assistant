# mail_templates — transactional mail template registry

Source: `apps/api/app/services/mail_templates.py` (G05).
Base commit: `35575ad`.

## What it does

`mail_templates.py` is the single registry of every transactional email the
platform sends. Each template has a stable `kind`, a description, and a
renderer that builds a plain-text subject and body from a context dict. The
module docstring states the intent: callers render through `render_template`
so subjects and bodies live in one audited place instead of being inlined
across services.

Templates are plain text only (free-tier durable constraint). Rendering
returns a `RenderedMail` so the sender can drop it straight into an
`EmailMessage`. The module does no I/O of its own: it reads no files, no
database, no environment, and sends nothing. It is pure rendering.

## Templates registered

`_REGISTRY` holds four templates (built by `MailTemplate`, each a frozen
dataclass of `kind`, `description`, `renderer`):

| kind | Renderer | Subject | Context keys |
| --- | --- | --- | --- |
| `login_code` | `_render_login_code` | "Your A30 sign-in code" | `code` (required), `display_name`, `purpose` |
| `register_code` | `_render_login_code` (via `render_template`) | "Your A30 verification code" | `code` (required), `display_name` |
| `password_reset` | `_render_password_reset` | "Reset your A30 AI Executive password" | `reset_url` (required), `display_name` |
| `welcome` | `_render_welcome` | "مرحباً بك في A30 AI Executive" (Arabic) | `display_name`, `tenant_name` (optional) |

Details, all from the renderers:

- `_render_login_code`: `purpose == "register"` picks the verification
  subject and the word "verification", otherwise the sign-in subject and
  "sign-in". The body states the code "expires in 10 minutes and can only
  be used once".
- `_render_password_reset`: the body states the link is usable "within
  30 minutes" and "can only be used once".
- `_render_welcome`: Arabic-first welcome after successful registration
  (G02). The workspace line (`tenant_name`) is included only when a
  non-empty tenant name is given.
- `_display_name`: returns the stripped `display_name` from the context,
  falling back to `"there"` when it is missing or blank.
- `_iso`: wraps user-controlled values (names, tenant names) in Unicode
  first-strong isolate / pop directional isolate characters (FSI/PDI) so
  mixed Arabic/English lines keep their word order in mail clients
  (P02 pattern). Empty/blank text is returned unchanged.

## Entry points

- `render_template(kind, **ctx) -> RenderedMail` — the only way callers
  render. For `kind == "register_code"` it forces `purpose="register"`
  into the context and renders through the `login_code` renderer, but the
  returned `RenderedMail.kind` is still `"register_code"`. Raises
  `KeyError` for an unknown kind (`_REGISTRY[render_kind]` lookup).
- `available_templates() -> list[dict[str, str]]` — stable, serialisable
  description of every registered template: `{"kind", "description"}`,
  sorted by kind. Per the module docstring it powers introspection
  (admin panels, tests, docs) without sending anything.
- `RenderedMail` — frozen dataclass: `kind`, `subject`, `body`.
- `MailTemplate` — frozen dataclass: `kind`, `description`, `renderer`
  (a callable taking a context dict and returning `(subject, body)`).

## Callers

`render_template` is imported only by
`apps/api/app/services/transactional_mail.py` (checked: `app/main.py`
contains no reference to it). That module calls it in three places:

- `_build_login_code_message` — `render_template("login_code",
  display_name=..., code=..., purpose=...)`; used by
  `deliver_login_code` (kind `"login_code"`, or `"register_code"` when
  `purpose == "register"`).
- `deliver_password_reset` — `render_template("password_reset",
  display_name=..., reset_url=...)`.
- `deliver_welcome_email` — `render_template("welcome",
  display_name=..., tenant_name=...)`.

`transactional_mail.py` owns the actual sending (Gmail API, SMTP, or the
log fallback in `_send_with_channels`); `mail_templates.py` only renders.
The `deliver_*` functions are called from `app/main.py`:

- `_deliver_registration_code` (called from `request_registration_code`,
  `POST /api/v1/auth/register/code`) → `deliver_login_code(...,
  purpose="register")`.
- `_deliver_login_code` (login flow) → `deliver_login_code`.
- `_deliver_welcome` (after registration) → `deliver_welcome_email`.
- `_deliver_password_reset_email` (password-reset flow) →
  `deliver_password_reset`.

## What it reads and writes

- Reads: only the `ctx` dict passed to `render_template` by the caller.
  No files, no database, no environment variables, no network.
- Writes: nothing persistent. It returns a `RenderedMail` value; the
  caller (`transactional_mail.py`) builds the `EmailMessage` and sends
  it. The module itself never sends mail and never logs.
- Failure modes: `KeyError` from `render_template` on an unknown kind;
  `KeyError` from a renderer when a required context key is missing
  (`code` in `_render_login_code`, `reset_url` in
  `_render_password_reset`).

## Tests that cover it

`tests/unit/test_mail_templates.py` — read, not run (see Review notes).
Class `TestMailTemplateRegistry`, seven tests:

- `test_registry_lists_stable_kinds` — `available_templates()` contains
  all four kinds, each entry described.
- `test_unknown_kind_raises` — `render_template("no_such_kind")`
  raises `KeyError`.
- `test_login_code_rendering` — code and name appear in the body;
  subject is "Your A30 sign-in code".
- `test_register_code_rendering` — subject is "Your A30 verification
  code"; an empty display name falls back to "there".
- `test_password_reset_rendering` — the reset URL appears in the body.
- `test_welcome_is_arabic` — Arabic name and tenant name appear in the
  body; the subject contains Arabic characters.
- `test_transactional_mail_uses_registry_byte_identical` — refactor
  guard: `_build_login_code_message` from `transactional_mail.py`
  keeps its exact previous subject/body shape for both `login` and
  `register` purposes.

No test result is claimed here: the tests were read, never run.
