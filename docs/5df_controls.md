# 5DF controls · account presets, live timing and Telegram

**Design only. No commands below are deployed.** [Implementation plan](5df_implementation_plan.md) · [Pro test](5df_pro_audit.md) · [Coordinator](5df_request_coordinator.md) · [Storage](5df_database.md) · [Existing HKJC commands](commands.md)

**Two independent settings:** pick a 5DF **plan** to load all its limits, and a football **cadence** to control observation times. Changing either leaves HKJC market jobs untouched. The worker follows the games and kickoff changes selected by the odds scheduler, not every price request. No automatic paid work may originate from an unauthorized manual request: persist odds independently, report football enrollment as blocked and require operator approval. Scheduled work runs under the authorized parent policy. There is no second set of rate variables in the environment, CLI, bot, scheduler or rule.

## One plan catalog

Ship one versioned, validated catalog as package data. Each profile owns all simultaneous windows, history and capability hints. The CLI, Telethon buttons, validator, forecast and dispatcher read that same catalog. Choices come from catalog keys; don't scatter plan conditionals or rate constants. These initial entries follow the [plan matrix](5df_api_guide.md) and [actual account response](5df_pro_audit.md). Access checks still decide which leagues and fields are usable.

| Select | Simultaneous ceilings | History / entitlement hint |
|---|---|---|
| `free` | 60 per 3600 s **and** 20 per 60 s | 3 months, five leagues, no batch odds |
| `community` | 300 per 3600 s **and** 20 per 60 s | 12 months, eligible additional country |
| `pro` | 10 per 60 s | 12 months, entitled competitions, Bet365 batch odds, no ticks |
| `ultra-40`, `ultra-60`, `ultra-80`, `ultra-100`, `ultra-120` | Respectively 40, 60, 80, 100 or 120 per 60 s | Extended history where available; verify purchased variant |
| `education` | Baseline 10 per 60 s, confirm institution terms | Verify grant and actual quota |
| `business` | Verified contract only; no numeric fallback | Block if contract or status unknown |

Example of **one catalog entry**, not a setting repeated on each account or match:

```json
{
  "id": "pro",
  "windows": [{"requests": 10, "seconds": 60}],
  "historyMonths": 12,
  "leagueScope": "entitled",
  "capabilities": {"batchBet365": true, "priceHistory": false, "hkjcOdds": false}
}
```

Selecting `pro` changes the collector's policy; it **never purchases or cancels** a subscription. An optional utilization percentage can lower local throughput without editing provider limits. No separate `requestsPerMinute`, `requestsPerHour` or per-process override. A catalog update requires review, versioning and revalidation; selecting another existing preset requires no restart.

## Proposed settings

Starting configuration for this Pro pilot. A later plan switch does not reset sampling or user overrides. Defaults are set once in the settings schema, not literals in job code. Store only deviations on individual football policies. The API credential and deployment switch stay outside the mutable document.

```json
{
  "plan": "pro",
  "budgetPercent": 100,
  "schedule": {
    "mode": "fixed",
    "liveSeconds": 120,
    "finalDelayMinutes": 15,
    "recheckHours": 24
  },
  "dispatch": {
    "batchWaitMs": 2000,
    "spareEnabled": true,
    "maxLateSeconds": 30
  },
  "sections": ["events", "stats"]
}
```

| Setting | Meaning and validation |
|---|---|
| `plan` | Account-wide only. Require an explicit profile to activate collection; no assumption that a new installation is Pro. |
| `budgetPercent` | Optional 1–100 integer, applied to each preset window, rounding down. Reject a zero allowance. At 80% on Pro, the application permits 8/min, not a new provider plan. Never overrides tighter remote limits. |
| `schedule.mode` | `fixed` (recommended) or `follow_odds`. Both follow match selection, kickoff changes and lifecycle. Changing mode never edits HKJC. |
| `schedule.liveSeconds` | Positive whole seconds, e.g. `120`, `300`, `600`. Independent interval for fixed mode; fallback outside eligible odds intervals in follow mode. Accept durations like `2m` and `90s`; normalize to seconds. Reject invalid units, overflow, zero and infeasible forecasts. |
| `schedule.finalDelayMinutes`, `schedule.recheckHours` | Nonnegative first delay and positive recheck offset strictly later than first final. Both anchored to FT. Recheck uses spare budget only; retain its due time when deferred. Historical finals are not delayed. |
| `dispatch.batchWaitMs`, `dispatch.maxLateSeconds` | Nonnegative coalescing and lateness bounds. Wait must fit the lateness budget; lateness must be shorter than the effective interval. Skip stale live slots, never discard a required final. |
| `dispatch.spareEnabled` | Pause/resume background rechecks and backfill without affecting live and first finals. Resuming does not authorize an import. |
| `sections` | Default events + stats for odds-following games. Standalone rules may request a subset. No bookmaker expansion by default. |

