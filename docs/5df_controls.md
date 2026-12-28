# 5DF controls · account presets, live timing and Telegram

[Module II tracker](5df_tracker.md) · **Design only. No commands below are deployed.** [Implementation plan](5df_implementation_plan.md) · [Pro test](5df_pro_audit.md) · [Coordinator](5df_request_coordinator.md) · [Storage](5df_database.md) · [Existing HKJC commands](commands.md)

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

Selecting `pro` changes the collector's policy; it **never purchases or cancels** a subscription. Use the full verified allowance (Pro: up to 10 calls per rolling minute). No percentage cap, fixed buffer or artificial traffic to fill the window. Live and first finals take priority over spare work. No separate `requestsPerMinute`, `requestsPerHour` or per-process override. A catalog update requires review, versioning and revalidation; selecting another existing preset requires no restart.

## Proposed settings

Starting configuration for this Pro pilot. A later plan switch does not reset sampling or user overrides. Defaults are set once in the settings schema, not literals in job code. Store only deviations on individual football policies. The API credential and deployment switch stay outside the mutable document.

```json
{
  "plan": "pro",
  "schedule": {
    "mode": "fixed",
    "liveSeconds": 120,
    "finalDelayMinutes": 60,
    "recheckHours": 24
  },
  "dispatch": {
    "batchWaitMs": 2000,
    "spareEnabled": true,
    "maxLateSeconds": 30
  },
  "transport": {
    "timeoutSeconds": null,
    "maxRetries": null,
    "backoffSeconds": null
  },
  "alerts": {
    "warnAfterHours": 24,
    "cooldownHours": 24
  },
  "sections": ["events", "stats"]
}
```

| Setting | Meaning and validation |
|---|---|
| `plan` | Account-wide only. Require an explicit profile to activate collection; no assumption that a new installation is Pro. |
| `transport.timeoutSeconds`, `maxRetries`, `backoffSeconds` | Account-wide. Null means inherit the effective HKJC value, not zero. Require positive timeout, nonnegative integer retries and nonnegative finite base delay. Show source and resolved values. Reset restores inheritance, never changes HKJC. |
| `alerts.warnAfterHours`, `alerts.cooldownHours` | Positive durations for monitoring and repeated warnings respectively. Defaults: 24 h each, rolling UTC. These are not HTTP backoff, 429 cooldown or a time-of-day reset. |
| `schedule.mode` | `fixed` (recommended) or `follow_odds`. Both follow match selection, kickoff changes and lifecycle. Changing mode never edits HKJC. |
| `schedule.liveSeconds` | Positive whole seconds, e.g. `120`, `300`, `600`. Independent interval for fixed mode; fallback outside eligible odds intervals in follow mode. Accept durations like `2m` and `90s`; normalize to seconds. Reject invalid units, overflow, zero and infeasible forecasts. |
| `schedule.finalDelayMinutes`, `schedule.recheckHours` | Nonnegative first delay and positive recheck offset strictly later than first final. Both anchored to FT. Defaults: 60 minutes and 24 hours. Recheck uses spare budget only; retain its due time when deferred. Historical finals are not delayed. |
| `dispatch.batchWaitMs`, `dispatch.maxLateSeconds` | Nonnegative coalescing and lateness bounds. Wait must fit the lateness budget; lateness must be shorter than the effective interval. Skip stale live slots, never discard a required final. |
| `dispatch.spareEnabled` | Pause/resume background rechecks and backfill without affecting live and first finals. Resuming does not authorize an import. |
| `sections` | Default events + stats for odds-following games. Standalone rules may request a subset. No bookmaker expansion by default. |

**Scope:** catalog → account defaults → optional football settings for a watch rule or standalone rule. Only cadence and applicable football schedule settings may be overridden on a watch rule. Clear overrides to inherit later global changes. Never copy plan limits into rules. Resolve overlaps by taking the union of requested UTC instants per fixture; identical instants share a slot and sections. Forecast the union rather than blindly choosing the fastest cadence. Use one earliest approved first-final deadline and one latest requested correction deadline per game. Show conflicts before applying. Freeze FT deadlines once anchored, unless explicitly replanned by a separate audited action.

