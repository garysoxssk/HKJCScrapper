# Module II · implementation plan

[Main tracker](5df_tracker.md) · [Unit coverage](5df_unit_testing.md) · [Integration and release gates](5df_integration_testing.md)

**Design only.** The repository currently collects HKJC odds. The 5DF service, commands, schema and rollout below are proposed. Only the [provider audit](5df_pro_audit.md) and [candidate mapping survey](5df_tournament_mapping.md) have live data evidence. Neither an import nor a production rollout has been authorized.

## Delivery contract

- HKJC remains the price source. A 5DF problem never blocks an odds request. No trading, modelling, new bookmaker feed or automated historical import in this feature.
- Each enabled odds-covered game inherits `LIVE_AND_FINAL`, even for pre-match-only odds. Authorized saved manual odds enroll just that game. Merge overlapping parents by match, not market. A standalone football rule can add games but cannot downgrade inherited coverage.
- Apply [policy and command defaults](5df_controls.md) through one shared service. Start the Pro pilot with independent **120 s** live sampling. Optional `follow_odds` uses planned in-play price instants with the fixed schedule as fallback. A change of plan never retimes either feed.
- Wait for actual completion, including stoppage, extra time and shootouts. A disappearing live row, the end of an odds job and match minute are not FT. Use a trusted end timestamp or explicitly estimated first `finished` receipt. Resume live coverage and invalidate pending deadlines if play resumes.
- For new monitored games the first final is due **FT + 60 min**; correction-enabled modes recheck from **FT + 24 h** on spare quota. Both use the same anchor. Save a final revision only when facts change, but keep evidence of every successful check. Backfill already completed history once without a fresh wait. See the [capture mode matrix](5df_database.md#capture-modes-and-final-revisions).
- Allow use of the full verified account quota. Protect live and first finals; corrections and backfill use spare capacity only. No fixed percentage buffer. No global age cutoff, automatic raw-data deletion or fabricated live history. Report observation ages and permit only data available at the decision time.

## Phases and acceptance

Work in small test-first slices. Every phase must satisfy its [tracker gate](5df_tracker.md#delivery-gates); the unit and integration matrices own detailed cases. No real outbound traffic until the applicable isolation and budget checks pass.

### P0 · Isolation and acceptance criteria

Confirm the authorized test chat, operators, bot identity and deployment exclusions. Prepare the [Docker replica-set sandbox](5df_integration_testing.md#test-bot-and-docker-isolation) and a clean build context. Inventory startup notifications, existing jobs, database writes, active credentials and source account usage without logging secrets. Freeze the baseline, resource and latency limits, evidence location, staging authorization and rollback owner. Offline P1 can proceed independently.

**Exit:** I01 passes before the first connected service run. Neither local mode nor a test-looking session name proves isolation.

### P1 · Offline contracts and normalized data

Define the off-by-default `FIVE_DF_ENABLED` switch and `FIVEDOLLARFOOTBALL_API_KEY` secret boundary. No key for stored reads. Build typed single/list adapters against sanitized samples using the [API guide](5df_api_guide.md). Preserve UTC observations, ordered events, both sides, typed metrics, provider extensions, partial results and schema diagnostics. Keep unsupported fields null. Reject invalid identity, units or shape; do not convert absent data to zero. Start with one completed fixture, then batches. No live API traffic in this phase.

**Exit:** U01–U03 prove comparable normalized observations, including corrections, added time and field drift.

### P2 · Durable records, mapping and replay

Create only the [proposed collections and indexes](5df_database.md#collections-and-keys). Implement provider identity, approved edition/phase routes, fixture links, immutable captures, projection versions and as-of reads. Tournament routes always require review; automatic fixture resolution is allowed only within an approved route for a unique ordered alias pair and exact UTC kickoff. Keep unresolved candidates unjoined. Do not replace existing odds documents.

**Exit:** U04–U06 and I02–I03 prove uniqueness, linkage, partial-write recovery, replay and compatibility on real isolated MongoDB. Demonstrate one stored fixture from recorded data end-to-end.

### P3 · Request coordinator and shared settings

Implement the [coordinator](5df_request_coordinator.md) before enabling connected reads. All callers share canonical league/window/page requests, leases, send checkpoints, quota and verified plan settings. Include metadata, previews, retries and each page. A crash after sending may be ambiguous: never promise exactly-once HTTP. Fence stale owners and deduplicate stored observations.

Load one plan catalog and settings registry. Support revisions, preview, compare-and-swap apply, override/reset and replan of unsent work. Inherit HKJC transport defaults unless overridden. Preserve account usage through restarts and plan changes. Deny 5DF dispatch when the shared coordinator is unavailable.

**Exit:** U07–U10 and the service portions of I04–I06 pass, including two concurrent workers and controlled failures. Exercise the service boundary with independent clients here; repeat the same races with the real CLI and Telegram in P5.

### P4 · Odds enrollment, lifecycle and historical work

Connect discovery, saved manual requests and `--once` to durable intents behind the switch. Reconcile enabled parents on startup, rule changes and reschedules. Distinguish existing HKJC selector semantics from standalone filters. Preserve distinct trigger offsets in odds job IDs and the original interval grid on reload. The football worker must not reuse the odds-only job loader. Treat watch selectors as alternatives; an empty selector covers all discovered matches. Standalone selectors follow the table below.

| Policy field | Meaning |
|---|---|
| `ruleId`, `revision`, `name`, `enabled`, `origin` | Stable ID, audited changes, current-name uniqueness. Origin `watch`, `manual_odds` or `standalone`. Follow the enabled parent automatically; standalone rules start disabled. |
| `provider`, `scope` | `5df`; stable parent ID and scope fingerprint, explicit saved match, or standalone approved leagues with optional team/fixture restrictions. OR within lists, AND across standalone filters. Never issue a global team search. |
| `sections`, `captureMode`, `schedule` | Automatic: events + stats, live plus final. Inherit timing by default. Optional football cadence/offset overrides do not edit the watch rule. Standalone can narrow sections or select a lower-cost mode. |

Keep alert and transport settings at account level. Check expected work in MongoDB, not an unfiltered league scan. Preserve the separate HKJC empty-feed monitor. Implement [incident timing](5df_controls.md#warning-behavior), final revisions, spare-work pause/resume and [explicit historical manifests](5df_request_coordinator.md#adding-rules-and-backfilling). Pro access to opening rounds does not prove season completeness. Before import, freeze the cutoff, confirm all pages, compare unique IDs against an independent result set and report missing metrics and gaps.

**Exit:** U11–U14 and I07–I09 prove lifecycle, warnings and bounded backfill. No production import.

### P5 · CLI and Telegram interfaces

Use the same authorization, scope, preview, quota and persistence services for both interfaces. Publish no new slash-command family. Use the [existing-menu design](5df_controls.md#telegram--no-new-slash-commands), per-setting Why? text and matching offline CLI explanations. Build the service handlers first; command descriptions in Telegram are a separate, reversible test-chat change. Test the actual bot from Telegram Desktop, not just mocked callbacks.

**Exit:** U15–U17 and I10–I11 pass with the test bot. Repeat shared-admission and settings races through the actual interfaces. No production menu changes.

### P6 · Release qualification

Execute I12–I15 against the release candidate: controlled failures, live provider comparison through a full correction cycle, load and restart testing, a separate non-production AWS rehearsal, rollback and evidence review. Require unit thresholds and all mandatory integration cases. If waiting for a real match, leave the gate open. A provider audit, passing default pytest run or successful Docker build alone is insufficient.

**Exit:** attach results and sign-off for the immutable image. No unresolved critical defects, unexplained gaps or skipped mandatory tests. Changes require affected tests to be rerun.

### Production release

**P7.** Only after P0–P6 and separate explicit approval: deploy the same tested image with football **off**, confirm existing HKJC discovery and odds jobs, validate destination and scope, then enable an approved EPL pilot. Publish approved production command descriptions only after verifying production identity and backing up applicable scopes. Monitor queue age, HTTP usage, late slots, errors, duplicate attempts, mapping gaps, price joins, corrections and storage growth. Review one full live/final/recheck cycle before expanding. Bulk import requires its own approved manifest.

**Rollback:** disable new football work and metered commands; isolate uncertain sends, preserve quotas, checkpoints and research records. Restore prior image, reader, settings and Telegram command scope. Confirm odds health and no further football traffic. Never drop collections as rollback.

## CLI operations

CLI examples below follow `uv run python -m hkjc_scrapper.cli`. `football` is a new namespace; `--provider 5df` is the default. IDs in examples are provider IDs unless explicitly prefixed `--hkjc-id`. These are design examples, **not runnable today**.

| Proposed CLI suffix | Purpose |
|---|---|
| `football status` | Cached entitlements, remaining budget, effective cadence, last success, stale feeds, unresolved links, quarantine count. |
| `football tournaments list --pending` / `football tournaments show --code UCL` | Show HKJC IDs, candidate 5DF IDs, phases, entitlement, sample evidence and current decisions. |
| `football tournaments approve --route ID --revision N --reason TEXT` | Approve one reviewed partition. Also reject or retire by new revision. CLI operators only. |
| `football rules preview --watch-rule ID` | Show inherited live + final work, blocked matches, distinct league pages, quota forecast and historical gaps. |
| `football backfill --watch-rule ID --from YYYY-MM-DD --until YYYY-MM-DD --dry-run` | Freeze matching fixtures and edition routes; execute only `football backfill --confirm MANIFEST_ID`, resume via `--resume RUN_ID`. Never silently broaden to a whole league. |
| `football list --league 4160026622 --date 2026-12-27 --tz Asia/Hong_Kong` | Preview fixtures from the API, no saves. Show kickoff, teams, 5DF ID and link state. |
| `football fetch --fixture 1443262292 --include events,stats --no-save` | Preview one expanded match. Omit `--no-save` for a one-time capture (live sample or final comparison according to status). Require an approved in-scope league and fixture; manual selection cannot bypass scope. |
| `football fetch --hkjc-id MATCH_ID --include events,stats` | Resolve an approved link only. Reject missing or ambiguous mappings. |
| `football fetch --league 4160026622 --date 2026-12-27 --tz Asia/Hong_Kong` | One-day batch. Convert midnight bounds to UTC; default both sections. Report partial pages and failures. |
| `football fetch --live --rule RULE_ID --no-save` | Preview live fixtures selected by one football rule, without enabling it. |
| `football backfill --league 4160026622 --from 2026-12-01 --until 2026-12-08 --dry-run` | Local estimate, exclusive end. Approve only this frozen scope via `--confirm MANIFEST_ID`. |
| `football backfill --league 4160026622 --season 26/27 --mode FINAL_ONLY --dry-run` | Plan a season-to-date import using locally verified coverage. Pin the cutoff before writing; require confirmation. |
| `football reconcile --fixture ID --no-save` | Preview changes against the accepted final. A confirmed write records the check and only appends a changed final. |
| `football show --fixture 1443262292 --as-of 2026-12-27T02:00:00+08:00` | Stored-only view including age, coverage and versions. Report no eligible snapshot rather than using a later result. |
| `football events --fixture 1443262292 --type corner --side away` | Stored timeline from one snapshot; allow minute range and `--as-of`. |
| `football history --fixture 1443262292 --metric xG --join-odds CHL` | Side-by-side series with odds age, mapping and missing data. Require an approved link for the join. |
| `football links list --pending` / `football links approve --fixture ID --hkjc-id ID --revision N --reason TEXT` | Review candidates. Also support `reject` and `unlink`; require expected revision and reason for changes. |
| `football rules add --name EPL --league 4160026622 --sections events,stats --mode LIVE_AND_FINAL` | Create a disabled independent rule. Automatic odds follow needs no extra command. |
| `football rules list` / `football rules show RULE_ID` / `football rules preview RULE_ID` | Inspect scope, quota estimates, selected fixtures and next run without writing. |
| `football rules edit RULE_ID --revision 1 --mode FINAL_WITH_RECONCILIATION` | Validate budget, show diff and create a new revision. Reject a stale editor. |
| `football rules enable RULE_ID --revision N` / `disable RULE_ID --revision N` / `delete RULE_ID --revision N --confirm` | Reconcile future work. Require current revision for mutations; never delete match data. |
| `football jobs` / `football quarantine list` / `football replay --capture ID --mapper VERSION --dry-run` | Inspect runtime and rejected data; restrict reprocessing to authorized CLI operators. |

Gate all API operations on configured scope, except authorized mapping validation and account metadata checks. Only standalone policies can be directly edited or deleted. Use settings for football timing overrides and the HKJC parent for inherited scope. Reject live cadence on a final-only rule, scheduled corrections on `FINAL_ONLY`, incompatible selectors, unknown sections, invalid intervals, naive as-of timestamps and unbounded ranges. Default date-only input to HKT and display the resolved window. `--no-save` may consume API quota but never persists football data. `--dry-run` uses local evidence only; mark uncertain estimates. Reads from MongoDB must never silently trigger a paid API request. Support machine-readable `--json`, clear partial-success status and nonzero exits for incomplete runs.

**Settings:** [CLI syntax](5df_controls.md#cli-proposal) and [field help](5df_controls.md#settings-help-registry) live in one document. Local settings previews, stored reads and `--dry-run` do not call providers. A requested account verification or confirmed plan activation may spend a metered status call. `--no-save` is an API preview, not a free operation. It writes no research rows or schedules; required quota and request-control records still apply.
