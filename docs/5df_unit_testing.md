# Module II · unit coverage plan

[Tracker](5df_tracker.md) · [Phases](5df_implementation_plan.md) · [Integration tests](5df_integration_testing.md)

**Planned tests, not implemented results.** Unit tests must run without Telegram, Docker, AWS, live HTTP, a paid key or a production database. Exercise one behavior at a time: observe the intended failing assertion, implement the smallest change, rerun, then refactor. Add a regression test for every confirmed defect.

## Harness and measurable exit criteria

- Inject UTC and monotonic clocks, wait strategy, deterministic jitter, HTTP transport and notification sink. Deny unexpected network and writes outside the test workspace. Use small sanitized provider contracts and clearly labelled synthetic boundary cases, not production credentials, session files or private chat data.
- Prefer real parsing, scheduling and policy functions. Assert outbound request counts, normalized values, exact times, state transitions and absence of side effects. Mocked repositories cannot establish MongoDB transaction correctness; see I02–I06.
- Proposed acceptance target for new/changed Module II logic: **≥95% statement and ≥90% branch coverage** measured separately, plus every listed critical scenario. Require both outcomes of every authorization, quota admission, replay/idempotency and as-of guard. A percentage cannot waive a missing critical case. Review exclusions explicitly. Add branch instrumentation in the implementation phase; it is not installed by this plan.
- Run [the default pytest suite](../pytest.ini) and report selected, deselected, skipped and failed counts. Preserve the existing HKJC baseline. No unexpected skips, flaky reruns or failures. Attach the exact revision, coverage report, unmet branches and disposition to the tracker.

## Matrix

### P1 · provider contract

| ID | Cases and expected assertions |
|---|---|
| U01 · Requests | Validate allowlisted paths, canonical league, default parameters, sorted sections and page sizes. HKT midnight → UTC seconds; inclusive start/exclusive end; cross-midnight fixtures, exact 24 h and longer windows. Reject malformed IDs, unbounded scope and accidental global requests. `status=live` must not rely on date filters. No credentials in URLs/errors. |
| U02 · Normalization | Compare single and expanded list rows for both teams, full/half scores and corners, shots, attacks, dangerous attacks, xG and possession. Preserve zero vs missing/null, decimal precision, unknown fields and unsupported lineup/formation/injury fields. Missing expansion is not zero. Check schema drift, oversized extras and malformed envelopes. |
| U03 · Timeline | Home/away goals, own goals, corners, cards, substitutions, missed penalties and period markers; preserve source ordering, identical minutes, added time, extra time and shootouts. Never fabricate wall-clock event timestamps. Flag inconsistent corner/goal totals and suspect possession without rewriting source facts. |

### P2 · persistence and identity

| ID | Cases and expected assertions |
|---|---|
| U04 · Routes | Two HKJC editions sharing one code; stage, gender, tier, dates, redirects, plan blocks and large IDs. Only reviewed tournament partitions route. Exact ordered teams plus approved aliases and identical UTC kickoff may resolve a unique fixture; ambiguity, reversed teams, moved kickoff or wrong phase cannot auto-link. Pin both revisions. |
| U05 · Captures and projections | Split a batch per selected fixture. Same acquisition retry reuses the capture. Unchanged live facts in distinct slots stay distinct. Two equal final checks → two captures, one snapshot. A → B → A gives three revisions. Ignore retrieval metadata; preserve substantive event corrections. Quarantine partial data; replay under a new mapper without HTTP or backdating. |
| U06 · As-of reads | Before, at and after receipt/publication boundaries; future correction, later mapping, delayed/replayed capture, backfill, suspended quote, changed line and missing link. Only eligible versions and prices at or before the cutoff may join. Show both ages and skew, never a global freshness filter or future substitute. |

### P3 · coordinator and settings

