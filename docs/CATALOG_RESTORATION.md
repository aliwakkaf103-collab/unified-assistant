<!-- catalog-overview:start -->

# Unified catalog restoration

- Original historical roster: **82/100** received a verified upstream example on the recovered source. **18** are held with their exact individual reasons.
- New references: **85**, separate from historical restoration and not a deployment count.
- Latest full repeat: **118/122** at 2026-12-16 14:17:16 Damascus time (79/82 historical, 39/40 then-new). Subsequent selected batches verified 45 new examples in 17 checks. Latest check included in this audit: 2026-12-16 15:26:12 Damascus time. These were not one simultaneous pass.
- Local clean replay: **391** focused tests, **15** synthetic web/Telegram scenarios, **231** API operations checked. No production turn or deployment was verified.
- MCP and skill references: **1,086** MCP metadata rows and **73** inert skill drafts. **0** external MCP connectors verified, **0** activated, **0** archived skills installed or executed.

[Current Arabic ledger](integrations/RECOVERY_CURRENT_AR.md) · [Current audit evidence](integrations/recovery-wave69-evidence.json) · [New-reference scope index](integrations/catalog-new-reference-scopes.json) · [Original held reasons](integrations/RECOVERY_WAVE17_AR.md)

<!-- catalog-overview:end -->

## Earlier checkpoints, retained for history

See [Arabic restoration ledger](integrations/RECOVERY_WAVE10_AR.md) and
[exact example URL and result data](integrations/recovery-wave10-evidence.json).
The build read succeeded for 36 restored and 3 new routes in the documented
check. The independent wave 09 repeat returned 35/36 historical source-marked
results (TfL unavailable in that pass, fixture passed). The subsequent build
check returned TfL successfully. This is not a service availability promise.

Wave 11 restored Hackage, Docker Hub tags, npm package metadata, V&A objects,
Clojars, IBGE states, OpenAlex works, Wiktionary, and xkcd. That checkpoint's ledger:
[Arabic summary](integrations/RECOVERY_WAVE11_AR.md),
[machine-readable evidence](integrations/recovery-wave11-evidence.json).

Wave 12 restores Cat Fact, Open Trivia Database, The Trivia API, Library of
Congress book search, Openverse image metadata, On This Day, MangaDex, Bitfinex,
Gemini, Bitstamp, Coinlore and Blockstream. That checkpoint's evidence:
[Arabic ledger](integrations/RECOVERY_WAVE12_AR.md),
[machine-readable evidence](integrations/recovery-wave12-evidence.json).

Wave 13 restored nine more references. That checkpoint's ledger: [Arabic summary](integrations/RECOVERY_WAVE13_AR.md) and [audit JSON](integrations/recovery-wave13-evidence.json). In this repeat, 65 of 66 restored and all 3 new adapters answered. Previously verified MetaCPAN did not answer this repeat.

Wave 14 restored six historical references. All 72 historical and all 3 new adapters answered their fixed examples; MetaCPAN answered this repeat after wave 13 unavailability. [Arabic ledger](integrations/RECOVERY_WAVE14_AR.md) and [audit JSON](integrations/recovery-wave14-evidence.json). Nothing was activated or deployed.

Wave 15 restored five historical references. All 77 historical and 3 new adapters answered their fixed examples; the sports board verified an empty date, not a scheduled game. [Arabic ledger](integrations/RECOVERY_WAVE15_AR.md) and [audit JSON](integrations/recovery-wave15-evidence.json). Nothing was activated or deployed.

Wave 16 restored three bounded historical references. In this repeat, 79 of 80 restored and all 3 new adapters answered; MusicBrainz, verified previously, did not answer. [Arabic ledger](integrations/RECOVERY_WAVE16_AR.md) and [audit JSON](integrations/recovery-wave16-evidence.json). Nothing was activated or deployed.

Wave 17 restored two bounded historical references. All 82 historical and 3 new examples answered, including MusicBrainz after wave 16 unavailability. Remaining 18 are classified individually in the [Arabic ledger](integrations/RECOVERY_WAVE17_AR.md) and [audit JSON](integrations/recovery-wave17-evidence.json). Nothing was activated or deployed.