## Operating controls and rationale

The **Pro starting schedule** is one live observation every **120 seconds**, independent of HKJC. It improves the resolution of changes in shots, pressure and xG compared with five-minute sampling, but cannot establish an exact event time. Keep five minutes available for lower demand. This is an editable initial policy, not an automatic side effect of choosing a plan. Revalidate quota before shortening any interval.

| Setting | Purpose and trade-off |
|---|---|
| Batch wait · 2 s | Merge compatible jobs arriving slightly apart. Dispatch early when ready or a live deadline is near. |
| Maximum live delay · 30 s | Latest **start** of a live attempt, not age of a stored observation. If too late, record a gap rather than mislabel a later poll. Never discard a first final. |
| Spare work · enabled | Pause or resume correction checks and approved historical pages at durable checkpoints without stopping live or first-final collection. |
| First final · FT + 60 min | Allow post-match statistics to settle. Wait for actual completion, not a predicted match duration. |
| Recheck · FT + 24 h | Spend spare quota checking for corrections. Audit unchanged results, but only revise a final if its sporting facts changed. |
| Network policy · inherit HKJC | Reuse proven transport settings while enforcing a separate deadline and quota for every 5DF attempt. |
| Alert timing · 24 h / 24 h | Separate the time needed to establish a persistent problem from the minimum time between repeat messages. |

### When the final clock starts

Continue monitoring through first- and second-half added time, extra time, added time in extra time and penalty shootouts. Regulation ending, `90+N`, `120+N`, a pause in play, the HKJC job stopping and absence from a live list are **not** proof of completion. Check the scoped `status=all` response. Require confirmed terminal `finished` and no evidence of ongoing play. Resolve conflicting or abandoned states before writing a final.

Use a reliable actual end timestamp when available, otherwise the first observed `finished` receipt, marked estimated. Both deadlines use this UTC anchor: first final **+60 minutes**, correction **+24 hours**, not 24 hours after the first final. If play resumes, invalidate the pending deadlines, restart live coverage and anchor again after completion. Check status again at collection. Historical imports are immediate. A first final already overdue runs once at the next allowed opportunity.

### Transport inheritance

Read defaults from [HKJC settings](../src/hkjc_scrapper/config.py) and mirror the retry budget in [the scheduler](../src/hkjc_scrapper/scheduler.py). Local defaults verified: `HKJC_REQUEST_TIMEOUT_SECONDS=30`, `HKJC_MAX_RETRIES=3` **after** the first attempt, `HKJC_RETRY_BACKOFF_SECONDS=1` doubling to 1, 2 and 4 seconds. The HKJC helper caps retries by the polling interval minus five seconds or its one-off budget. Resolve inheritance once per active policy revision and detect worker configuration drift.

Retry only timeouts, connection failures and broken chunked transfers, not HTTP errors or parsing failures. On 429, block the account until provider reset; this is separate from automatic network retries. Each retry must pass the shared quota and dispatch gates. A timeout that consumes the 30-second live start window leaves no room for another attempt after backoff. Earlier connection failures may still fit. Do not blindly retry an uncertain send across a restart.

### Warning behavior

[HKJC discovery](../src/hkjc_scrapper/discovery_health.py) requires active rules and a raw empty feed across all competitions for a full day. Consecutive checks tolerate a gap of up to 1.5 discovery intervals. Any match or no active rules clears the streak. A MongoDB claim before sending limits repeats to one per rolling day across processes and restarts. It is not a universal API error alert.

