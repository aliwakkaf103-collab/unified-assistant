# A30 AI Executive — release notes skeleton (first full version)

> **Status: skeleton, 2026-12-05.** This page is the outline for the
> release notes of the first full version (v1). It is not the release
> announcement: the version number, the release date and the final
> counts are filled in only when the finish line is met. Every claim
> below links to the page it comes from; a claim without a link does
> not belong here. Status words mean what
> [MASTER_PLAN_FULL_VERSION.md](../../../../MASTER_PLAN_FULL_VERSION.md)
> says they mean: **built** (merged, gated, deployed), **built, not
> live-tested**, **in progress**, **not built**, **held** (owner
> decision or risk). Only live probes on the deployed build count as
> "tested" — see [MASTER_PLAN_FULL_VERSION.md](../../../../MASTER_PLAN_FULL_VERSION.md).

## What works

- Waves 1 to 8 (chat, memory, projects, tasks, approvals, budget,
  audit, devices, notifications, Arabic and English UI): **built,
  deployed** —
  [MASTER_PLAN_FULL_VERSION.md](../../../../MASTER_PLAN_FULL_VERSION.md).
- Wave 5: 7 of 13 operations live-probed —
  [FINISH_LINE.md](../FINISH_LINE.md).
- Phone control, 17 command kinds including vibrate, clipboard_set,
  open_url and ring: **built, not live-tested** — Android CI compile
  and unit tests green, not tested on a real device —
  [MASTER_PLAN_FULL_VERSION.md](../../../../MASTER_PLAN_FULL_VERSION.md)
  and [ANDROID_PHONE_TEST.md](../ANDROID_PHONE_TEST.md).
- Daily digest: **built** —
  [MASTER_PLAN_FULL_VERSION.md](../../../../MASTER_PLAN_FULL_VERSION.md).
- Database restore: proven once, 2026-12-03 —
  [FINISH_LINE.md](../FINISH_LINE.md).
- Real-Postgres CI job (`a30-postgres-tests.yml`, manual): **built**,
  not yet run on GitHub —
  [MASTER_PLAN_FULL_VERSION.md](../../../../MASTER_PLAN_FULL_VERSION.md).
- Android app v2.1.0 (3): the WebView hang is fixed and the site
  renders in a Firebase Robo run; the owner's own phone check is
  still open —
  [FINISH_LINE.md](../FINISH_LINE.md) and
  [ANDROID_INSTALL.md](../ANDROID_INSTALL.md).

## What is off

- Skill execution: **off**; skill foundry templates are draft-only —
  [MASTER_PLAN_FULL_VERSION.md](../../../../MASTER_PLAN_FULL_VERSION.md).
- Production lockdown: **off** —
  [MASTER_PLAN_FULL_VERSION.md](../../../../MASTER_PLAN_FULL_VERSION.md).
- Staged monitors: **off** in production (the daily digest is built) —
  [MASTER_PLAN_FULL_VERSION.md](../../../../MASTER_PLAN_FULL_VERSION.md).
- Row-level security hardening (wave7-rls): **built on a branch,
  unmerged, held until after v1** — never migrate the production
  database branch without a rehearsal —
  [MASTER_PLAN_FULL_VERSION.md](../../../../MASTER_PLAN_FULL_VERSION.md).
- Cold-start boot patch: **held** — no keep-alive pinger —
  [MASTER_PLAN_FULL_VERSION.md](../../../../MASTER_PLAN_FULL_VERSION.md).
- Dependabot: dropped until after handover —
  [MASTER_PLAN_FULL_VERSION.md](../../../../MASTER_PLAN_FULL_VERSION.md).

## What is not built

- Delete account (DELETE /me): **not built, held** — needs a real
  purge test on a throwaway account first; the docs must keep saying
  "not built" until it ships —
  [MASTER_PLAN_FULL_VERSION.md](../../../../MASTER_PLAN_FULL_VERSION.md)
  and [DATA_SAFETY.md](../DATA_SAFETY.md).
- Engines: 5 have no code (10, 13, 21, 23, 24) and 7 are partial
  (07, 08, 11, 14, 18, 19, 25) —
  [MASTER_PLAN_FULL_VERSION.md](../../../../MASTER_PLAN_FULL_VERSION.md)
  and [ENGINES_STATUS.md](../status/ENGINES_STATUS.md).
