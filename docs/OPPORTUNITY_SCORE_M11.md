# M11 slice 2: advisory opportunity score

`POST /api/v1/opportunities/score` (permission `usage:read`) turns the caller's own 0 to 5 estimates into a 0 to 100 score. It stores nothing, changes no budget and starts no action. Code: `apps/api/app/opportunity_score.py`. Tests: `tests/unit/test_opportunity_score_m11.py`.

Criteria (source: `01_Projects/A30_AI_Executive/BUSINESS_AND_RESOURCE_GOVERNANCE.md`, opportunity scoring list): demand (weight 3), feasibility (2), differentiation (2), risk (2, counts against), cost (1.5, counts against), effort (1.5, counts against). The weights are a first choice made here, not taken from the governance text; change them in `CRITERIA` if the owner wants other ones.

Every result carries `basis`: criteria scored vs expected, how many have a written note, missing and ignored criteria, the caller's assumptions, and `confidence` (`medium` at best, only when all six criteria have notes and at least one assumption is given). The scores are estimates; the sheet measures nothing. `status` is always `advisory`.

Status: unit-gated. No screen. NOT live-probed.

## Screen (slice 3)

The Usage screen now shows an "Opportunity scoring sheet" under the forecast: a name, six 0-5 inputs, a Score button that calls `POST /api/v1/opportunities/score`, and the total with basis and confidence. Nothing is stored. Still not built: saving sheets (persistence needs a migration). Unit-tested only; NOT live-probed in the browser until the web deploy.

## Saved sheets (slice 4)

`POST /api/v1/opportunities` scores and saves a sheet (permission `task:write`), `GET /api/v1/opportunities` lists the tenant's saved sheets (`usage:read`), `DELETE /api/v1/opportunities/{id}` removes one. Migration 0050_opportunity_sheets adds one table with tenant RLS (additive). The saved copy is the advisory result; saving starts nothing. The web screen still uses the stateless score route.