**5DF uses the same persistent timing pattern, not a global empty-feed query.** Evaluate stored results against expected work per account, issue and approved league. No extra HTTP polling for alerts. Only monitor enabled scopes. An empty live list on a quiet day is normal. A complete, valid response missing an expected game starts an incident; a still-missing, overdue first final keeps it open across quiet periods. Do not count transport failures, partial pages, blocked access, intentionally paused work or unapproved mappings as empty results. Report those separately.

- Persist `since`, `lastCheckedAt`, `lastWarnedAt` and affected fixture IDs. Clear an incident when resolved or when no active parent remains. Do not count an unobserved outage as consecutive evidence; restart the streak after a gap longer than 1.5 health-check intervals. Use the discovery scheduler heartbeat (local default 900 seconds) for this local check, not the variable league polling interval. Preserve the last warning time across resets.
- First warning after `warnAfterHours` of continuous failure. Repeat only if still unresolved and `cooldownHours` have elapsed since the last claim. Use atomic conditional updates before sending and log delivery failure. A failed send consumes the claim, as on HKJC. Group multiple missing fixtures in one alert per scope. Permanent account/access failures warn immediately, then respect the same repeat cooldown.
- Example: missing final since Monday 10:00 HKT → first warning Tuesday 10:00 at the earliest → next Wednesday 10:00 if still missing. Actual delivery is on the next eligible check. A short live-only incident can end before the threshold; show gaps immediately in Jobs even if no Telegram alert fires.

### Observation age is not a collector setting

Neither collector needs an age threshold to save valid data. For an as-of query at 20:10, a 20:04 match snapshot is six minutes old even if the price arrived at 20:10. Display both ages and their difference. A later research strategy can decide if this pair is usable. The universal rule is to never use evidence unavailable at the decision time. No global age cutoff, CLI flag or Telegram control in this phase.

## How football follows odds

- **Fixed:** for UTC kickoff K and effective football interval F, schedule `K + n × F`, n ≥ 0. Example: HKJC every 60 s, football every 120 s → two odds intervals per football interval. Changing football to 300 s leaves odds at 60 s. No additional football requests per market.
- **Follow odds:** reuse planned in-play instants from the selected HKJC continuous jobs, preserving their actual anchor, interval and boundaries. Merge simultaneous markets; do not wait for a successful odds response. Use the independent kickoff grid in portions with no active continuous odds job (including pre-match-only rules and extra time). One-off odds triggers enroll a game, not an extra live poll. Preview warns if a fast odds cadence would exhaust quota; reject infeasible new settings rather than silently changing HKJC or losing football coverage.
- **Schedule changes:** reconcile on discovery, watch-rule edits, odds schedule changes, manual saved selections, policy updates and restart. On reschedule rebase future work on the revised kickoff. Cancel obsolete **unsent** slots only; keep sent work and captures. If automatic upstream changes exceed capacity, keep odds running, prioritize live and primary finals, record gaps, alert and show effective cadence. Never replay missed live history.
- **Hot change:** at K+7 min, switching 5 min → 2 min schedules K+8, K+10, …, not K+9 and not a catch-up poll. Keep the common K+10 slot once. After restart use the first still-eligible planned instant, not restart time. A changed policy revision is provenance, not an extra HTTP or snapshot key. Use actual receipt and availability for joins.

## Plan changes and admission

