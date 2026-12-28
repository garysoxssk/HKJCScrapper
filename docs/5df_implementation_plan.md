# Module II — 5DF collection and HKJC integration plan

**Capture policy approved. Implementation pending. None of the new commands, collections or flags exist yet.** Read the [schema and diagram](5df_database.md), [5DF reference](5df_api_guide.md) and [existing commands](commands.md) first.

## Goal and boundaries

Collect football state, events and statistics independently of HKJC odds. Link both streams for point-in-time analysis. A 5DF outage, disabled rule or incompatible response must not block an HKJC odds job. Do not change existing `fetch-match`, `get-odds`, `--once`, `/fetch`, `/rules` or existing odds schedules. No new bookmaker integration, modelling or bet execution in this phase.

**First useful milestone:** manually fetch a single EPL fixture, persist one replayable capture and snapshot in an isolated database, then read the two sides and timeline offline. Next add a date batch, linking and automated rules. No paid plan or production rollout assumed.

## Approved capture policy — 28 December 2026

**Decision accepted; implementation and rollout pending.** 5DollarFootballAPI (5DF) supplies football facts. HKJC remains the source of execution prices. Use the [snapshot and revision contract](5df_database.md) for all modes.

| Rule mode | When to collect | What to retain |
|---|---|---|
| `FINAL_ONLY` | Historical default: one expanded fetch per completed fixture, batched by league. For a newly finished fixture in this mode, wait until FT + 15 min. | One initial final snapshot, including both sides, half splits and the complete available timeline. No scheduled repeat or invented live history. |
| `LIVE_AND_FINAL` | Default for future matches in the Premier League, La Liga, UEFA Champions League and Australian A-League Men. Observe every **300 seconds** while live, then FT + 15 min and a correction check at FT + 24 h. | Keep each due live sample, even if unchanged. Store a distinct final, then append a final revision only for a meaningful correction. |
| `FINAL_WITH_RECONCILIATION` | Optional lower-cost mode: FT + 15 min and FT + 24 h, no live sampling. | Same final and correction rules. No default 72-hour poll. |

**Why:** a complete timeline identifies the scoring side and corner-taking side by match minute. It cannot recover the evolving xG, attack pressure, shot counts, provider delays or odds available to a live decision. The 5DF feed does not supply scorer names or starting lineups. A future source can add those facts without rewriting 5DF history.

- Use the provider's trusted full-time timestamp if supplied; otherwise anchor FT to the first observed `finished` status and label it an estimate. Both offsets run from that same anchor, not from scheduled kickoff or from the previous check. A historical backfill is already finished: fetch once now, not after a new 24-hour wait.
- On loss from the live feed, query fixture status; absence alone is not FT. Handle delays, stoppage time, penalties, postponements and abandonments explicitly. Only publish a completed final after status and coverage validation. If late, run one overdue final check, record missed slots and do not simulate old polls. On a failed check retry within budget; never count failure as unchanged.
- Align the five-minute target with HKJC observation windows where possible, without changing HKJC scheduling or blocking either feed. Persist actual receipt and availability times. Do not treat similarly scheduled requests as simultaneous or infer a tick price at the exact event minute.
- A recheck updates the audit trail even when unchanged. For example, **two identical finals = two captures and one final snapshot**. A corrected score or rescinded card yields a second final revision, not an overwrite. A 90-minute match is not a fixed quota of observations: the feed may start late or end after extra time.
- For future Bet365 or other bookmaker data, store price observations independently by fixture, bookmaker, market, line and time. A changed price must not create a corrected football result. Bookmaker ingestion is outside this delivery.

### Full-season backfill gate

**Pending user-managed Pro activation.** No upgrade, paid call, season import or deployment is authorized by this design. Free covers only a rolling three months. Pro's documented 12 months should cover the 2026/27 EPL season to date, but access and field completeness must be verified separately. See [5DF coverage notes](5df_api_guide.md).