Wave 18 added an ordinary UK Legislation metadata adapter, bringing new verified adapters to 4 (3 fiscal plus 1 ordinary). Historical recovery unchanged at 82 of 100; same 18 pending and same blockers. Latest source repeat: 81 historical and 4 new responded; WoRMS was unavailable in this pass. [Arabic update](integrations/RECOVERY_WAVE18_AR.md) and [audit JSON](integrations/recovery-wave18-evidence.json).

Wave 19 added two new ordinary references (Tokyo JMA forecast and Norges Bank USD/NOK reference rate). Historical restoration remains 82/100 with the same 18 pending, and the new adapter count is 6. All 88 fixed examples returned. [Arabic update](integrations/RECOVERY_WAVE19_AR.md) and [audit JSON](integrations/recovery-wave19-evidence.json).

Wave 20 added a Toronto station observation and a German National Library record lookup. New adapter count is 8; the historical roster is unchanged at 82 of 100, with the same 18 pending. Latest repeat: 81 of 82 historical (MusicBrainz unavailable), all 8 new. [Arabic update](integrations/RECOVERY_WAVE20_AR.md) and [audit JSON](integrations/recovery-wave20-evidence.json).

Wave 21 added Canadian Parliament bill metadata and the NOAA Space Weather Kp estimate. New count 10, historical unchanged at 82 of 100 and same 18 pending. Repeat: 80 historical and 10 new returned source-verified responses. [Arabic update](integrations/RECOVERY_WAVE21_AR.md) and [audit JSON](integrations/recovery-wave21-evidence.json).

Wave 22 added the Lisbon IPMA forecast, UN SDG title lookup, and BIS U.S. policy midpoint, bringing new references to 13 without changing the 82 historical and 18 pending. All 95 upstream examples responded. Existing opt-in directory now carries selected bilingual examples. [Consolidated Arabic ledger](integrations/RECOVERY_CURRENT_AR.md) and [audit JSON](integrations/recovery-wave22-evidence.json).

Wave 23 verified three targeted new references: historical IMF Germany real GDP growth, EU language authority label, and Statistics Sweden population table metadata. Counts: 82 historical (same 18 pending), 16 new. The last full repeat remains wave 22 with 95 checked; wave 23 audited only the three new fixed cases. `scripts/catalog_restoration_audit.py --only ADAPTER_ID` can check selected known examples, without marking unselected rows as rechecked or contacting pending providers. [Consolidated Arabic ledger](integrations/RECOVERY_CURRENT_AR.md) and [audit JSON](integrations/recovery-wave23-evidence.json).

Wave 24 added dated RBA FX, exact crates.io release metadata and a Deezer album record. New count 19; 82 historical restorations and the same 18 pending. Full repeat: 80 historical and 19 new, with fixed OSDI METAR not validated and WoRMS reporting a bounded transport diagnostic. The audit records diagnostic codes/status only, not upstream body text or headers. [Arabic ledger](integrations/RECOVERY_CURRENT_AR.md) and [audit JSON](integrations/recovery-wave24-evidence.json).

Wave 25 verified three targeted new metadata references: Hub’Eau hydrometry station, Apple U.S. album catalog, and CRAN package metadata. Historical still 82/100 with the same 18 reasons; new count 22. Last full repeat remains wave 24 (101 scopes, 99 verified). [Consolidated Arabic ledger](integrations/RECOVERY_CURRENT_AR.md) and [audit JSON](integrations/recovery-wave25-evidence.json).

Wave 26 added official Germany 2025 final national turnout, a fixed National Archives Magna Carta catalog record, and exact conda-forge release license metadata. New count 25, historical still 82/100 and same 18 reasons. Last full repeat remains wave 24 (101 checked, 99 verified); both later three-source targeted batches passed. [Consolidated Arabic ledger](integrations/RECOVERY_CURRENT_AR.md) and [audit JSON](integrations/recovery-wave26-evidence.json). Offline gate: `python scripts/check_catalog_ledger.py --evidence docs/integrations/recovery-wave26-evidence.json` under the same project Python environment as the audit.

Wave 27 added Stack Overflow aggregate question/answer counts and OpenStreetMap Taginfo library-object counts. New count 27; historical still 82/100 with the same 18 reasons. The two new examples responded on targeted checks. The last inventory repeat remains wave 24 (99/101): do not conflate those timestamps. Stack Exchange transport observes the one-minute minimum and extends it when the response requests backoff. [Consolidated Arabic ledger](integrations/RECOVERY_CURRENT_AR.md) and [audit JSON](integrations/recovery-wave27-evidence.json).

