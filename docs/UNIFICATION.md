# Unification plan: one assistant project from A30 and Korona

Status: first local slice verified (2026-12-12). Not deployed anywhere. No live
service, repository, setting, or data was changed by this work.

## Decision record

- **Goal (owner, the owner):** one project, one source repository: a ChatGPT-like
  general assistant with a web app and Telegram as entrypoints to the same
  assistant, plus support for compatible plugins (MCP-style or external APIs;
  ChatGPT-only apps get re-implemented equivalents where the service allows).
- **Base:** this repository starts from the A30 source snapshot
  (`My-workspace` subtree at `9f38c690` + integration checkpoint #68 + the
  independent gate overlay). A30 supplies the
  multi-tenant platform: FastAPI conversations API, React/Vite web app,
  Telegram channel adapter with per-tenant link codes, worker, tool gateway
  with typed tools/scopes/approval gates, OAuth integration lifecycle, and the
  public-provider registry.
- **Korona ports in as modules, not as a second app.** The Korona source
  (v4.84, 339 files, SHA-256 `f5c6569614cbbfee960759675edbfd2fdcbc0644ff19fd8f4deaa0880f300b97`)
  contributes the assistant personality and feature layer: Syrian
  Arabic/Arabizi language routing (`langdetect`, `dialect`, `arabizi`) with
  neutral, depersonalized persona defaults (owner identity is runtime config),
  deterministic smalltalk/capability answers, per-user memory and preferences,
  reminders/notes/briefs, weather/prayer/holiday/FX helpers, and its LiteLLM
  multi-provider fallback router with cooldowns and honest per-model status.
- **Identity rule (from the Korona handoff):** a Telegram chat links to a
  verified account explicitly (one-time code); never join channels on display
  names and never share state across users.

## First slice (done)

`tests/unit/test_unified_cross_channel_slice.py`:
1. One synthetic account, one conversation: a Telegram webhook turn, then a
   web API turn, then another Telegram turn all land in the same conversation
   in order through one reply path (`conversations_api._post_message`).
   Model replies are stubbed; no network or credentials.
2. Plugin scope proof on the shared tool gateway: a read-only tool executes,
   a side-effecting tool is refused without explicit approval
   (`requires_approval`), and a tool outside the agent allowlist is denied.

Verified: 4 passed; neighbor suites (telegram M9, chat reply, conversation
reads, auto-title, skill read-only adapter) 49 passed; Ruff clean.

## What this slice proves and what it does not

- Proves: the shared-conversation seam across channels works with synthetic
  identities in an empty SQLite fixture.
- Does not prove: production equivalence, PostgreSQL/RLS tenant isolation,
  migration of any live data, Telegram delivery, model quality, or that the
  Korona feature set is ported. A30's Telegram adapter still keeps a separate
  per-link conversation and its own short-term planner history; true "continue
  any conversation from any channel" needs an explicit active-conversation
  policy (next slice).

## Next slices (in order)

Done: (1) cross-channel conversation slice, (2) active-conversation policy
(follow-latest, pin, /new), (3) persona/language + smalltalk port wired into
the shared reply path with reply-language hints, (4) helpers (weather, prayer,
FX, wiki, holidays/occasions) wired on web + Telegram, (5) unified model
router (failure classification, cooldowns, honest per-model status, per-user
pins, network-free `/model` status with explicit probe), (6) MCP-style plugin
gateway with operator allowlist and deny-unknown/deny-write defaults,
(7) reminders ported and wired per-user with due-delivery cadence in the
worker loop, (8) notes wired per-user, (9) voice package ported with Telegram
voice replies, (10) briefs/alerts/gold ported and wired (subscribe, on-demand,
due delivery on the worker tick), (11) Telegram voice input: voice notes are
transcribed and answered like text; outbound format handling (wav -> OGG/Opus
via ffmpeg) is exercised end-to-end in the test suite.

Remaining (all held pending authorization, not code gaps):
- Publication of the sanitized `publish-main` snapshot to a new public repo.
- Live-provider verification of TTS/STT (needs real API keys).
- Scratch rehearsal against a hosted Postgres (local user-space rehearsal of
  all migrations + RLS already passed).
6. Web chat UX parity (start on web, continue on Telegram) with the React
   app; Android companion stays out of scope for now.

## Counts kept separate

- A30 integration program: 68 local real-provider proofs, 22 held,
  0 of 1,000 production-verified (ledger: `docs/integrations/`).
- Korona: 7 production-verified integrations, 2 local candidates
  (Drive/Gmail); see the Korona ledger in the handoff.
- Neither count changes until re-verified on the merged, deployed product.
- Per-integration provenance for release claims: Korona's live evidence covers
  the LEGACY deployment only - Telegram, Google Calendar read-only,
  Open-Meteo, Aladhan, Wikimedia, ExchangeRate-API, and AlQuran Cloud. A30
  carries code for the first six of those but no corresponding live proof,
  and no AlQuran Cloud proof at all. Legacy Gmail/Drive were never verified
  and are not transferable grants. The merged product claims no live
  integration until it re-proves that integration itself.

## Data and live services

Nothing was copied from live storage. Any future migration (tenant/account
identities, Telegram linkage, conversations/messages, memory, OAuth grants,
jobs, notification/approval history, Korona SQLite/D1/Vectorize stores) is a
separately authorized step with its own inventory, mapping, and rehearsal.
Legacy repos stay private; live A30 and Korona deployments stay untouched
until a reviewed cutover.