1. Show configured, observed and effective plan, budget remaining **per window**, next reset, age of verification, expected peak pages, headroom, blocked leagues and affected games. A schedule preview simulates due UTC slots, splits by compatible league/window/page and reserves protected work. Four one-page leagues every 5 min cost 48/hour; every 2 min costs 120/hour. Both can peak at four calls together. Check rolling windows, not just the average.
2. A plan preview uses cached evidence and discloses verification cost. On confirmation, verify `/status` via the shared gateway before applying. If evidence changes the preview, require fresh confirmation. Read `data.plan` and `data.limits.{rate_limit,rate_window_seconds,burst_per_minute,daily_limit}`. Never display the key object. Charge verification under the existing budget. Bootstrap with one locked status-only check when no policy exists; count that attempt, back off failures, and do not enable ordinary work until verified. Revalidate on startup, periodically, and after entitlement errors. Expired verification blocks upgrades and ordinary sends until refreshed.
3. Apply **all** restrictions: selected preset, actual account windows, additional burst/daily caps, remaining/reset headers, shared cooldown and known higher-priority demand. Do not compare unlike windows as one numeric minimum. A null burst/daily cap adds no extra limit. Remote limits may tighten automatically, never grant higher local rights without confirmation. Use the full verified plan when selected and entitled. Reject an unsupported upgrade. When actual access drops, clamp immediately, pause unverified scopes, invalidate cached entitlements and alert. A failed refresh cannot grant capacity.
4. Both interfaces call the same preview/apply service. Preview returns an expiring change ID bound to actor, scope, before/after values, configuration and catalog revisions, access evidence and demand forecast. Confirm once with expected revision, revalidate and commit by compare-and-swap. Stale or repeated confirms cannot mutate twice. On success publish a new revision, invalidate old authorizations, recalculate unsent work and report next times. Workers load the current revision at dispatch even if a notification is lost. Rollback means a new validated revision.
5. Keep reservation history, outstanding leases and 429 cooldowns across plan changes, key rotation and ECS restarts. Recount attempts over all newly relevant windows, including the longer Free hour after leaving Pro. Keep sufficient history for supported longer windows; if incomplete, wait for the window to clear or obtain trustworthy remaining/reset information. Never manufacture a fresh budget on plan change.

## CLI proposal

Prefix: `uv run python -m hkjc_scrapper.cli`. Examples below are alternative previews, not shell instructions for today's version. Reads are local unless `--verify` is requested. Mutations show a diff, cost and next slots first. Apply only the desired preview.

```text
football settings show
football settings plans
football settings show --verify
football settings set --plan pro
football settings set --mode fixed --live 2m
football settings set --watch-rule RULE_ID --live 90s --mode fixed
football settings set --watch-rule RULE_ID --mode follow_odds
football settings reset --watch-rule RULE_ID --schedule
football settings set --final-delay 60m --recheck 24h
football settings set --timeout 30s --max-retries 3 --backoff 1s
football settings reset --field final-delay
football settings reset --transport
football settings set --warn-after 24h --alert-cooldown 24h
football settings explain final-delay
football settings explain alert-cooldown
football settings set --spare off
football settings set --batch-wait-ms 1500 --max-late 20s
football settings apply CHANGE_ID --revision N
```

`--plan pro` is the only plan input needed. Never require separate limit flags. Show units, inherited vs explicit values, desired vs active revision and unapplied work. A CLI changing a shared account must use the same control database and authorization as Telegram. Support `--json` and a nonzero exit for conflicts or validation errors.

## Telegram — no new slash commands

Reuse the [existing Telethon handler](../src/hkjc_scrapper/tg_commands.py), `Button.inline`, `event.answer()`, `event.edit()`, paginated lists and the `/addrule` wizard style. Keep today's text shortcuts, arguments and existing odds callbacks working. Add one **Football** entry on `/status`; other screens are contextual shortcuts to the same actions.