Wave 28 added three targeted ordinary references: Mauna Loa monthly CO2, the Swiss BLN landscape map layer, and the public WHO basic drinking-water indicator title. New count 30; historical remains 82/100 with the same 18 reasons. All three selected examples verified; last full inventory repeat still wave 24 with 99 of 101 checked examples verified. [Consolidated Arabic ledger](integrations/RECOVERY_CURRENT_AR.md) and [audit JSON](integrations/recovery-wave28-evidence.json).

Wave 29 added Norway table metadata and Poland territorial subject metadata. New count 32; historical unchanged at 82 of 100, with exactly the same 18 pending. Iceland was not registered or counted after an HTTP 429. [Consolidated Arabic ledger](integrations/RECOVERY_CURRENT_AR.md) and [audit JSON](integrations/recovery-wave29-evidence.json).

Local reproducible fixture gate: `python scripts/run_catalog_regressions.py --evidence docs/integrations/recovery-wave29-evidence.json`. The runner starts with synthetic settings, omits deployment credentials, and guards Python fixture networking to loopback. It is not a general OS sandbox. Public example checks remain a separate explicit operation.

Wave 30 added ENERGY STAR exact refrigerator catalog metadata, CPSC recall notice by exact public ID, and one reviewed NSF museum education award record. New count 35; unchanged 82 historical and 18 pending. The three selected examples passed. [Consolidated Arabic ledger](integrations/RECOVERY_CURRENT_AR.md) and [audit JSON](integrations/recovery-wave30-evidence.json).

Wave 31 added exact BBC programme metadata and the archived 2023 British Formula One meeting date, for 37 new and unchanged 82 historical/18 pending. The audit merger (`scripts/merge_catalog_evidence.py`) accepts only distinct passing new examples, preserves prior row timestamps and historical blockers, and refuses to reinterpret selected runs as full inventory repeats. [Consolidated Arabic ledger](integrations/RECOVERY_CURRENT_AR.md) and [audit JSON](integrations/recovery-wave31-evidence.json).

Wave 32 added ERA5 catalog metadata, one public Mt. Fuji terrain-grid reference, and the historic OpenFEMA Texas Harvey declaration. New count 40, historical 82/100 with 18 unchanged pending. Full repeat: 118 of 122 fixed examples (79 historical and 39 new). Previously verified CelesTrak, NASA close approaches, WoRMS and the EU language record failed this repeat; ledger preserves separate reasons. [Consolidated Arabic ledger](integrations/RECOVERY_CURRENT_AR.md) and [audit JSON](integrations/recovery-wave32-evidence.json).

Wave 33 added an astronomical full-moon calendar lookup, BnF title metadata, and Project Gutenberg ebook metadata. New count 43; unchanged 82 historical and 18 pending. Three selected examples passed; wave 32 remains the last full repeat (118/122). [Consolidated Arabic ledger](integrations/RECOVERY_CURRENT_AR.md) and [audit JSON](integrations/recovery-wave33-evidence.json).

Wave 34 added two exact public educational references and one static Swiss station catalog record. New count 46; unchanged 82 historical and 18 pending. Three new selected checks passed; six new references have been verified across waves 33–34 since the wave 32 full repeat (118/122). [Consolidated Arabic ledger](integrations/RECOVERY_CURRENT_AR.md) and [audit JSON](integrations/recovery-wave34-evidence.json).

Wave 35 is a fixture-safety checkpoint with no new source claims. Synthetic web and Telegram prove the same source tag is stored, external result content stays out of later model history, forwarded lookup text does not dispatch, and a provider outside the operator allowlist receives no call. Added explicit Syrian-Arabic aliases tied to validated public BBC, ENERGY STAR, and BnF IDs. Evidence remains wave 34: 82 historical, 46 new, 18 pending.

Wave 36 added one reviewed OSF education project, one Zenodo SciPy citation and one Software Heritage SciPy origin reference. New count 49; exact historical partition still 82/100 with 18 pending. Catalog ingress and audit now use a shared explicit static registry, with duplicate identity rejection and no plugin discovery or allowance changes. [Consolidated Arabic ledger](integrations/RECOVERY_CURRENT_AR.md) and [audit JSON](integrations/recovery-wave36-evidence.json).

