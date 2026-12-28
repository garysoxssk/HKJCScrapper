# Module II — 5DF collection and HKJC integration plan

**Capture policy approved. Implementation pending. None of the new commands, collections or flags exist yet.** Read the [schema and diagram](5df_database.md), [5DF reference](5df_api_guide.md) and [existing commands](commands.md) first. See the [request flow](5df_request_coordinator.md), [Graphviz JPG](5df_request_coordinator.jpg) and [tournament mapping audit](5df_tournament_mapping.md). [Config and interactive Telegram design](5df_controls.md) · [Pro audit](5df_pro_audit.md).

## Goal and boundaries

Collect football state, events and statistics independently of HKJC odds. Link both streams for point-in-time analysis. A 5DF outage, disabled rule or incompatible response must not block an HKJC odds job. Keep existing odds commands, markets and configured times compatible. When Module II is enabled, saved odds selections also enqueue football coverage; read-only operations do not. No new bookmaker integration, modelling or bet execution in this phase.

**First useful milestone:** manually fetch a single EPL fixture, persist one replayable capture and snapshot in an isolated database, then read the two sides and timeline offline. Next add a date batch, linking and automated rules. Pro verified read-only; no production rollout assumed.

## Capture policy — updated 29 December 2026 HKT

**Implementation and rollout pending.** Timing below shows editable defaults, not constants. The [controls contract](5df_controls.md) defines inheritance, fixed intervals and optional odds-following. 5DollarFootballAPI (5DF) supplies football facts. HKJC remains the source of execution prices. Use the [snapshot and revision contract](5df_database.md) for all modes.

| Rule mode | When to collect | What to retain |
|---|---|---|
| `FINAL_ONLY` | Historical default: one expanded fetch per completed fixture, batched by league. For a newly finished fixture in this mode, wait until FT + 15 min. | One initial final snapshot, including both sides, half splits and the complete available timeline. No scheduled repeat or invented live history. |
| `LIVE_AND_FINAL` | Required for every odds-covered game, including new tournaments and pre-match-only odds selections. Use the configured live schedule (Pro starts at **120 seconds**, independent of HKJC), then FT + 15 min and a spare-quota correction check from FT + 24 h. | Keep each due live sample, even if unchanged. Store a distinct final, then append a final revision only for a meaningful correction. |
| `FINAL_WITH_RECONCILIATION` | Standalone only: FT + 15 min and spare-quota check from FT + 24 h, no live sampling. | Same final and correction rules. No default 72-hour poll. |

**Why:** a complete timeline identifies the scoring side and corner-taking side by match minute. It cannot recover the evolving xG, attack pressure, shot counts, provider delays or odds available to a live decision. The 5DF feed does not supply scorer names or starting lineups. A future source can add those facts without rewriting 5DF history.

- Use the provider's trusted full-time timestamp if supplied; otherwise anchor FT to the first observed `finished` status and label it an estimate. Both offsets run from that same anchor, not from scheduled kickoff or from the previous check. A historical backfill is already finished: fetch once now, not after a new 24-hour wait.
- On loss from the live feed, query fixture status; absence alone is not FT. Handle delays, stoppage time, penalties, postponements and abandonments explicitly. Only publish a completed final after status and coverage validation. If late, run one overdue final check, record missed slots and do not simulate old polls. On a failed check retry within budget; never count failure as unchanged.
- Follow HKJC selections and kickoff changes. Use an independent interval or align to actual planned odds instants without blocking either feed. Preserve configured odds intervals and windows. Persist actual receipt and availability times. Do not treat similarly scheduled requests as simultaneous or infer a tick price at the exact event minute.
- A recheck updates the audit trail even when unchanged. For example, **two identical finals = two captures and one final snapshot**. A corrected score or rescinded card yields a second final revision, not an overwrite. A 90-minute match is not a fixed quota of observations: the feed may start late or end after extra time.
- For future Bet365 or other bookmaker data, store price observations independently by fixture, bookmaker, market, line and time. A changed price must not create a corrected football result. Bookmaker ingestion is outside this delivery.

### Full-season backfill gate

**Pro verified, import not authorized.** The [read-only audit](5df_pro_audit.md) found 499 finished games across the four main routes and 90 separate UCL qualifiers. EPL returned 170 rather than the earlier Free 120. Opening rounds were accessible; xG gaps and event mismatches remain. Recheck actual plan, retention and scope at import time.