**Scope:** catalog → account defaults → optional football settings for a watch rule or standalone rule. Only cadence and applicable football schedule settings may be overridden on a watch rule. Clear overrides to inherit later global changes. Never copy plan limits into rules. Resolve overlaps by taking the union of requested UTC instants per fixture; identical instants share a slot and sections. Forecast the union rather than blindly choosing the fastest cadence. Use one earliest approved first-final deadline and one latest requested correction deadline per game. Show conflicts before applying. Freeze FT deadlines once anchored, unless explicitly replanned by a separate audited action.

## Operating controls and rationale

The **Pro starting schedule** is one live observation every **120 seconds**, independent of HKJC. It improves the resolution of changes in shots, pressure and xG compared with five-minute sampling, but cannot establish an exact event time. Keep five minutes available for lower demand. This is an editable initial policy, not an automatic side effect of choosing a plan. Revalidate quota before shortening any interval.

The first six controls have starting values in the example above. The last four are design options for review, not approved production thresholds. All ten are separate from HKJC odds settings.

| Control | Proposed operation and justification |
|---|---|
| 1. Quota utilization · `budgetPercent` | At 100%, the coordinator may use the verified ceiling but still reserves live and first-final capacity. At 80%, Pro admits at most 8 requests per rolling minute, leaving two calls of margin for other account users or unexpected traffic. Retries still count. |
| 2. Batch wait · `dispatch.batchWaitMs` | Wait up to 2 seconds from the first due request to combine same-league jobs that arrive slightly apart. Dispatch earlier if all expected work is ready or a deadline is near. Longer waits save calls only if they capture more compatible work. |
| 3. Maximum sampling delay · `dispatch.maxLateSeconds` | Start a live request no later than 30 seconds after its planned slot. Mark a missed slot as a gap instead of labelling current stats as past data. Record actual receipt even if a timely request finishes late. Required finals remain queued. |
| 4. Backfill pause/resume · `dispatch.spareEnabled` | Stop admitting new historical and correction pages during a busy matchday. Finish any in-flight page and checkpoint it. Resume approved work at its next unfinished page after rechecking scope, without stopping live observations or initial finals. |
| 5. Initial final delay · `schedule.finalDelayMinutes` | Wait 15 minutes after confirmed FT so late events and stat totals have time to settle. A shorter delay gives faster results but increases the chance of recording incomplete totals. Already-finished historical games need no new wait. |
| 6. Correction delay · `schedule.recheckHours` | Revisit the result 24 hours after the same FT anchor using spare capacity. This catches later corrections without polling all night. Keep an audit record for every check; create a new final revision only if the sporting facts changed. |
| 7. Data freshness · `analysis.maxFootballAgeSeconds`, `maxOddsAgeSeconds`, `maxSkewSeconds` | At decision time, reject future data first, then check each observation's age and the gap between their timestamps. Set separate limits by strategy: a recent quote paired with stale match pressure can create a false trading signal. Preserve excluded observations for audit. |
| 8. Retry and timeout · `transport.timeoutSeconds`, `maxRetries` | Bound each request's duration and retry count so an outage cannot consume all worker slots. Retry transient errors only through quota admission with backoff and jitter. Respect 429 cooldowns, stop on entitlement errors and never blindly resend an uncertain attempt. Never start a live retry after the slot deadline. |
| 9. Alert cooldown · `alerts.cooldownSeconds` | Notify on the first failure, then group repeats by account, issue and affected scope across restarts. Allow escalation and recovery messages through so a persistent league problem neither floods Telegram nor hides another incident. This does not change HKJC's separate empty-feed warning. |
| 10. Raw data retention · `storage.rawRetentionDays` | Original responses let us replay parser fixes and investigate disputed events, but repeated live timelines grow storage. No automatic expiry by default. Require approved rights, a verified archive and a restore test before any deletion. Keep snapshot history and provenance distinct from raw payload storage. |

**Operational boundary:** CLI and Telegram can preview and change the first six through the same revision service. Expose both batching controls under Timing → Advanced. Evaluate freshness thresholds against actual latency and the research horizon. Test retry and alert policies under failure before setting defaults. Keep deletion authority outside Telegram. Additional candidates: provider verification lifetime, backfill size limit, menu presets and wizard expiry. Never make scope checks, idempotency or quota reservations optional.

## How football follows odds

