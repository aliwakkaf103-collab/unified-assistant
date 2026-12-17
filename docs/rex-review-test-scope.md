# Rex source-review test scope

The public Rex review ref is a source snapshot, not a release checkout or proof of a production rollout. Keep the regular tests strict. Do not fill missing evidence with samples that look like an original audit, add private material to the ref, or count an unavailable check as a pass.

| Scope | What this checkout can verify | What requires another checkout or target |
| --- | --- | --- |
| Catalog holds and renderer | The runtime registry excludes held IDs; an inert accidental entry cannot dispatch or appear. Synthetic inputs check that the Arabic renderer rejects a changed caveat or an activation claim. | Exact saved reasons and English/Arabic document reproducibility need the original historical evidence, local verification counts and Arabic ledger under `docs/integrations/`. The historical handover pack also isn't in this snapshot. |
| Owner Arabic review | Web translation source and tests are present. | Reconcile the original `docs/OWNER_STRING_REVIEW_LIST_AR.md` against the live translation source in the authorized checkout. |
| Android | Not part of the Rex Web/private Telegram target. | Static checks need `apps/android/app` XML and Kotlin sources. No Android release or security claim follows from this ref. |
| Supply chain | Container user and ignore-file checks can run from this checkout. | Workflow permission, trigger, action pinning, run-script and pinned audit checks need the authorized workflow source. An empty workflow set fails those checks; it is not a pass. |

When running a source-only gate, report any explicitly deselected artifact-dependent checks alongside the result. Do not use that result to release Android, certify CI, or publish the historical report. Rex's own hosted startup, access protection, receipt state, rollback and drain checks are separate; see [the pre-preview checklist](rex-pilot-compose.md).