1. Before each import, verify `/status`, competitions and seasons. Probe the earliest matchday and a recent completed match with `events,stats`. Never assume a successful season request includes fixtures outside the plan window.
2. Resolve the season label per league. Freeze a UTC kickoff window from season start to the reporting cutoff, enumerate finished fixtures in ascending order and compare unique IDs with an independent results list and provider coverage. Investigate gaps, duplicates, postponed games, errors and missing sections. Report coverage by metric, especially xG.
3. Present a dry-run manifest, expected pages, storage and gaps. After approval, resume by checkpoint, skip existing equivalent finals, and never overwrite a live observation. Verify counts and sample both early and recent games. No historical 5DF result can recreate missing HKJC price history. Pin the rule scope and applicable tournament/fixture revisions. Use spare quota per page, not an entire run reservation; re-preview on scope changes.

## Operating decisions

Start Pro at **two minutes** per live fixture, configurable independently of odds. One page each for four leagues means 120 calls/hour on average and four calls when all four slots coincide. Count pagination, status, retries and live bursts before admitting spare work. Keep five minutes available as an alternative. Do not retime jobs on a plan switch without explicit confirmation.

The [ten controls and their rationale](5df_controls.md#operating-controls-and-rationale) distinguish scheduling and quota settings from research filters, failure handling and retention decisions. First validate actual latency, failure rates and storage growth in the pilot. No automatic purge.

## Phase 0 — planning and decisions

- Confirm `/status` and league access before activation. Pro returned all four target competitions. Require approved routes and rule scope; access alone does not enroll games. An excluded league is not a zero-game result.
- Agree v1 metrics, source-to-core mappings, approved fixture aliases, handling of delayed/postponed fixtures, version labels and acceptable price age. Reserve nullable lineup, formation and injury fields; do not promise them from 5DF.
- Use shared rolling account limits with headroom for live and initial finals. Authorize operators for rule changes, link approval, backfill and replay. Confirm data rights, retention and storage costs before rollout. Model preset windows, independent sampling and callbacks in the [controls specification](5df_controls.md).
- Record sanitized samples for single, expanded list, dedicated events and statistics, empty, partial, corrected and unsupported responses. Record only non-secret request parameters. Confirm MongoDB supports transactions for link revisions, quota admission and fenced checkpoints. For any selected candidate in the [full tournament inventory](5df_tournament_mapping.csv), verify its edition and access before enabling its route. Never treat this file as direct routing config.

**Exit:** agree the examples below, a one-league pilot, validation thresholds and a rollback owner. Resolve any ambiguity about mapping before enabling automatic links.

## Phase 1 — build the read path and contract tests

1. Add an off-by-default `FIVE_DF_ENABLED` setting and optional `FIVEDOLLARFOOTBALL_API_KEY` to `config.py`. Validate the key only when calling 5DF. No key required for stored reads. Use a protected AWS secret later; never log a key or commit an env file. Load one versioned plan catalog and one validated settings schema. Never introduce per-plan environment flags or rate constants in call sites. Use documented policy defaults only at initialization.
2. Add a separate 5DF client and typed response adapters, not extra HKJC GraphQL queries. Isolate timeout, retry and entitlement handling. Use a shared account rate budget, not one limiter per match. HTTP 401/403 stop the affected operation; 429 respects `Retry-After`; bound retries for temporary failures. Stop pagination on repeated pages. Require one gateway for every page, retry, preview and metadata call. Start with mocked HTTP; provision the shared MongoDB quota and request records before any real traffic. No implicit HTTP retries or redirects.
3. Normalize one fixture at a time. Validate IDs, timestamps, side order, finite/nonnegative metrics and nulls. Split typed core from extensions; preserve raw evidence and distinguish unknown fields from breaking changes. Record missing sections rather than converting them to zeros.
4. Start with CLI preview, then enable storage. Use the same fetch service for manual, scheduled and Telegram workflows. Return a structured result with requested, fetched, stored, unchanged, revised, quarantined, unmatched and skipped counts plus pages and rate budget.

**Exit:** contract tests pass without network. Preview performs no fixture, rule or schedule writes and sends no Telegram messages. Shared quota accounting still applies. A full list page and a single expanded fixture normalize alike for the same observations.

## Phase 2 — persistence, identity and replay

- Add a separate football repository using the same MongoDB connection. Provision only the proposed collections, validators and indexes. Do not replace HKJC documents. Write capture before projection. Retry incomplete captures idempotently; surface quarantine reasons. Persist account policy revisions, rule overrides, confirmed change IDs, callback sessions and cross-window usage. Preserve counters on plan changes.
- Build `football_tournament_links` before `football_links`: approve edition/phase routes against league and sample fixtures; then verify ordered teams and UTC kickoff. Park unmapped HKJC requests, never HKJC odds. Store standalone in-scope 5DF data without an HKJC join. Review merges, changed kickoffs and new season IDs. Keep audited revisions and prevent conflicting approvals.
- Support as-of reads, home/away summary, ordered events, quality flags and HKJC join queries. Never merge snapshots from different mapper releases silently. Add bounded replay from retained captures to a selected version, preview counts first and verify parity before switching readers.
- For historical fetches, pin UTC boundaries and checkpoints, paginate oldest first where possible and deduplicate repeated rows within a run. A resumed run must not double-write successful items. Label imported results as backfill, not live observations.

**Exit:** real isolated MongoDB tests prove uniqueness under retries, revision concurrency, recovery after a partial write and rollback to the old reader. Existing odds can still be fetched and queried independently.

## Phase 3 — automatic odds coverage and shared coordinator

Follow the [scheduling and batching contract](5df_request_coordinator.md). Implement in this order:

1. **Scope:** behind the rollout switch, create an automatic `LIVE_AND_FINAL` policy for each enabled `watch_rules` scope. Enroll actual matched games, not entire leagues for a team selector. Merge rule references and saved manual odds intents by stable match ID. Handle added rules, edits, removal, `--once`, `/fetch`, late starts and startup repair. Keep optional independent `football_rules` separate. Never let them start bookmaker work or weaken automatic coverage.
2. **Schedule:** persist intents, due slots, FT anchors and deadlines in `football_runtime`. Start a bounded worker alongside `MatchScheduler`, outside the odds-only `scheduled_jobs` reload path. Resolve the active football policy on each schedule revision. Plan kickoff + n × effective interval or follow the union of planned in-play odds instants, with independent fallback. Replan unsent slots on edits without changing HKJC; dispatch both feeds independently. Preserve odds offsets in job IDs, resume from original boundaries and detect missed slots. Never depend on the estimated odds end time for FT.
3. **Batch:** resolve approved, entitled league and stage; combine compatible due games and sections across workers. Use `GET /fixtures?league={id}&status=all&start_time={from}&end_time={until}&include=events,stats&per_page=50&page=1` for a mixed kickoff window ≤24 h. Live-only can use `status=live&league={id}`. No global scan or comma league list. Revalidate scope before sending and saving. Retain only selected games. Track every page and partial failure.
4. **Admission:** merge identical in-flight calls, share account counters and cooldowns across processes, fence claims and atomically reserve each send. Protect live/status and primary finals, then bounded manual/discovery. Spend spare quota only on corrections and historical pages. Resolve every active window from the selected account preset and actual entitlement, never from a per-job rate. Validate edits against forecast demand and existing usage. Show headroom, backlog and effective cadence before activation.
5. **Recovery:** recover from checkpoints, reuse completed responses and suppress duplicate sends during overlapping ECS deployments. Never replay uncertain sends on startup. Persist skipped live slots; only retry necessary finals/backfills after a controlled delay and fresh admission. Enforce idempotent capture and snapshot writes even if two responses arrive.

| Policy field | Meaning |
|---|---|
| `ruleId`, `revision`, `name`, `enabled`, `origin` | Stable ID, audited changes, current-name uniqueness. Origin `watch`, `manual_odds` or `standalone`. Follow the enabled parent automatically; standalone rules start disabled. |
| `provider`, `scope` | `5df`; stable parent ID and scope fingerprint, explicit saved match, or standalone approved leagues with optional team/fixture restrictions. OR within lists, AND across standalone filters. Never issue a global team search. |
| `sections`, `captureMode`, `schedule` | Automatic: events + stats, live plus final. Inherit timing by default. Optional football cadence/offset overrides do not edit the watch rule. Standalone can narrow sections or select a lower-cost mode. |
| `notifications` | Alert cooldowns only; no separate rule quota. Report blocked leagues, stale live coverage, missing finals, mapping changes and account pressure separately from HKJC alerts. |

**Exit:** one EPL staging pilot behind the feature flag. Multiple parents and simultaneous CLI/Telegram runs share one page and one budget debit. A disabled parent does not stop another. No 5DF failure delays odds. No production activation in this phase.

## Phase 4 — proposed command upgrades

CLI examples below follow `uv run python -m hkjc_scrapper.cli`. `football` is a new namespace; `--provider 5df` is the default. IDs in examples are provider IDs unless explicitly prefixed `--hkjc-id`. These are design examples, **not runnable today**.

| Proposed CLI suffix | Purpose |
|---|---|
| `football status` | Entitlements, remaining budget, effective cadence, last success, stale feeds, unresolved links, quarantine count. |
| `football settings show` / `plans` | Local view of profile, usage windows, settings and inheritance. `show --verify` explicitly meters a status call. |
| `football settings set --plan pro` | Preview one catalog preset. No rate flags, subscription change or restart. |
| `football settings set --mode fixed --live 2m` / `football settings set --mode follow_odds` | Preview an independent schedule or follow odds instants. Optional `--watch-rule RULE_ID` limits the change to that rule's football policy. |
| `football settings apply CHANGE_ID --revision N` | Confirm once, apply atomically, replan pending work. [Full options and validation](5df_controls.md#cli-proposal). |
| `football tournaments list --pending` / `football tournaments show --code UCL` | Show HKJC IDs, candidate 5DF IDs, phases, entitlement, sample evidence and current decisions. |
| `football tournaments approve --route ID --revision N --reason TEXT` | Approve one reviewed partition. Also reject or retire by new revision. CLI operators only. |
| `football rules preview --watch-rule ID` | Show inherited live + final work, blocked matches, distinct league pages, quota forecast and historical gaps. |
| `football backfill --watch-rule ID --from YYYY-MM-DD --until YYYY-MM-DD --dry-run` | Freeze matching fixtures and edition routes; execute only `football backfill --confirm MANIFEST_ID`, resume via `--resume RUN_ID`. Never silently broaden to a whole league. |
| `football list --league 4160026622 --date 2026-12-27 --tz Asia/Hong_Kong` | Preview fixtures from the API, no saves. Show kickoff, teams, 5DF ID and link state. |
| `football fetch --fixture 1443262292 --include events,stats --no-save` | Preview one expanded match. Omit `--no-save` for a one-time capture (live sample or final comparison according to status). Require an approved in-scope league and fixture; manual selection cannot bypass scope. |
| `football fetch --hkjc-id MATCH_ID --include events,stats` | Resolve an approved link only. Reject missing or ambiguous mappings. |
| `football fetch --league 4160026622 --date 2026-12-27 --tz Asia/Hong_Kong` | One-day batch. Convert midnight bounds to UTC; default both sections. Report partial pages and failures. |
| `football fetch --live --rule RULE_ID --no-save` | Preview live fixtures selected by one football rule, without enabling it. |
| `football backfill --league 4160026622 --from 2026-12-01 --until 2026-12-08 --dry-run` | Estimate bounded historical work, exclusive end. Require explicit `--confirm` to write and support `--resume RUN_ID`. |
| `football backfill --league 4160026622 --season 26/27 --mode FINAL_ONLY --dry-run` | Plan a season-to-date import using locally verified coverage. Pin the cutoff before writing; require confirmation. |
| `football reconcile --fixture ID --no-save` | Preview changes against the accepted final. A confirmed write records the check and only appends a changed final. |
| `football show --fixture 1443262292 --as-of 2026-12-27T02:00:00+08:00` | Stored-only view including age, coverage and versions. Report no eligible snapshot rather than using a later result. |
| `football events --fixture 1443262292 --type corner --side away` | Stored timeline from one snapshot; allow minute range and `--as-of`. |
| `football history --fixture 1443262292 --metric xG --join-odds CHL` | Side-by-side series with odds age, mapping and missing data. Require an approved link for the join. |
| `football links list --pending` / `football links approve --fixture ID --hkjc-id ID --reason TEXT` | Review candidates. Also support `reject` and `unlink`; require expected revision and reason for changes. |
| `football rules add --name EPL --league 4160026622 --sections events,stats --mode LIVE_AND_FINAL` | Create a disabled independent rule. Automatic odds follow needs no extra command. |
| `football rules list` / `football rules show RULE_ID` / `football rules preview RULE_ID` | Inspect scope, quota estimates, selected fixtures and next run without writing. |
| `football rules edit RULE_ID --revision 1 --mode FINAL_WITH_RECONCILIATION` | Validate budget, show diff and create a new revision. Reject a stale editor. |
| `football rules enable RULE_ID` / `disable RULE_ID` / `delete RULE_ID --confirm` | Reconcile future work. Require current revision for mutations; never delete match data. |
| `football jobs` / `football quarantine list` / `football replay --capture ID --mapper VERSION --dry-run` | Inspect runtime and rejected data; restrict reprocessing to authorized CLI operators. |

Gate all API operations on configured scope, except authorized mapping validation and account metadata checks. Only standalone policies can be directly edited or deleted. Use settings for football timing overrides and the HKJC parent for inherited scope. Reject live cadence on a final-only rule, scheduled corrections on `FINAL_ONLY`, incompatible selectors, unknown sections, invalid intervals, naive as-of timestamps and unbounded ranges. Default date-only input to HKT and display the resolved window. `--no-save` may consume API quota but never persists football data. `--dry-run` uses local evidence only; mark uncertain estimates. Reads from MongoDB must never silently trigger a paid API request. Support machine-readable `--json`, clear partial-success status and nonzero exits for incomplete runs.

### Telegram integration · no new slash commands

Use the [button layouts, callback protocol and authorization checks](5df_controls.md#telegram--no-new-slash-commands). Both CLI and Telegram use the same validation, forecast and revision service.

- `/status` → Football → Plan & quota or Timing → select → cost and schedule preview → Confirm. Use `/jobs` for progress and `/help` for navigation.
- `/rules` → select rule → Football → inherit, override or follow odds. `/addrule` shows the football impact before saving. Standalone football policies live under `/rules`.
- `/matches` → stored game and timeline; `/odds` → football as of this price. `/fetch` → Football → Preview or Save once. Never silently spend quota on a stored read.
- Recheck actor, chat, message, role, expiry and revision on all callbacks. Quota actions require explicit permission. Keep bulk runs, mapping approval and replay CLI-only.

## Phase 5 — verification and rollout gates

| Test layer | Required evidence before release |
|---|---|
| Capture policy | Simulated clock: historical import produces one final; live polls follow the resolved cadence, even with unchanged values; both correction-enabled modes protect FT + 15 min and defer FT + 24 h when quota is tight. Confirm unchanged rechecks add no snapshot, a changed final adds exactly one revision, and retries, restarts and overlapping rules cannot duplicate it. |
| Season coverage | A truncated HTTP 200, 403 at season start, partial page or missing xG must be reported rather than labelled complete. Verify resume and historical import against existing live and final data. |
| Unit / contract | Single vs batch, pagination and retries; 0 vs null; xG decimal; same-minute corners; 90+ minutes; substitutions; missed penalties; invalid status; unknown fields; breaking schema and corrections. |
| MongoDB integration | Dedicated test database, real indexes and transactions. Repeated writes, conflicting links, crash recovery, pending/quarantine replay, stale lookup protection and version rollback. No writes to live collections. |
| Quant correctness | Replay a known timeline with a corrected goal. A cutoff before the correction sees the earlier state. Future odds, future links and post-match backfills cannot leak into features. Verify HKT day boundaries and stale CHL suppression. |
| Scheduler / fault injection | Fake clock, overlapping rules, disable mid-run, parent removed, restart, two workers, multiple pages, 403/429/timeouts and exhausted budget. Confirm independent HKJC polling and alerting. |
| Scope and routing | Two editions sharing a code; main vs qualifying; 301 redirects; missing entitlement; alias collision; reversed teams; manual saved vs preview; a team selection must not import other league games. |
| Batching and budget | Mixed live/final on one page; two leagues; 51 expanded rows; same query from two ECS tasks, CLI and Telegram; simultaneous last-token claims; Free minute/hour and Pro minute boundaries; shared 429; spare work yields to protected demand. |
| Restart safety | Crash before send, during HTTP, after raw write and after checkpoint. Fence stale writers; no blind resend or duplicate slot. Test T−60 and T−30 coexist, restart at K+7 resumes at K+8 on a two-minute grid, reschedules, extra time and delayed FT. |
| Commands / security | Preview vs save, invalid combinations, stale callbacks, unauthorized writes, redacted errors and backward compatibility for current CLI and Telegram commands. |
| Dynamic settings | Equivalent CLI/button previews; Pro → Free preserves prior-hour traffic; unauthorized operator or stale config cannot bypass clamps. Test independent intervals, odds-following, rule reset, custom durations, multiple active workers, restart during apply, no duplicate slots and no odds job edits. |
| Operating controls | Verify batch wait ends before the latest allowed send, late live slots become gaps, paused work resumes once, stale joins fail, retries are bounded, cooldown survives restart and raw captures never expire by default. |
| Staging | Opt-in read-only provider smoke test, then isolated persistence. Compare one completed and one live game against the feed. Reconcile final goals/corners, log mismatches and measure latency, storage and calls per window. Run existing unit suite and build. |

**Release sequence:** review test evidence → authorize deployment separately → deploy feature off → enable one EPL pilot → inspect at least one complete match and final reconciliation → expand only entitled leagues. No automatic subscription upgrade. Track request errors, poll lag, stale matches, mapping ambiguity, missing sections, corrections, quota and storage growth. Alert on expected games missing data, not merely a quiet league. Keep football warnings separate from the HKJC empty-feed alert.

**Rollback:** disable the football worker and quota-consuming commands, expire leases, preserve captures and stop new writes. Restore the previous reader version or image, then verify HKJC discovery and odds jobs remain healthy. Never drop collections as part of rollback.