1. After activation is confirmed, verify `/status`, competitions and seasons. Probe the earliest matchday and a recent completed match with `events,stats`. Never assume a successful season request includes fixtures outside the plan window.
2. Resolve the season label per league. Freeze a UTC kickoff window from season start to the reporting cutoff, enumerate finished fixtures in ascending order and compare unique IDs with an independent results list and provider coverage. Investigate gaps, duplicates, postponed games, errors and missing sections. Report coverage by metric, especially xG.
3. Present a dry-run manifest, expected pages, storage and gaps. After approval, resume by checkpoint, skip existing equivalent finals, and never overwrite a live observation. Verify counts and sample both early and recent games. No historical 5DF result can recreate missing HKJC price history.

## Phase 0 — planning and decisions

- Confirm fixture coverage with the account's `/status` and `/leagues`. Free pilot: Premier League and La Liga. Treat Champions League and Australian A-League as unavailable unless entitlement is confirmed. Never report an excluded league as a zero-game result.
- Agree v1 metrics, source-to-core mappings, approved fixture aliases, handling of delayed/postponed fixtures, version labels and acceptable price age. Reserve nullable lineup, formation and injury fields; do not promise them from 5DF.
- Choose manual, scheduled and historical request budgets within the approved cadence. Decide who may write rules, override links, backfill or replay. Confirm storage costs, access controls, data rights and retention before production.
- Record sanitized samples for single, expanded list, dedicated events and statistics, empty, partial, corrected and unsupported responses. Record only non-secret request parameters. Confirm MongoDB supports transactions for link and rule revisions.

**Exit:** agree the examples below, a one-league pilot, validation thresholds and a rollback owner. Resolve any ambiguity about mapping before enabling automatic links.

## Phase 1 — build the read path and contract tests

1. Add an off-by-default `FIVE_DF_ENABLED` setting and optional `FIVEDOLLARFOOTBALL_API_KEY` to `config.py`. Validate the key only when calling 5DF. No key required for stored reads. Use a protected AWS secret later; never log a key or commit an env file.
2. Add a separate 5DF client and typed response adapters, not extra HKJC GraphQL queries. Isolate timeout, retry and entitlement handling. Use a shared account rate budget, not one limiter per match. HTTP 401/403 stop the affected operation; 429 respects `Retry-After`; bound retries for temporary failures. Stop pagination on repeated pages.
3. Normalize one fixture at a time. Validate IDs, timestamps, side order, finite/nonnegative metrics and nulls. Split typed core from extensions; preserve raw evidence and distinguish unknown fields from breaking changes. Record missing sections rather than converting them to zeros.
4. Start with CLI preview, then enable storage. Use the same fetch service for manual, scheduled and Telegram workflows. Return a structured result with requested, fetched, stored, unchanged, revised, quarantined, unmatched and skipped counts plus pages and rate budget.

**Exit:** contract tests pass without network. Preview performs no fixture, rule or schedule writes and sends no Telegram messages. Shared quota accounting still applies. A full list page and a single expanded fixture normalize alike for the same observations.

## Phase 2 — persistence, identity and replay

- Add a separate football repository using the same MongoDB connection. Provision only the proposed collections, validators and indexes. Do not replace HKJC documents. Write capture before projection. Retry incomplete captures idempotently; surface quarantine reasons.
- Maintain fixture identities and time-bounded link revisions. Use the HKJC discovery metadata where available; queue unresolved candidates. A missing link never blocks collection. Allow authorized manual approval and unlink with audit reasons. Prevent simultaneous active conflicts.
- Support as-of reads, home/away summary, ordered events, quality flags and HKJC join queries. Never merge snapshots from different mapper releases silently. Add bounded replay from retained captures to a selected version, preview counts first and verify parity before switching readers.
- For historical fetches, pin UTC boundaries and checkpoints, paginate oldest first where possible and deduplicate repeated rows within a run. A resumed run must not double-write successful items. Label imported results as backfill, not live observations.

**Exit:** real isolated MongoDB tests prove uniqueness under retries, revision concurrency, recovery after a partial write and rollback to the old reader. Existing odds can still be fetched and queried independently.

## Phase 3 — opt-in football rules and scheduling

Operational state, separate from the five research and rule collections in the diagram: provision `football_runtime` for worker leases, account-level request counters, run checkpoints, pending final/recheck deadlines and per-rule progress. Use unique, namespaced `_id` keys and atomic conditional updates. Do not store keys or provider credentials there. Protect lease renewal with an owner and fencing token; expire only transient state, never incomplete checkpoints. Persist successful acquisition IDs per run/page/item so backfills can resume without treating new live polls as retries.

