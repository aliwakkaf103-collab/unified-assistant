# Review triage against Wave 77 source

The external critique only had the design documents. This review checked the code and used synthetic accounts or fixtures; no provider calls or deployment.

| Point | Verified finding and decision |
| --- | --- |
| Web and Telegram conversation | The common conversation record, Web-to-Telegram follow-latest on first link, and deliberate Telegram pin and `/new` already existed and were tested. An expired/deleted or otherwise invalid pin and stale in-memory phone confirmations were real edge cases. Recheck the active link and pinned thread, stop without routing a reply if the pin is no longer valid, and clear old planner context and confirmation on `/new`, relinking, and an invalid pin. Do not replace this with a global active-thread pointer. |
| Pending external effects | Gmail already commits exact review and `started` before calling the provider; `started`/`unknown` are consumed, and competing workers plus lost reply already leave one draft. `PENDING_EXTERNAL` would rename that state, not add safety. Approval API decides and logs; it does not call Gmail. General task retries are not proof of deduplication for future live effectful adapters. The stock `external_notify` gateway entry is a stub. A new real external writer needs its own durable attempt and reconciliation policy before activation. |
| OAuth and no-send | The Google `gmail.compose` scope risk is real, but this draft adapter accepts no real credential, generic OAuth rejects that scope, and the independent fixture transport denies both send paths. Regression tests verify both. The separate transactional-mail path is not the draft path. No live Gmail worker or token isolation claim. A future live pilot needs protected credentials, independent exact egress and explicit approval of the broader provider scope. |
| Browser output | The existing shared-chat history and Telegram route already kept browser results out of planning and model context. Added a typed display-only result and stored trust marker. An instruction-looking title entered actual isolated Chrome from synthetic HTML, appeared as page data, was removed from Web model history, did not reach the real Telegram planner's input on the next turn, and dispatched no tool. The Telegram delivery and planner model response were emulated. |
| Catalog loading | Public provider lookups already default off with a per-source allowlist. Catalog and built-in adapter implementations were loaded together on the first provider lookup even if only one source was allowed; they did not all load at process startup. Load the approved adapter on demand. The directory and audit metadata still work without importing all the adapters. No SOC changes: this measurement does not identify it as a bottleneck. |

## Local measurements

Five fresh process runs per version, same environment, local SQLite and mocked fixed public record. Medians (not production Render numbers):

| Measurement | Wave 77 | Updated |
| --- | ---: | ---: |
| Catalog implementation modules loaded before lookup | 0 | 0 |
| After first single-source lookup | 42 | 1 |
| First lookup | 20.65 ms | 4.63 ms |
| Resident memory after first lookup | 96,524 KiB | 95,552 KiB |
| First `/api/v1/readyz` | 42.34 ms | 43.31 ms |
| Warm `/api/v1/readyz` after lookup | 1.96 ms | 1.97 ms |

The readiness result is effectively unchanged in this sample. This is not a hosted cold-start or free-tier capacity result. Reproduce with `python scripts/profile_public_catalog_local.py <checkout-root>`, or verify the import behavior with `tests/unit/test_public_catalog_lazy_loading.py`.
