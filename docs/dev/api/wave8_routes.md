# Wave 8 route registration (`apps/api/app/wave8_routes.py`)

One 16-line module whose only job is to wire the Wave 8 feature modules
(P21, P23, P24, P28) onto the app in one call. Verified against main
`0ac4617a` (2026-12-05).

## What it does

`register_wave8(app)` (`wave8_routes.py:12`) calls, in order:

| Registration call | Module | Owns |
|---|---|---|
| `register_contacts_import(app)` | `app.contacts_import` | Contacts CSV/vCard import — see [contacts_import.md](contacts_import.md). |
| `register_document_reindex(app)` | `app.documents_reindex` | Document reindexing — see [documents_reindex.md](documents_reindex.md). |
| `register_knowledge_citations(app)` | `app.knowledge_citations` | Knowledge citations — see [knowledge_citations.md](knowledge_citations.md). |
| `register_onboarding(app)` | `app.onboarding_api` | Onboarding endpoints — see [onboarding_api.md](onboarding_api.md). |

The module defines no routes, middleware, or state of its own; all
behaviour lives in the four registered modules.

## What calls it

`apps/api/app/main.py:5328`, at the end of the feature-module
registration block. Splitting these four registrations out of `main.py`
keeps the Wave 8 wiring reviewable as one diff.