Keep `football_rules` separate from `watch_rules`. The latter requires `odds_types` and controls HKJC jobs. Adding a 5DF rule must never enable a bookmaker fetch or alter a market list. A football rule can optionally follow an existing odds rule's **scope**, not its sampling schedule.

| Proposed field | Meaning |
|---|---|
| `ruleId`, `revision`, `name`, `enabled` | Stable ID, optimistic concurrency, unique current name, initially disabled. Retain actor, reason and revision validity. |
| `provider`, `scope` | `5df` and exactly one selector: explicit provider IDs (leagues, teams or fixtures) or `followWatchRuleId` (MongoDB `_id`, not name). OR within an ID list, AND across supplied filters. |
| `sections` | Fixture state always; choose `events`, `stats` or both. Not `odds_types`. |
| `captureMode`, `schedule` | One mode above. Live interval 300 seconds only for live rules; initial final delay 15 minutes and optional correction offset 24 hours. Persist mode and offsets with the rule revision. |
| `limits`, `notifications` | Optional lower request ceiling, alert preferences and cooldown. Cannot override account limits. |

**Pilot:** one disabled EPL `LIVE_AND_FINAL` rule. Enable only after staging approval. No pre-match statistics poll by default. Resolve fixtures before kickoff; stop polling after a configured timeout and flag unresolved games.

- Start a separate bounded football worker alongside `MatchScheduler` in `main.py`. Rebuild due work from current rules and last successful captures on restart. Do not put 5DF jobs into the existing odds-specific `scheduled_jobs` reload path. Prevent overlap across ECS tasks with an expiring MongoDB lease on a dedicated coordination record. Include lease ownership checks before writes.
- Coalesce due fixtures and sections before `GET /fixtures?status=live&include=events,stats`; paginate, filter locally, persist only matches in scope. Attach all applicable rule revisions. The fastest **due** cadence governs shared requests. Disabled or deleted parents pause followers; standalone rules continue even during HKJC discovery failures.
- Reconcile rule changes on the next worker tick. Recheck the active revision before dispatch and persistence, drop stale jobs and prevent repeat calls after a restart. Deleting a rule archives it, not its observations. Ensure manual/Telegram calls also debit the same account quota via shared counters, even across processes.
- One live page every five minutes uses 12 calls/hour; two pages use 24. Free permits 60/hour with a 20/minute ceiling. Reserve capacity for discovery, final checks, corrections, manual calls and retries. Prioritize live jobs, then finals and corrections, then historical imports. Throttle backfills first; expose skipped polls and effective cadence.

**Exit:** overlapping rules capture a game once per due poll. Disabling one does not stop the other. Expired leases recover. A failing or slow 5DF service cannot delay HKJC jobs.

## Phase 4 — proposed command upgrades

CLI examples below follow `uv run python -m hkjc_scrapper.cli`. `football` is a new namespace; `--provider 5df` is the default. IDs in examples are provider IDs unless explicitly prefixed `--hkjc-id`. These are design examples, **not runnable today**.

| Proposed CLI suffix | Purpose |
|---|---|
| `football status` | Entitlements, remaining budget, effective cadence, last success, stale feeds, unresolved links, quarantine count. |
| `football list --league 4160026622 --date 2026-12-27 --tz Asia/Hong_Kong` | Preview fixtures from the API, no saves. Show kickoff, teams, 5DF ID and link state. |
| `football fetch --fixture 1443262292 --include events,stats --no-save` | Preview one expanded match. Omit `--no-save` for a one-time capture (live sample or final comparison according to status). No rule required. |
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
| `football rules add --name EPL --league 4160026622 --sections events,stats --mode LIVE_AND_FINAL --live-seconds 300` | Create a disabled independent rule. Alternative: `--follow-watch-rule NAME` resolves to a stable parent ID. |
| `football rules list` / `football rules show RULE_ID` / `football rules preview RULE_ID` | Inspect scope, quota estimates, selected fixtures and next run without writing. |
| `football rules edit RULE_ID --revision 1 --mode FINAL_WITH_RECONCILIATION` | Validate budget, show diff and create a new revision. Reject a stale editor. |
| `football rules enable RULE_ID` / `disable RULE_ID` / `delete RULE_ID --confirm` | Reconcile future work. Require current revision for mutations; never delete match data. |
| `football jobs` / `football quarantine list` / `football replay --capture ID --mapper VERSION --dry-run` | Inspect runtime and rejected data; restrict reprocessing to authorized CLI operators. |