| ID | Cases and expected assertions |
|---|---|
| U07 · Batch scope | Duplicate parents, markets or callers collapse to one eligible page. Union due sections; split by league, window, page and slot. Check 0/1/50/51 rows, missing target, unrelated rows, repeated cursor and partial errors. Join within the wait bound, dispatch early or skip expired consumers without dropping a due final. |
| U08 · Budgets | First, last and first denied request for all catalog windows. Free minute and hour simultaneously; Pro tenth allowed, eleventh deferred until capacity returns. Check exact rolling boundary, tighter headers, null limits, plan mismatch/downgrade, expired evidence, shared 429 reset and stalled storage. Count all sends, no fixed percentage reserve. Defer spare work before protected calls. |
| U09 · Failures and recovery | Inherit actual HKJC transport values; override/reset on 5DF only. Check timeout, connection and broken-chunk failures, 1/2/4 s backoff, zero retries, insufficient deadline, quota denial and exhausted retry cap. No automatic 4xx/5xx or parse retries. Never replay an uncertain live send. Cover expired unsent lease, stale fence, received response and completed page. |
| U10 · Configuration | Validate units, bounds, conflicting offsets, fallback interval, rule overrides and reset. Apply with expected revision; stale/expired confirmations fail. Reject unaffordable changes. A plan switch preserves usage, leases, cadence and cooldown. Edit at K+7 from 5 to 2 minutes → K+8 next, one K+10 and no catch-up. |

### P4 · lifecycle and operations

| ID | Cases and expected assertions |
|---|---|
| U11 · Enrollment | Enabled watch selectors, empty selector, overlapping parents, pre-match-only prices, saved manual odds, `--once`, `--no-save`, disabled feature and operator denial. One fixture lifecycle; cancel only when last authorized parent leaves. A missing discovery page is not rule removal. Mapping failures never stop HKJC. |
| U12 · Clocks | Fixed 120 s football vs 60 s odds, custom duration, follow-odds union, fallback beyond odds window, multiple markets, kickoff moved, late enrollment and restarts. T−60/T−30 coexist. No drift, invented polls or per-market football calls. |
| U13 · Finals and imports | Test all three modes. Live-list disappearance, 90+N, 120+N and shootouts do not imply FT. Trusted end vs first-observed estimate; resume play invalidates pending deadlines. Confirm 21:56 → 22:56 first final and 21:56 next day correction. Overdue and historical cases run once. Recheck only on spare quota. Pin manifest; reject changed scope or unbounded import. |
| U14 · Health | Test no expected fixtures, missing data, partial page, paused work, transport failure, blocked plan and overdue finals. Just before/at/after 24 h, repeat cooldown, 1.5-interval gap, recovery, no active parents, restart, independent scopes and failed notification after claim. No global API probe. Existing HKJC streak remains independent. |

### User interfaces

| ID | Cases and expected assertions |
|---|---|
| U15 · CLI | Parameterize every [planned operation](5df_implementation_plan.md#cli-operations). Validate selector combinations, UTC/HKT boundaries, dry-run vs metered preview vs saved capture, status/JSON, partial and failure exits. Stored reads and local dry-runs make zero provider calls. Approval, replay and import require correct authority and confirmation. |
| U16 · Telegram | Exercise every [menu and setting](5df_controls.md#settings-help-registry): current value, units, inherited source, Why?, custom input, valid/invalid choices, pagination, back, cancel, reset and confirmation. Validate UTF-8 byte bound, callback namespace, expiry, common service result with CLI and no HTTP on help. Preserve existing odds shortcuts. |
| U17 · Security | Wrong chat, sender, prompt, role, stale revision, replayed token, empty allowlist, concurrent wizards, duplicate tap, restart, redaction, missing bot token and production config collision. Reject before side effects. Changing parent odds scope cannot circumvent authorization for paid work. |

## Handoff

Each U row needs a test reference and result. Do not close a row with a mocked happy path alone. Reproduce concurrency, provider access, real session behavior and user interactions in the [integration matrix](5df_integration_testing.md); these are not unit-test claims.