Wave 37 added fixed Steam Portal 2 and Radio Browser BBC World Service catalog references. New count 51, unchanged 82 historical with the same 18 pending. Both verified in a selected run, not a full repeat. [Consolidated Arabic ledger](integrations/RECOVERY_CURRENT_AR.md) and [audit JSON](integrations/recovery-wave37-evidence.json).

Wave 38 is a documentation and discoverability checkpoint. The same 51 newer adapters now have checked Arabic and English examples. Offline help can page through only enabled examples or select one exact enabled adapter ID. Invalid selectors return locally without dispatch. The fixed examples are now shared by help and source audit, reducing drift. No provider was newly enabled or contacted in this wave. Live evidence remains wave 37 (latest selected) and wave 32 (latest full repeat).

Wave 39 added fixed public ESO and NOIRLab image-archive titles and the MIT Linear Algebra course archive record. New count 54, historical still 82/100 and same 18 pending. All three targeted source checks passed; no images or course files downloaded. The HTML title reader is shared and recognizes exact reference pages without executing them or following their links. [Consolidated Arabic ledger](integrations/RECOVERY_CURRENT_AR.md) and [audit JSON](integrations/recovery-wave39-evidence.json).

Wave 40 hardens the offline ledger gate without any new provider checks or changes to the inventory. It recomputes full and selected counts from row outcomes, rejects rows relabeled with the wrong check mode or time, verifies exact selected batch IDs and checks the unchanged 18 blocker records against Wave 17. The blocked IDs and their original batches are shared as a dependency-free roster so evidence checks do not load the app. The ledger shows the time for each selected result.

Wave 41 added three successfully selected public checks: the exact Spanish national CPI index for December 2025 (historical index points, not inflation), the INEGI Mexico CPI reference page and EIA Solar explained. This brings the separate new bucket to 57; 82/100 historical and the same 18 pending. No fresh full repeat or production changes. [Consolidated Arabic ledger](integrations/RECOVERY_CURRENT_AR.md) and [audit JSON](integrations/recovery-wave41-evidence.json).

Wave 42 makes the Arabic ledger reproducible from repository files, with no environment or external data access needed. It stops for an unreviewed Arabic label, diagnostic change, changed pending blocker, or MCP/skill execution outside its scope. Regenerate with `python3 scripts/render_catalog_ledger_ar.py --evidence docs/integrations/recovery-wave41-evidence.json`, or add `--check docs/integrations/RECOVERY_CURRENT_AR.md` to verify without writing. Test totals come from `docs/integrations/catalog-local-verification.json`, which must be updated from the confirmed clean replay when the fixture pack changes. No new upstream checks or count change.

Wave 43 adds a deterministic [new-reference scope index](integrations/catalog-new-reference-scopes.json) for all 57 entries, with a local source pointer on each item. It reads the archived scope notes rather than replacing narrower older scopes with the newest batch. The first three fiscal references use their reviewed adapter code. The validator rejects conflicts, missing scopes and attempts to include historical items. It does not contact or activate providers.

Wave 44 adds the exact titles and record addresses for Bibliotheca Alexandrina's Manuscripts Center, Louvre object cl010332186, and the Royal Museums Greenwich historic Prime Meridian article. New bucket 60; historical remains 82/100 and the same 18 pending. The title parser can require one exact record address from the page head for generic or potentially misleading titles. A candidate at Te Papa returned a page but did not satisfy the adapter's strict head validation, so it was dropped rather than counted. No full repeat or production checks. [Arabic ledger](integrations/RECOVERY_CURRENT_AR.md) and [audit JSON](integrations/recovery-wave44-evidence.json).

Wave 45 adds natural Syrian Arabic and English directory requests, page numbers in Arabic-Indic and Eastern Arabic-Indic digits, and visible IDs next to the enabled examples. Users can copy an ID to select one example. The directory remains offline, rejects invalid selections and never lists disabled sources. The inventory, fingerprints and source-check times are unchanged.

Wave 46 adds a web and Telegram acceptance fixture for natural Arabic discovery and excluded IDs. Nothing is fetched from providers. The local regression driver now compares published fixture totals against passing pytest JUnit results, the successful acceptance scenarios and the checked API operation count, rather than accepting manually inflated results.

