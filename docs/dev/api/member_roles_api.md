# member_roles_api — member role changes (S08)

Source module: `apps/api/app/member_roles_api.py` (136 lines).
Verified against current `main` HEAD `8e3e5e4c94d3e37ae9bada51e2bb41c3cce29d25`
(task base commit `9f75c92`; main has since advanced).
Design doc referenced by the module docstring:
`docs/design-s08-role-change-route.md`.

## What the module does

`register_member_roles(app)` registers a single route that lets a platform
owner change a tenant member's role. The handler is `change_member_role`.
Role changes are platform-owner-only until open question 1 in the design doc
(tenant-owner or admin delegation) is answered — see "Open points".

Role ranks used for demotion detection are in `_ROLE_RANK`:
owner 5, admin 4, operator 3, developer 2, reviewer 1, member 0.

## Routes / entry points

One route, registered by `register_member_roles`:

- `PATCH /api/v1/tenants/{tenant_id}/members/{user_id}/role`
  (tag `Admin`; summary "Change a member's role (platform owner only;
  instant token revocation)"), handled by `change_member_role`.

Request body: `MembershipRoleChangeRequest` (`contracts` package) — a
single `role` string, lowercase letters only, 3–20 characters.
`change_member_role` maps it through `Role(body.role)`; an unknown role
raises `ApiError(400, "VALIDATION_ERROR", "Unknown role")`.

Guard stack in `change_member_role`, in order:

1. `Depends(require_tier("super_admin"))` (`app.deps`) — dependency-level tier check.
2. `require_uuid` (`app.helpers`) validates `tenant_id` and `user_id`.
3. `tenant_id` must equal the caller's active tenant (`ctx.tenant_id`),
   else `ApiError(403, "POLICY_DENIED", ...)`.
4. No self-change: `user_id == ctx.user_id` raises 403.
5. Inside `db_session`, `_require_owner_allowlist(conn, ctx.user_id)`
   (late import from `app.main`) — the lockdown allowlist check.
6. Last-active-owner protection: unless the new role is owner,
   `change_member_role` reads the active owner rows of the tenant
   (`FOR UPDATE` on PostgreSQL) and refuses with 403 if the target is
   the sole active owner.

## What calls it

- `app.main` imports it and calls `register_member_roles(app)` at
  application setup (S08 comment: "platform-owner membership role changes
  with instant revocation"). No other in-repo caller exists; the route is
  otherwise reached by HTTP clients (a platform owner).
- `change_member_role` itself calls, in order:
  `set_membership_role` (`app.roles`) for the role update,
  and — only on demotion — `revoke_all_for_user_conn`
  (`app.sessions_api`, action `"member.role_changed.demotion_revoke"`).

## What it reads and writes

Reads (all inside `change_member_role`, in one `db_session` transaction):

- `tenant_memberships` — active owner rows (last-owner check) and the
  target's current role (twice: the guard query and the pre-change read).
- `set_membership_role` re-reads the target's active membership row to
  decide no-op vs. change.

Writes (same transaction; a failure rolls the role change back):

- `set_membership_role` (`app.roles`): `UPDATE tenant_memberships SET
  role = ?` for the target; `UPDATE users SET token_version =
  token_version + 1` for the target, so the target's access tokens die
  on their next request; and an `audit_events` row via
  `record_audit_event` with action `"member.role_changed"`.
  It returns the audit event id, or `None` when the role did not change
  (same role → no-op: `changed=false`, no version bump, no audit row).
  It raises `LookupError` for no active membership (mapped to 404
  `NOT_FOUND`) and `ValueError` for an unknown role (mapped to 400).
- On demotion only (`_ROLE_RANK` of the new role is lower than the old
  role): `revoke_all_for_user_conn` revokes the target's refresh
  families in the same transaction, forcing a fresh login; a revoke
  failure rolls the role change back too. Promotion leaves sessions
  alone.

Success response (via `ok_response`, `app.envelope`):
`user_id`, `tenant_id`, `old_role`, `new_role`, `changed`,
`audit_event_id`, `demoted`, `sessions_revoked` (the last three only
when `changed` is true; the no-op response reports `changed: false`
with old and new role both equal to the requested role).

## Tests

Two test files cover this module. Neither was run as part of this
page (fetch-only method); the claims below are about what the tests
contain, not that they pass.

- `tests/unit/test_member_roles_route_s08.py` — `TestMemberRoleRoute`
  (7 tests) exercises the route end to end through `TestClient(app)`
  on SQLite: `test_01_promote_keeps_sessions_and_old_access_token_dies`,
  `test_02_demote_revokes_refresh_families`,
  `test_03_self_change_refused`,
  `test_04_last_owner_demotion_refused`,
  `test_05_unknown_role_400_non_member_404_noop_unchanged`,
  `test_06_cross_tenant_and_non_allowlisted_callers_refused`,
  `test_07_revoke_failure_rolls_back_role_change` (patches
  `app.member_roles_api.revoke_all_for_user_conn` to raise).
- `tests/unit/test_role_change_ver_s08.py` — `TestRoleChange` (2 tests)
  covers the helper the route delegates to, not the route itself:
  `test_role_change_revokes_old_access_token_and_refresh_gets_new_role`
  and `test_same_role_is_noop_and_bad_role_rejected` call
  `set_membership_role` (`app.roles`) directly and check the
  `token_version` bump, refresh behaviour, and the `member.role_changed`
  audit row.

## Open points

- Open question 1 from the design doc (per the module docstring):
  whether tenant owners or admins may change roles, or whether it stays
  platform-owner-only. Unanswered in the code read.
- The last-owner guard query runs even when the target is not an owner
  (it is skipped only when the new role is owner); harmless, but a
  reader should not assume it is scoped to owner targets.