- **Fixed:** for UTC kickoff K and effective football interval F, schedule `K + n × F`, n ≥ 0. Example: HKJC every 60 s, football every 120 s → two odds intervals per football interval. Changing football to 300 s leaves odds at 60 s. No additional football requests per market.
- **Follow odds:** reuse planned in-play instants from the selected HKJC continuous jobs, preserving their actual anchor, interval and boundaries. Merge simultaneous markets; do not wait for a successful odds response. Use the independent kickoff grid in portions with no active continuous odds job (including pre-match-only rules and extra time). One-off odds triggers enroll a game, not an extra live poll. Preview warns if a fast odds cadence would exhaust quota; reject infeasible new settings rather than silently changing HKJC or losing football coverage.
- **Schedule changes:** reconcile on discovery, watch-rule edits, odds schedule changes, manual saved selections, policy updates and restart. On reschedule rebase future work on the revised kickoff. Cancel obsolete **unsent** slots only; keep sent work and captures. If automatic upstream changes exceed capacity, keep odds running, prioritize live and primary finals, record gaps, alert and show effective cadence. Never replay missed live history.
- **Hot change:** at K+7 min, switching 5 min → 2 min schedules K+8, K+10, …, not K+9 and not a catch-up poll. Keep the common K+10 slot once. After restart use the first still-eligible planned instant, not restart time. A changed policy revision is provenance, not an extra HTTP or snapshot key. Use actual receipt and availability for joins.

## Plan changes and admission

1. Show configured, observed and effective plan, budget remaining **per window**, next reset, age of verification, expected peak pages, headroom, blocked leagues and affected games. A schedule preview simulates due UTC slots, splits by compatible league/window/page and reserves protected work. Four one-page leagues every 5 min cost 48/hour; every 2 min costs 120/hour. Both can peak at four calls together. Check rolling windows, not just the average.
2. A plan change verifies `/status` via the shared gateway. Read `data.plan` and `data.limits.{rate_limit,rate_window_seconds,burst_per_minute,daily_limit}`. Never display the key object. Charge verification under the existing budget. Bootstrap with one locked status-only check when no policy exists; count that attempt, back off failures, and do not enable ordinary work until verified. Revalidate on startup, periodically, and after entitlement errors. Expired verification blocks upgrades and ordinary sends until refreshed.
3. Apply **all** restrictions: selected preset with utilization cap, actual account windows, additional burst/daily caps, remaining/reset headers, shared cooldown and forecast reserves. Do not compare unlike windows as one numeric minimum. A null burst/daily cap adds no extra limit. Remote limits may tighten automatically, never grant higher local rights without confirmation. A lower local profile can intentionally restrict use. Reject an unsupported upgrade. When actual access drops, clamp immediately, pause unverified scopes, invalidate cached entitlements and alert. A failed refresh cannot grant capacity.
4. Both interfaces call the same preview/apply service. Preview returns an expiring change ID bound to actor, scope, before/after values, configuration and catalog revisions, access evidence and demand forecast. Confirm once with expected revision, revalidate and commit by compare-and-swap. Stale or repeated confirms cannot mutate twice. On success publish a new revision, invalidate old authorizations, recalculate unsent work and report next times. Workers load the current revision at dispatch even if a notification is lost. Rollback means a new validated revision.
5. Keep reservation history, outstanding leases and 429 cooldowns across plan changes, key rotation and ECS restarts. Recount attempts over all newly relevant windows, including the longer Free hour after leaving Pro. Keep sufficient history for supported longer windows; if incomplete, wait for the window to clear or obtain trustworthy remaining/reset information. Never manufacture a fresh budget on plan change.

## CLI proposal

Prefix: `uv run python -m hkjc_scrapper.cli`. Examples below are alternative previews, not shell instructions for today's version. Reads are local unless `--verify` is requested. Mutations show a diff, cost and next slots first. Apply only the desired preview.

```text
football settings show
football settings plans
football settings show --verify
football settings set --plan pro
football settings set --budget-percent 80
football settings set --mode fixed --live 2m
football settings set --watch-rule RULE_ID --live 90s --mode fixed
football settings set --watch-rule RULE_ID --mode follow_odds
football settings reset --watch-rule RULE_ID --schedule
football settings set --final-delay 15m --recheck 24h
football settings set --spare off
football settings set --batch-wait-ms 1500 --max-late 20s
football settings apply CHANGE_ID --revision N
```

`--plan pro` is the only plan input needed. Never require separate limit flags. Show units, inherited vs explicit values, desired vs active revision and unapplied work. A CLI changing a shared account must use the same control database and authorization as Telegram. Support `--json` and a nonzero exit for conflicts or validation errors.

## Telegram — no new slash commands

Reuse the [existing Telethon handler](../src/hkjc_scrapper/tg_commands.py), `Button.inline`, `event.answer()`, `event.edit()`, paginated lists and the `/addrule` wizard style. Keep today's text shortcuts, arguments and existing odds callbacks working. Add one **Football** entry on `/status`; other screens are contextual shortcuts to the same actions.