Wave 47 adds a conservative dedup check: a new counted reference cannot use the same source host as another counted reference. Original historical IDs remain intact, including original routes which happen to share a host. The check is a floor, not a claim that aliases or different service subdomains are independent. Related sources still need review before counting. No new provider checks or inventory changes.

Wave 48 adds three fixed documentation pages with successful selected checks: Git Project git-status, PostgreSQL 19 numeric types and the official SQLite project overview. Source reads return a citation and title only and do not access repositories or databases. An attempted GNU Bash documentation route did not pass the adapter transport check and was not added. New bucket 63, historical 82, exact pending 18. [Arabic ledger](integrations/RECOVERY_CURRENT_AR.md) and [audit JSON](integrations/recovery-wave48-evidence.json).

Wave 49 keeps provenance on explicit exports: sourced assistant replies carry their source as JSON metadata and a plain heading in Markdown and in the caller's own existing email-summary body. The original text remains part of the requested user-facing transcript. User turns are not attributed from attachment content, and model-history protection remains unchanged. A synthetic web scenario checks both export formats; no mail was sent, no production services contacted.

Wave 50 adds an offline validator for the saved MCP ingestion snapshot. The known 1,086-row artifact was checked against its recorded checksum. The verifier rejects fields outside the reference-only schema and verifies exact distinct identities and zero activation. It compares two saved snapshots only, labeling missing entries as not seen rather than removed. No repository, external MCP server, registry or skill was contacted or activated.

Wave 51 checks the saved skill-draft manifest offline from the same inert schema the importer uses. The real 73-row artifact (53 Marketing and 20 Agensi) passed: all 73 member digests are distinct with zero tools or permissions and no executed skills. Original archives and prose were not revisited.

Wave 52 adds an offline replay kit with the exact historical base source tree, cumulative patch, both SHA-256 checksums and the Arabic ledger. The replay verifies the archive and patch bytes, independently recomputes the base Git tree, rejects unsupported archive members and applies in disposable scratch by default. An optional new output directory contains only the replayed source and not a Git repository. No remote access, upload, install or deployment is needed.

Wave 53 adds verified fixed Arabic-learning references from BYU Arabic Corpus, Al Jazeera Learning Arabic grammar and the King Salman Global Academy SIWAR initiative. No user text is sent upstream, and no corpus searches are made. Two alternate corpus/dictionary candidates returned a challenge or rejection page, so neither was counted or registered. New bucket 66, historical 82, pending remains 18. [Arabic ledger](integrations/RECOVERY_CURRENT_AR.md) and [audit JSON](integrations/recovery-wave53-evidence.json).

Wave 54 adds three independently selected municipal catalog references: Chicago parks boundary dataset metadata, Seattle library checkout dataset metadata, and the Baltimore community-area tree canopy catalog page. No map geometry, circulation rows or current canopy percentages are fetched or claimed. New bucket 69, unchanged historical 82 and pending 18. [Arabic ledger](integrations/RECOVERY_CURRENT_AR.md) and [audit JSON](integrations/recovery-wave54-evidence.json).

Wave 55 adds exact local-library catalog metadata from Analyze Boston, Paris Data and Toronto Open Data. The route validates the public dataset record and its publisher without visiting data resource addresses, checking account state, searching collections, or claiming availability. New bucket 72, historical 82 and same 18 pending. [Arabic ledger](integrations/RECOVERY_CURRENT_AR.md) and [audit JSON](integrations/recovery-wave55-evidence.json).

Wave 56 implements the offline merge half of MCP metadata checkpoints with fixture-only coverage. It requires a complete saved cursor chain, stable overlap cutoff and per-version timestamps, preserves affirmative deletion/deprecation records and never infers absence-based removals or activation. No live registry refresh, scheduling, external connector checks or count changes.

Wave 57 adds exact public catalog entries for Dublin City Council library data and Barcelona museum and exhibition data. The candidate Helsinki route returned HTTP 403 in the adapter check and was dropped without retry. No underlying rows, opening times, current events or ticket availability are read. New bucket 74, unchanged 82 historical and exact 18 pending. [Arabic ledger](integrations/RECOVERY_CURRENT_AR.md) and [audit JSON](integrations/recovery-wave57-evidence.json).