| Existing entry | Proposed interaction |
|---|---|
| `/status` → Football | Account dashboard → Plan & quota, Timing, Network, Alerts, Jobs, Coverage, Rules, Refresh. Show plan mismatch, spare queue and missing finals. Refresh is cached; Verify account is an explicit metered action. |
| `/jobs` → Football | Live, First finals, Corrections, Backfill, Blocked. Page by next UTC slot displayed in HKT. Inspect last receipt, missing reason and pending revision. |
| `/rules` → select rule → Football | Show inherited settings, approved league IDs, match count, estimated peak, next slots. Override timing or restore inheritance. Parent scope and enabled state stay on HKJC. Standalone football policies have their own edit/enable/archive buttons. |
| `/addrule` → existing wizard | Add a football summary before Save: Auto live + final, entitlement, inherited interval, Customize, Back. A blocked league does not prevent saving the odds rule. Optional standalone football wizard starts under `/rules` → Football → Add. |
| `/matches` → tournament → game | Football → stored summary, home/away statistics, timeline filters, revisions, missing links. Paginate events. Coverage screen offers approved league/date previews with explicit quota confirmation. |
| `/fetch` → game → Football | Choose Preview or Save once → show league, match, estimated pages and quota → Confirm → queued/result. Preview consumes quota but stores no fixture. An authorized saved odds fetch enrolls coverage; a saved football-only fetch does not. |
| `/odds` → game → Football at this price | Stored-only as-of snapshot and age beside the price. No future data and no implicit network fetch. |
| `/help` | Explain the Football entry points. No parallel family of football commands. |

### Settings help registry

These are the short descriptions on the first screen and in CLI help. Each row maps a Telegram choice to `football settings set` and to `football settings explain` using the flag name without `--`. Use the current effective value from the policy, not a static copy in the bot.

| Telegram entry | CLI flag | In-menu description |
|---|---|---|
| Plan & quota → Change plan | `--plan` | Use the selected plan's full verified call limit. Does not change billing or sampling. |
| Timing → Live interval → Mode | `--mode` | Keep an independent football clock or follow scheduled in-play odds times. HKJC stays unchanged. |
| Timing → Live interval → Duration | `--live` | Fixed sample interval, also used when no in-play odds job runs. Shorter intervals spend more calls. |
| Timing → Finals → First delay | `--final-delay` | Wait after confirmed completion, including added time, extra time and penalties, for stats to settle. |
| Timing → Finals → Correction offset | `--recheck` | Check for corrections this long after the same finish, not after the first final. Uses spare calls only. |
| Timing → Finals → Spare work | `--spare` | Pause or resume corrections and approved backfill at page boundaries. First finals continue. |
| Timing → Advanced → Batch wait | `--batch-wait-ms` | Briefly wait for compatible games so one request can serve more matches. Longer waits delay receipt. |
| Timing → Advanced → Max live delay | `--max-late` | Latest allowed start after a live slot. Skip missed samples, never backdate them. |
| Network → Timeout | `--timeout` | How long a network operation may wait. Starts with the HKJC timeout. |
| Network → Max retries | `--max-retries` | Extra network attempts after the first one, only while time and quota allow. Zero disables retries. |
| Network → Base delay | `--backoff` | Wait before the first retry. The wait doubles after each failed retry. |
| Alerts → Warn after | `--warn-after` | How long expected data must stay missing before the first warning. Account access errors warn immediately. |
| Alerts → Repeat cooldown | `--alert-cooldown` | Minimum gap between Telegram warnings for the same issue. Does not pause data collection. |

### Example buttons and callbacks

```text
/status → Football
  Configured Free · Account Pro · Effective Free
  [Plan & quota] [Timing] [Jobs]
  [Network] [Alerts] [Help]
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

Network → [Timeout] [Max retries] [Base delay] [Inherit HKJC]
Alerts → [Warn after] [Repeat cooldown] [Open incidents]
Timing → Finals → [First delay] [Correction offset] [Spare work]
Timing → Advanced → [Batch wait] [Max live delay]
```

Render presets from the catalog and duration choices from UI settings, not hardcoded handler branches. A confirmation shows the real values and costs; examples above are illustrative. Display `Applied revision …` only after durable success; show pending propagation or conflict explicitly.

### Help on every setting

No manual required. The first screen for each setting includes one plain-language explanation, current effective value, units, default and source (account, parent override or HKJC), affected scope and the result of changing it. Offer **Why?**, **Change**, **Reset/Inherit**, **Back** and **Cancel** where applicable. Why? expands an example and consequences without changing the draft, spending API quota or calling a provider. Reset previews the resolved value before confirmation. Explain invalid input with a valid example. Keep view-only users out of edit paths.

