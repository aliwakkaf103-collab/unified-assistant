# agent_presets — agent role presets (multi-agent op 6)

Source: `apps/api/app/services/agent_presets.py` (base commit `35575ad`).
Every claim below cites a function or name from that file.

## What it does

`agent_presets.py` holds four static, code-owned role presets — planner,
researcher, writer, reviewer — for multi-agent op 6 (module docstring).
A preset is a template, not a live agent: cloning one creates an ordinary
DRAFT agent definition in the caller's project, which still needs the normal
approval step before an instance can be launched (module docstring).
Tool lists are limited to tools that exist in the worker `AGENT_CATALOG` /
`ProductionToolGateway`, and no preset can send anything outside the platform
(module docstring; enforced by `preset_definition_fields`, see below).

The preset table `_PRESETS` is a module-level constant. `PRESET_VERSION`
is `1`. `PRESET_ROLES` is `tuple(_PRESETS)`, i.e.
`("planner", "researcher", "writer", "reviewer")` in that order.

| Role | Capabilities | `max_autonomy_level` | Instructions (summary) |
| --- | --- | --- | --- |
| `planner` | `knowledge_search`, `document_reader` | 2 | Break the goal into small ordered steps; state dependencies; do not execute steps. |
| `researcher` | `knowledge_search`, `document_reader` | 2 | Collect relevant sources, summarize them, cite where each claim came from. |
| `writer` | `knowledge_search` | 2 | Draft clear text from the provided notes; output drafts only; never send externally. |
| `reviewer` | `knowledge_search`, `document_reader`, `calculator` | 1 | Check output against goal and sources; list errors and gaps; do not rewrite the work. |

Each preset also carries `name_en`, `name_ar`, `description_en` and
`description_ar`. The Arabic strings are plain MSA placeholders: a comment
in the file says Levantine/final wording is to be confirmed by the owner.

## Entry points

- `list_presets()` — returns one dict per role, in `PRESET_ROLES` order.
  Each dict has `role`, every preset field except `instructions`, and
  `preset_version` (`PRESET_VERSION`). `instructions` are deliberately
  withheld from the list response.
- `preset_definition_fields(role)` — returns the fields for an
  `AgentDefinitionCreateRequest` (without `project_id`/`key`/`name`), or
  `None` if the role is unknown:
  - `profile`: `preset`, `preset_version`, `instructions`, `description_en`,
    `description_ar`;
  - `capabilities`: a copy of the preset's capability list;
  - `policies`: `{"allowed_tools": <capabilities copy>, "external_send": "never"}`;
  - `max_autonomy_level`: the preset's level.
- `preset_default_name(role)` — returns `"<name_en> / <name_ar>"`
  (e.g. `"Planner / المخطِّط"`). It indexes `_PRESETS` directly, so an
  unknown role raises `KeyError`; the only caller
  (`clone_agent_preset`, below) calls `preset_definition_fields` first and
  returns 404 before reaching it, so the `KeyError` is not reachable
  through the API.
- `PresetCloneRequest` (Pydantic model) — request body for cloning:
  `project_id: str` (required), `key: str | None` (2–64 chars),
  `name: str | None` (1–200 chars).

## Callers

The only caller found is `apps/api/app/main.py`, which imports
`PresetCloneRequest`, `list_presets`, `preset_default_name` and
`preset_definition_fields` (line 204):

- `list_agent_presets` (`main.py:2292`) — `GET /api/v1/agents/presets`,
  requires `agent:read`, returns `ok_response(request, {"items": list_presets()})`.
- `clone_agent_preset` (`main.py:2297`) —
  `POST /api/v1/agents/presets/{role}/clone` (status 201), requires
  `agent:write`, body `PresetCloneRequest`. An unknown role returns 404
  `NOT_FOUND` ("Agent preset not found"). Otherwise it builds an
  `AgentDefinitionCreateRequest` with `key` = `body.key` or
  `f"preset-{role}"`, `name` = `body.name` or `preset_default_name(role)`,
  plus `**fields` from `preset_definition_fields`, and delegates to
  `create_agent_definition` (`main.py:2224`).

`create_agent_definition` validates the project belongs to the tenant,
assigns `version` = max existing version for the key + 1, inserts a row
into `agent_definitions` with `status` `'draft'`, and records the audit
event `agent_definition.created`. So a cloned preset always starts as a
draft; launching an instance from it is rejected (409) until it is
approved — see the tests below.

## What it reads and writes

- The module itself reads and writes nothing: no database access, no file
  I/O, no network calls. It only reads its own in-memory `_PRESETS`
  constant. Its only imports are `typing.Any` and Pydantic.
- Writes happen in the caller: `create_agent_definition` inserts one row
  into `agent_definitions` (status `draft`) and one audit event
  (`agent_definition.created`).

## Tests that cover it

`tests/unit/test_agent_presets_and_plan_subtasks_m1.py` — "M1 ops 6+7"
(class `TestPresetsAndSubtasks`, built on `ApiCase` from
`test_agent_definition_instance_lifecycle_b6`). The op-6 tests are:

- `test_list_presets_has_four_roles_bilingual` — `GET /api/v1/agents/presets`
  returns 200 with roles in order
  `["planner", "researcher", "writer", "reviewer"]`, each with `name_en`
  and `name_ar`, and no `instructions` key in any item.
- `test_clone_creates_draft_definition_not_launchable` — cloning `planner`
  returns 201 with `key` `preset-planner`, `status` `draft`, `version` 1;
  a second clone (name `"My planner"`) returns `version` 2; the listed
  definition's `profile` contains `"planner"` and its `capabilities`
  contain `knowledge_search`; launching an instance from the draft
  definition returns 409.
- `test_clone_errors_and_isolation` — cloning unknown role `ceo` returns
  404; cloning with `project_id` `"nope"` returns 400; another tenant
  cloning into the project returns 404; listing presets without auth
  headers returns 401.

The same file also covers op 7 (`/tasks/plan` child tasks with
dependencies) in `test_default_plan_unchanged_no_children`,
`test_subtasks_linked_with_dependencies`,
`test_worker_runs_children_in_order_then_parent`,
`test_subtasks_not_created_without_task` and
`test_blocked_prompt_creates_nothing` — those test `plan_subtasks`, not
this module.

No `preset` match was found in `tests/test_platform.py` or
`tests/conftest.py`. Tests were read, not run; no test result is claimed
here.