Wave 58 adds MDN's exact HTML dir documentation and the public Hugging Face model metadata for `openai/whisper-tiny`, validated as a speech recognition record. No model files, execution, audio submission, hosting or activation. The Android localization candidate was over the current full-response budget and not added. New bucket 76, unchanged 82 historical and 18 exact pending. [Arabic ledger](integrations/RECOVERY_CURRENT_AR.md) and [audit JSON](integrations/recovery-wave58-evidence.json).

Wave 59 turns the exact 18 historical holds into a runtime guard for this local build. The static catalog and audit reject scope drift, and the directory and provider dispatch ignore a held ID even if it appears in a mistaken operator allowlist. The offline regression compares the guard to the original Wave 17 evidence and exercises an accidentally staged synthetic entry without any network reads. No held provider was queried and no status or count changed.

Wave 60 gives the English document a checked current summary paired with the Arabic ledger and keeps the earlier wave text explicitly historical. It adds no provider verification or production change.

Wave 61 adds exact public titles for Waterloo CEMC open mathematics courseware and Matplotlib 3.11.2 Histograms documentation. No lecture content, examples, enrollment, or code execution. New bucket 78; no change to the original 82/18 split. [Arabic ledger](integrations/RECOVERY_CURRENT_AR.md) and [audit JSON](integrations/recovery-wave61-evidence.json).

Wave 62 adds exact documentation citations for pandas Series.mean and Vega-Lite aggregation. Neither route processes user datasets, renders charts or runs documentation examples. New bucket 80, unchanged historical 82 and exact 18 pending. [Arabic ledger](integrations/RECOVERY_CURRENT_AR.md) and [audit JSON](integrations/recovery-wave62-evidence.json).

Wave 63 checks catalog coexistence: all 242 current fixed inputs (82 historical examples plus two language examples for each of the 80 new references) hit the same synthetic request target alone, with the reviewed catalog together, and alongside the older built-in routes. It is one offline regression test covering those inputs, not 242 new integrations or external requests. No inventory change.

Wave 64 makes the 82 original reviewed examples discoverable in a separate offline directory, including 12 tested Arabic phrases. Its data comes from the same fixed examples used by the live-source audit. It only shows allowlisted routes and flags when the Arabic page includes an English command. The new-source directory remains distinct. The coexistence regression now covers 254 fixed inputs, and a synthetic web/Telegram scenario verifies the restored directory never makes a provider request. No upstream results or activation changed.

Wave 65 pins the allowed query parameters for five known metadata endpoints, rejecting arbitrary arguments before HTTP, cooldown or audit URL storage. Operator lookups still default off. Synthetic transport fixtures show the exact reviewed queries make one mock request, and off-scope ones make none. No production change or new upstream results.

Wave 66 adds a verified fixed Melbourne 2024 garden-bed inventory record and the Met Office HadUK-Grid historical climate overview. No map geometry or forecasts retrieved. The OpenIntro candidate did not validate through the adapter and is not staged or counted. The new bucket is 82, separately from 82 of 100 original restored and the same 18 held. [Arabic ledger](integrations/RECOVERY_CURRENT_AR.md) and [audit JSON](integrations/recovery-wave66-evidence.json).

Wave 67 adds a local preview for a deliberately chosen list of reviewed catalog IDs. `python3 scripts/preview_catalog_allowlist.py --evidence docs/integrations/recovery-wave66-evidence.json --ids-file selected-ids.txt` reads one exact ID per line and reports saved verification dates, repeat failures, and the runtime character limit. It rejects held, unknown, duplicate and wildcard IDs. No environment, credentials, network, configuration, or activation is touched. Actual rollout remains separately reviewed and unstarted.

Wave 68 fixes the PoetryDB citation to use the actual percent-encoded URL; earlier raw path text remains in immutable evidence. The outbound route is narrowed to the original reviewed public Emily Dickinson example, so a differently named person's name is not sent. An [independent one-source recheck](integrations/POETRYDB_LINK_RECHECK.json) verified the same historical identity. It did not alter the full inventory evidence or any counts.

Wave 69 adds three exact cultural catalog references from Uruguay, Chile and Colombia. Verified catalog identity and attribution only, without retrieving venues or dataset rows or signing into library accounts. Shared CKAN and Socrata validators enforce record identity and official publication status. The new bucket is 85; historical remains 82 with the same 18 held. [Arabic ledger](integrations/RECOVERY_CURRENT_AR.md) and [audit JSON](integrations/recovery-wave69-evidence.json).