Reject live cadence on a final-only rule, scheduled corrections on `FINAL_ONLY`, incompatible selectors, unknown sections, invalid intervals, naive as-of timestamps and unbounded ranges. Default date-only input to HKT and display the resolved window. `--no-save` may consume API quota but never persists football data. `--dry-run` uses local evidence only; mark uncertain estimates. Reads from MongoDB must never silently trigger a paid API request. Support machine-readable `--json`, clear partial-success status and nonzero exits for incomplete runs.

### Telegram parity

Extend `TGCommandHandler` and `/help` with a separate, paginated menu. Existing odds commands retain their meanings.

- `/fbstatus`, `/fbjobs`, `/fbmatches <league> <date>` — health, schedule and discovery.
- `/fbfetch <fixtureId>` — preview, then confirm one saved fetch; show sides, time, counts and freshness. `/fbgame <fixtureId>` and `/fbevents <fixtureId> [type]` are stored-only.
- `/fbrules`, `/fbrule <id>`, `/fbaddrule` — list, inspect and create via a wizard. Buttons for preview, edit, enable, disable and archive. Offer all three capture modes. Show scope, mode, cadence, next final/recheck, effective cost, parent and current revision before confirmation. Report unchanged vs revised finals separately.
- Revalidate chat, sender, revision and action expiry on every callback. Require an explicit operator allowlist for writes and quota-consuming actions; an empty allowlist grants **no** such rights. Keep bulk backfill, forced links and replay CLI-only. Never echo API keys or raw responses.

## Phase 5 — verification and rollout gates

| Test layer | Required evidence before release |
|---|---|
| Capture policy | Simulated clock: historical import produces one final; live polls stay five minutes apart, even with unchanged values; both correction-enabled modes check at FT + 15 min and FT + 24 h. Confirm unchanged rechecks add no snapshot, a changed final adds exactly one revision, and retries, restarts and overlapping rules cannot duplicate it. |
| Season coverage | A truncated HTTP 200, 403 at season start, partial page or missing xG must be reported rather than labelled complete. Verify resume and historical import against existing live and final data. |
| Unit / contract | Single vs batch, pagination and retries; 0 vs null; xG decimal; same-minute corners; 90+ minutes; substitutions; missed penalties; invalid status; unknown fields; breaking schema and corrections. |
| MongoDB integration | Dedicated test database, real indexes and transactions. Repeated writes, conflicting links, crash recovery, pending/quarantine replay, stale lookup protection and version rollback. No writes to live collections. |
| Quant correctness | Replay a known timeline with a corrected goal. A cutoff before the correction sees the earlier state. Future odds, future links and post-match backfills cannot leak into features. Verify HKT day boundaries and stale CHL suppression. |
| Scheduler / fault injection | Fake clock, overlapping rules, disable mid-run, parent removed, restart, two workers, multiple pages, 403/429/timeouts and exhausted budget. Confirm independent HKJC polling and alerting. |
| Commands / security | Preview vs save, invalid combinations, stale callbacks, unauthorized writes, redacted errors and backward compatibility for current CLI and Telegram commands. |
| Staging | Opt-in read-only provider smoke test, then isolated persistence. Compare one completed and one live game against the feed. Reconcile final goals/corners, log mismatches and measure latency, storage and calls per window. Run existing unit suite and build. |

**Release sequence:** review test evidence → authorize deployment separately → deploy feature off → enable one EPL pilot → inspect at least one complete match and final reconciliation → expand only entitled leagues. No automatic subscription upgrade. Track request errors, poll lag, stale matches, mapping ambiguity, missing sections, corrections, quota and storage growth. Alert on expected games missing data, not merely a quiet league. Keep football warnings separate from the HKJC empty-feed alert.

**Rollback:** disable the football worker and quota-consuming commands, expire leases, preserve captures and stop new writes. Restore the previous reader version or image, then verify HKJC discovery and odds jobs remain healthy. Never drop collections as part of rollback.