| Existing entry | Proposed interaction |
|---|---|
| `/status` → Football | Account dashboard → Plan & quota, Timing, Jobs, Coverage, Rules, Refresh. Show plan mismatch, spare queue and missing finals. Refresh is cached; Verify account is an explicit metered action. |
| `/jobs` → Football | Live, First finals, Corrections, Backfill, Blocked. Page by next UTC slot displayed in HKT. Inspect last receipt, missing reason and pending revision. |
| `/rules` → select rule → Football | Show inherited settings, approved league IDs, match count, estimated peak, next slots. Override timing or restore inheritance. Parent scope and enabled state stay on HKJC. Standalone football policies have their own edit/enable/archive buttons. |
| `/addrule` → existing wizard | Add a football summary before Save: Auto live + final, entitlement, inherited interval, Customize, Back. A blocked league does not prevent saving the odds rule. Optional standalone football wizard starts under `/rules` → Football → Add. |
| `/matches` → tournament → game | Football → stored summary, home/away statistics, timeline filters, revisions, missing links. Paginate events. Coverage screen offers approved league/date previews with explicit quota confirmation. |
| `/fetch` → game → Football | Choose Preview or Save once → show league, match, estimated pages and quota → Confirm → queued/result. Preview consumes quota but stores no fixture. Saved odds fetch still enrolls coverage automatically. |
| `/odds` → game → Football at this price | Stored-only as-of snapshot and age beside the price. No future data and no implicit network fetch. |
| `/help` | Explain the Football entry points. No parallel family of football commands. |

### Example buttons and callbacks

```text
/status → Football
  Configured Free · Account Pro · Effective Free
  [Plan & quota] [Timing] [Jobs]
  [Rules] [Coverage] [Back]

Plan & quota → Change plan → Pro
  Free → Pro · 10 requests / 60 seconds
  Show verified access, existing usage, new headroom and affected rules
  [Confirm change] [Back] [Cancel]

Timing → Live interval → Global or select a rule
  [Follow odds] [Fixed] [Use account default — rule only]
  Fixed → [1 min] [2 min] [5 min] [10 min] [Custom]
  Custom → reply “90s” to this prompt
  Show old → new cadence, next slots, worst minute, HKJC unchanged
  [Confirm change] [Back] [Cancel]

Plan & quota → Local budget → [100%] [80%] [Custom]
Timing → Finals → [First delay] [Correction offset] [Pause / resume spare work]
Timing → Advanced → [Batch wait] [Max live delay]
```

Render presets from the catalog and duration choices from UI settings, not hardcoded handler branches. A confirmation shows the real values and costs; examples above are illustrative. Display `Applied revision …` only after durable success; show pending propagation or conflict explicitly.

### Callback contract and guards

- Add one `^fb:` Telethon namespace beside `m:`, `f:`, `o:`, `r:` and `ar:`. Use `fb:<action>:<opaque_token>` (e.g. `fb:apply:<token>`), under 64 UTF-8 bytes. Never truncate identifiers, encode raw settings, or put credentials in callback data. Resolve the token server-side.
- Acknowledge each click promptly, then edit the same message. Back restores the previous draft/page; Cancel invalidates this session only. Timeout after five idle minutes by default, matching the existing wizard. Disable buttons after use. Stale menus reopen a fresh view without applying changes.
- Bind server-side state to account, chat, actor, message, action, expiry and expected revision. Validate at **every** click and text reply. A custom value must reply to its specific prompt; ignore unrelated group messages and slash commands. Prevent conflicts with the existing rule-name wizard. On restart recover a valid session or expire it safely.
- Require a permitted chat and sender, plus explicit operator rights for writes or requests that spend quota. Existing `TG_COMMAND_ALLOWED_USERS` may be empty; that must **not** authorize these actions. Proposed `FIVE_DF_OPERATOR_IDS` is a deployment allowlist, not editable through chat. Recheck authorization for any odds operation that would create paid work. Keep access enforcement on the backend, including CLI roles. Deny by default; never expose tokens, API errors containing secrets, raw bodies or other users' drafts.
- Bulk imports, manual mapping approval and storage replay stay CLI-only. Telegram can inspect progress and pause spare work, not silently start an import.

## Acceptance checks

- Shared fixtures, multiple markets, 60 s odds vs 120 s and 300 s football, independent 90 s override, restored inheritance, different anchors, no in-play odds, extra time, delayed kickoff and live timing changes. No HKJC mutations or duplicate shared slots.
- Free dual windows, Pro switch, lower local utilization, account downgrade, stale verification, 429, prior traffic across plan change, worker restart during apply, race between Telegram and CLI, missed notification, rollback and blocked-league preview.
- Custom input in a busy group, stale/cross-user buttons, duplicate confirms, expired prompts, unauthorized reads and writes, wizard collision, 64-byte payload limit, pagination, no secret leakage, and compatibility with existing odds commands.