The CLI `football settings explain <field>` and `--help` use the same metadata as Telegram. Every mutable field needs a help entry, parser, unit, validation rule, default source and reset behavior. Reject a release if any exposed field lacks help or a matching CLI action.

```text
Timing → Finals → First delay
  First final: 60 min · Account default · Applies to new finishes
  Starts after confirmed full time, including extra time and penalties.
  Example: confirmed end 21:56 HKT → first final 22:56 HKT.
  Waiting lets the provider correct totals. Does not change live polling.
  [Why?] [Change] [Reset] [Back]

Network → Max retries
  Up to 3 retries after the first attempt · Inherited from HKJC
  Only network failures qualify. A deadline or quota can stop retries early.
  [Why?] [Override for 5DF] [Back]

Alerts → Repeat cooldown
  24 h · Account default · Per issue and scope
  Controls repeat warnings, not the wait before the first warning.
  Warned Tuesday 10:00 → no repeat before Wednesday 10:00 HKT.
  [Why?] [Change] [Reset] [Back]
```

Use the proposed `fb:` namespace for `help`, `edit`, `reset`, `preview` and `apply`. Keep the selected field, source revision, scope and return screen in the session, not the button label. Settings help is available offline.

### Callback contract and guards

- Add one `^fb:` Telethon namespace beside `m:`, `f:`, `o:`, `r:` and `ar:`. Use `fb:<action>:<opaque_token>` (e.g. `fb:apply:<token>`), under 64 UTF-8 bytes. Never truncate identifiers, encode raw settings, or put credentials in callback data. Resolve the token server-side.
- Acknowledge each click promptly, then edit the same message. Back restores the previous draft/page; Cancel invalidates this session only. Timeout after five idle minutes by default, matching the existing wizard. Disable buttons after use. Stale menus reopen a fresh view without applying changes.
- Bind server-side state to account, chat, actor, message, action, expiry and expected revision. Validate at **every** click and text reply. A custom value must reply to its specific prompt; ignore unrelated group messages and slash commands. Prevent conflicts with the existing rule-name wizard. On restart recover a valid session or expire it safely.
- Require a permitted chat and sender, plus explicit operator rights for writes or requests that spend quota. Existing `TG_COMMAND_ALLOWED_USERS` may be empty; that must **not** authorize these actions. Proposed `FIVE_DF_OPERATOR_IDS` is a deployment allowlist, not editable through chat. Recheck authorization for any odds operation that would create paid work. Keep access enforcement on the backend, including CLI roles. Deny by default; never expose tokens, API errors containing secrets, raw bodies or other users' drafts.
- Bulk imports, manual mapping approval and storage replay stay CLI-only. Telegram can inspect progress and pause spare work, not silently start an import.

## Acceptance checks

Use [U15–U17](5df_unit_testing.md#user-interfaces) and the [test bot and Desktop runbook](5df_integration_testing.md#telegram-desktop-acceptance). Publishing a test-chat menu is a separate operation from registering the candidate handlers. Do not change production commands during acceptance.

- Shared fixtures, multiple markets, 60 s odds vs 120 s and 300 s football, independent 90 s override, restored inheritance, different anchors, no in-play odds, extra time, delayed kickoff and live timing changes. No HKJC mutations or duplicate shared slots.
- Free dual windows, Pro switch, full verified quota, account downgrade, stale verification, 429, prior traffic across plan change, worker restart during apply, race between Telegram and CLI, missed notification, rollback and blocked-league preview.
- Verify explanatory text and CLI parity for every setting, inheritance reset, late timeouts, resumed matches, penalty shootouts, no-fixture days, daily claims across restarts and stale alert suppression.
- Custom input in a busy group, stale/cross-user buttons, duplicate confirms, expired prompts, unauthorized reads and writes, wizard collision, 64-byte payload limit, pagination, no secret leakage, and compatibility with existing odds commands.