- Waves 6 to 8: 35 operations, **not yet split into tickets** —
  [MASTER_PLAN_FULL_VERSION.md](../../../../MASTER_PLAN_FULL_VERSION.md).
- Phone control from the website: the command panel sends an empty
  payload, so only the ring command can be queued from the site; the
  other kinds need payload fields — **not built** —
  [MASTER_PLAN_FULL_VERSION.md](../../../../MASTER_PLAN_FULL_VERSION.md).
- Multi-agent planning: planning only, **not started as a wave** —
  [MASTER_PLAN_FULL_VERSION.md](../../../../MASTER_PLAN_FULL_VERSION.md).
- Skill foundry execution: **not started** beyond draft-only
  templates —
  [MASTER_PLAN_FULL_VERSION.md](../../../../MASTER_PLAN_FULL_VERSION.md).
- Optional fix B (readyz skips the database unless `?deep=1`):
  filed, **not built** —
  [MASTER_PLAN_FULL_VERSION.md](../../../../MASTER_PLAN_FULL_VERSION.md).

## Known limits

- Free tier only, durable only, no payment method —
  [MASTER_PLAN_FULL_VERSION.md](../../../../MASTER_PLAN_FULL_VERSION.md).
- Neon compute: about 0.085 CU-h per hour, projecting about 61 CU-h
  per 30 days against a 100 CU-h ceiling; a quiet-window re-measure
  (60+ minutes with no deploys or probes) is still to do —
  [MASTER_PLAN_FULL_VERSION.md](../../../../MASTER_PLAN_FULL_VERSION.md).
- The Neon free-cap check is only confirmable on 2026-12-31 —
  [FINISH_LINE.md](../FINISH_LINE.md).
- Nothing is device-tested yet on Android: the owner still has to
  install, enrol, run each command kind once and record the results —
  [MASTER_PLAN_FULL_VERSION.md](../../../../MASTER_PLAN_FULL_VERSION.md)
  and [ANDROID_PHONE_TEST.md](../ANDROID_PHONE_TEST.md).
- Voice: one single live text-to-speech call is still pending the
  Google quota recovering —
  [FINISH_LINE.md](../FINISH_LINE.md).
- CI: one free CI route for tests and APK builds still has to be
  chosen by the owner and run green once —
  [FINISH_LINE.md](../FINISH_LINE.md).
- API reference gap: 15 routes in the generated endpoint page are not
  in `docs/API_REFERENCE.md` (all are in `openapi.yaml`) —
  [MASTER_PLAN_FULL_VERSION.md](../../../../MASTER_PLAN_FULL_VERSION.md)
  and [API_REFERENCE.md](../API_REFERENCE.md).
- Finish-line recount pending: the header tally for waves 1 to 4
  does not sum to 51, and the "capped 100-op list" counts 51 + 48 =
  99, not 100 — neither figure is asserted here until the recount
  against [MATRIX_wave34.md](../MATRIX_wave34.md) lands —
  [MASTER_PLAN_FULL_VERSION.md](../../../../MASTER_PLAN_FULL_VERSION.md)
  and [FINISH_LINE.md](../FINISH_LINE.md).
- Quick wins from the B-backlog are only partly built; the open list
  is in [BACKLOG.md](../BACKLOG.md) —
  [MASTER_PLAN_FULL_VERSION.md](../../../../MASTER_PLAN_FULL_VERSION.md).
- Open items still tracked: [OPEN_ITEMS.md](../OPEN_ITEMS.md).
- Scope: this plan covers the finish line plus waves 6 to 8.
  Building all 25 engines as designed is a separate, longer program
  and is not promised inside the 4 to 6 week window —
  [MASTER_PLAN_FULL_VERSION.md](../../../../MASTER_PLAN_FULL_VERSION.md).
- Owner decisions still open: nav label rename and
  button-imperative voice, first slice for skill foundry and
  multi-agent, public-material changes on the owner's accounts —
  [MASTER_PLAN_FULL_VERSION.md](../../../../MASTER_PLAN_FULL_VERSION.md).
- Backup: one encrypted dump exists on the owner's drive; restore
  was proven once —
  [MASTER_PLAN_FULL_VERSION.md](../../../../MASTER_PLAN_FULL_VERSION.md)
  and [DISASTER_RECOVERY.md](../DISASTER_RECOVERY.md).
