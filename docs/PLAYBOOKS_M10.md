# M10 slice 1: incident playbooks

`GET /api/v1/soc/playbooks` (permission `soc:read`) lists written playbooks for every incident type `classify_event_mitre` can produce: brute force, privilege change, exfiltration, token reuse, scan observed. Each has triage, contain, recover and evidence steps. Code: `apps/api/app/soc_playbooks.py`. Tests: `tests/unit/test_soc_playbooks_m10.py` (a new classifier technique without a playbook fails the test).

They guide a human. Nothing runs automatically; containment still goes through an approved response (`execute_soc_response`).

Status: unit-gated. NOT done: the one rehearsal on a real authorized asset, the independent read-only Auditor role (needs a migration and a new permission), app-layer telemetry (counters soc_responses_proposed_total, soc_responses_executed_total, soc_responses_execute_denied_total, plus the existing soc_events_ingested_total and soc_incidents_created_total, on /api/v1/metrics). NOT live-probed.

## Auditor role and separation of duties (slice 2)

- New role `auditor`: read-only (project, task, audit, soc, usage, notification reads). No write, approve, respond or decide. Assign it through the existing platform-owner member-role route.
- Migration 0048_soc_proposed_by (additive): `incident_responses.proposed_by` records who proposed a response.
- Flag `A30_SOC_SEPARATE_AUDITOR=true` (off by default): the proposer of a `soc.*` response cannot approve it (403 POLICY_DENIED). Off because the owner is the only user and the owner role holds all permissions, so the rule cannot be shown live with a second person.
- Still not built: a rehearsal run and app-layer telemetry.

Postgres finding (rehearsal): `tenant_memberships.role` has a CHECK that did not list `auditor`, so the role could not be assigned. Migration 0049_auditor_role_check widens it (no data change). SQLite tests did not show this.
