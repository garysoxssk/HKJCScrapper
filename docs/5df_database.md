# Football data in MongoDB — proposed schema v1

[Module II tracker](5df_tracker.md) · **Design only.** No migration or live collector. See the [5DF manual](5df_api_guide.md), [existing HKJC schema](database.md) and [delivery plan](5df_implementation_plan.md). [Coordinator flow](5df_request_coordinator.md) · [Tournament ID audit](5df_tournament_mapping.md). [Settings, CLI and Telegram](5df_controls.md).

![Graphviz diagram of the HKJC join, 5DF captures and two-level snapshots](5df_database.jpg)

[Editable Graphviz source](5df_database.dot) · [Full-size JPG](5df_database.jpg). Arrows show logical relationships, not enforced foreign keys. Read cardinalities along the arrows. The capture-to-snapshot arrow counts newly created projections; unchanged checks may reference an earlier final. Render from the repository root with `dot -Tjpg docs/5df_database.dot -o docs/5df_database.jpg`.

## Decision: two levels in one observation

A **capture** records what the provider sent for one fixture. A **snapshot** records a live sample or a distinct version of a final result. An unchanged final recheck links to an existing snapshot. A batch of 50 fixtures yields up to 50 independent captures, never one giant match document. Every snapshot has two data levels:

1. **`core`** — stable typed fields for modelling, equality/range filters and repeated research. Home and away have identical shapes. Store numerical metrics as numbers, never display strings.
2. **`extensions`** — optional JSON-compatible BSON object for extra provider fields or experiments. Namespace by source, e.g. `extensions.fiveDf` and `extensions.research`. No field here can override a core value. No default wildcard index. An older reader can ignore the entire object.

Raw capture data supports replay; it is not a third analytics contract. Keep the current HKJC documents unchanged: `upsert_match()` replaces `matches_current`, so embedding 5DF fields there would risk losing them on the next odds fetch.

## Collections and keys

Use six regular MongoDB data, mapping and policy collections plus `football_runtime` for coordination. Keep runtime records separate from research history. Keep the existing `odds_history` time series. IDs from external systems are strings, including large numeric IDs. Internal entity IDs are ObjectIds; runtime keys are deterministic strings. Times are BSON Dates in UTC unless explicitly marked as match minutes. All mutable control records carry `createdAt`, `updatedAt` and a document `schemaVersion`.

| Collection | One record represents | Keys and access paths |
|---|---|---|
| `matches_current` (existing) | Latest HKJC fixture | `_id` = HKJC match ID, **not** the display `frontEndId` |
| `odds_history` (existing) | One odds market at one fetch | `matchId`, `oddsType`, `fetchedAt`, `lines`, `inplay` |
| `football_tournament_links` | One revision of an HKJC edition and stage to provider league route | Unique `(routeId, revision)`; one current approved route per resolved scope. Index `(provider, leagueId, season, phase)` for historical lookups. |
| `football_fixtures` | One provider fixture, including unmatched games | Unique `(provider, providerFixtureId)`; index `(provider, leagueId, kickoffAt)`. Latest identities, status and kickoff for lookup only. |
| `football_links` | One revision of a candidate, approval, rejection or unlink | Unique `(fixtureId, revision)`. Partial unique `fixtureId` when `current=true`; partial unique `(provider, hkjcMatchId)` only for current approved links. Index `(fixtureId, validFrom desc)`. |
| `football_rules` | One version of a football collection policy | Unique `(ruleId, revision)`; partial unique `ruleId` and separate unique normalized `name` for current versions. Index `(current, enabled, provider)`. |
| `football_captures` | One fixture response per acquisition, including unchanged checks | Unique `(provider, acquisitionId, itemKey)`; index `(fixtureId, receivedAt desc)` and `(state, receivedAt)`. Raw content never edited; processing status may advance. |
| `football_snapshots` | One live sample or distinct final per projection version | Unique `(captureId, schemaVersion, mapperVersion)`; index `(fixtureId, schemaVersion, mapperVersion, availableAt desc)` and `(core.leagueId, core.kickoffAt)`. |
| `football_runtime` | Namespaced settings revisions, control sessions, intents, slots, request pages, budgets and checkpoints | Unique `_id`; partial indexes for ready work and recoverable leases. See below. |

### Tournament identity before fixture identity

`tournaments_ref` is HKJC metadata, not a crosswalk. Keep `football_tournament_links` separate from `football_links`. Use the [dated CSV and evidence](5df_tournament_mapping.md) only to propose candidates. No implicit approvals or credential fields.

- **Route scope:** `provider`, `hkjcTournamentId`, `hkjcCode`, `edition`, `gender`, `phase`, optional `division` and `competitionKey`. Normalize missing dimensions to explicit values. Resolve phase before lookup; unknown is never a wildcard. Store canonical `leagueId`, `season` or provider date bounds, retired `leagueAliases[]`, normalized names and country. One code can span editions and many stages; several HKJC IDs can target one league. Store separate rows for each approved partition. Reject overlapping default and specific routes.
- **Versioning:** `routeId`, `revision`, `state` (candidate/approved/rejected/retired), `current`, `validFrom`, `validTo`, actor, reason, source, `checkedAt`, sample fixture pairs and evidence. Partial unique index on the normalized route scope for current approved rows. Close and replace by transaction with expected revision. Separate the decision interval from the competition's kickoff interval `[seasonFrom,seasonUntil)`. A historical study selects the right edition and pins what mapping was known at the cutoff. Provider merges get a new revision; never rewrite old captures.
- **Resolution:** keep account entitlement checks in runtime, not as permanent league truth. Fixture decisions reference `routeId`, `routeRevision` and the reviewed team alias version. Revalidate ordered identities and kickoff on reschedule. A route permits a league request, not an automatic match join. Freeze both link revisions with each backfill manifest and analytical join.

### Coordination state

Use `football_runtime` for shared control, not one document per process. The [coordinator protocol](5df_request_coordinator.md#shared-budget-and-restart-safety) specifies state transitions. Examples below use non-secret identifiers; encode compound components without collisions.

| `_id` namespace | Fields and invariants |
|---|---|
| `config:<account>:<revision>` / `head:<account>` | Immutable policy body (`plan`, `catalogVersion`, schedule, dispatch, transport overrides, alerts, sections), actor, reason, previous revision and effective time. Unique revision; a single current pointer advances with expected revision. Keep old revisions for audit, never TTL. Store the preset key, not editable copies of provider limits. |
| `change:<token>` / `session:<token>` | Expiring draft, authenticated actor, scope, proposed diff, expected account/rule revisions, verification and forecast references, expiry, consumed state and resulting revision. Interactive state additionally binds chat, message, step and prompt. Enforce expiry on use; TTL only cleans up. |
| `intent:<provider>:<hkjcMatchId>` | Parent watch IDs and revisions/fingerprints, manual selection IDs, resolved schedule, policy and kickoff revisions, route and fixture references, blocked reason and next due time. Merge all parents; use a provider fixture key for standalone work and unify on approval. |
| `slot:<provider>:<fixtureId>:<phase>:<anchor>` | One logical live UTC instant or final/recheck deadline per game; `plannedAt`, `dueAt`, `state`, `attempt`, `requestRef`, `completedAt`, `skipReason`. Carry FT anchor, source and deadlines on the durable intent. Rebase only future slots. |
| `page:<account>:<requestKey>` | Normalized query, page number, freshness generation, state, `owner`, `leaseUntil`, increasing `fence`, `attemptId`, `sentAt`, `receivedAt`, `acquisitionId`, `hasMore` and progress. Slot records reference the page, not an unbounded subscriber array. Persist selected raw captures before marking the page complete. |
| `alert:<account>:<issue>:<scope>` | `since`, `lastCheckedAt`, `lastWarnedAt`, incident state and linked outstanding items. Atomic pre-send claim per issue. Clear streak on recovery, retain last warning for rolling cooldown. Separate from HKJC `discovery_health`. |
| `quota:<account>` | Applied config revision, observed plan, verification expiry, bounded reservation timestamps and attempt IDs, observed limits and provider remaining/reset hints, `blockedUntil` and safety margin. Share across all keys. Serialize admission against this record using MongoDB server time, transactionally with the fenced page transition to `sending`. Never reset at startup or plan change. Retain the longest required usage horizon across presets; for large histories use bounded time buckets under the same serialized account gate. |
| `run:<runId>` / `item:<runId>:<fixtureId>` | Frozen scope and range, revisions, cutoff, page cursor, counts and status; individual item results permit idempotent resume. Keep entitlement cache separate under `access:<account>:<leagueId>` with check and expiry times. |

Index `(kind, state, dueAt)` and `(kind, state, leaseUntil)` for dispatch and recovery. Require majority-committed writes and transactions. Claim by conditional update; stale owners cannot finalize. States: `queued → claimed → sending → received → done`; defer before send, or mark `uncertain` on lost acknowledgement. Durable receipt means all selected raw items and page progress are recoverable. Never auto-reclaim `sending` as unsent. An expired lease alone does not authorize another call. Retain completed keys beyond the relevant retry, restart and freshness horizons. Use TTL on `purgeAt` only for safe terminal records, never active reservations, unresolved attempts, approvals, incomplete runs or outstanding finals. No API keys or authorization headers in any key, payload or log.

**Settings transaction:** CLI and Telegram share one apply path. Revalidate actor, expiry, preview, parent and account revision. Commit the immutable revision, current pointer, consumed change ID, quota revision fence and durable replan marker together. Include the quota document in every admission transaction to serialize it against settings changes. A losing writer must reload. Apply tighter limits immediately without erasing recent reservations. Retain the previous catalog definition by version for replay. Replan only unsent work and never use a revision as a new logical slot key. Store only the non-secret subset of `/status`; exclude the `key` object.

**Operating controls:** record `plannedAt`, `sendBy`, actual request and receipt times, `attemptId`, skip reason and policy revision. Pin resolved HKJC transport defaults and their source. Compute observation ages and time difference for as-of reads without filtering captures. See [warning logic](5df_controls.md#warning-behavior) and [transport inheritance](5df_controls.md#transport-inheritance).

### Fixture identity and links

- Store the provider's league, season, team IDs and names, kickoff and status on the fixture; repeat the **observed** identities in each snapshot. Refresh the lookup only from newer captures. A postponed match keeps its identity if its provider ID remains unchanged.
- Link by canonical competition, normalized home/away aliases and UTC kickoff. Within an approved tournament route, auto-approve only a single exact mapped fixture pair with identical kickoff and correct venue order. Other candidates require review. Never force the nearest kickoff. Keep candidate HKJC IDs, evidence, method, actor, reason and decision time. `hkjcMatchId` is nullable until approved. One HKJC game can have one approved fixture per provider.
- Resolve HKJC display IDs against match date and competition. Keep the stable `match.id` from discovery even if `matches_current` has not been saved yet. Do not invent placeholder HKJC matches. Unmatched 5DF observations remain useful.
- Close old link and rule revisions and insert replacements atomically, using expected revision for concurrency. Validity is `[validFrom, validTo)` with null end for current. Unlink or disable by new revision, never by erasing the audit trail. Recheck approvals on reschedules and provider ID merges.

### Capture envelope

`football_captures` holds provider, endpoint family, API version, `sourceSchema`, shape fingerprint, capture format version, sanitized request scope, account-neutral query fingerprint, request/page reference, planned UTC slot, scope, account policy, catalog and route revisions, effective cadence and timing source, `acquisitionId`, `itemKey`, `fixtureId`, `ruleRefs[]` (type, ID + revision or fingerprint), mode (`live`, `manual`, `backfill`), `requestedAt`, `receivedAt`, payload digest, raw fixture object and processing state. Never store authorization headers or credentials.

- Split batch rows, preserving original IDs and fields. Single and batch responses normalize into the same core; retain the endpoint and included sections to distinguish absent from empty. For invalid rows use page and ordinal as fallback item key, null fixture reference and quarantine; no normalized output. Store malformed page evidence separately from valid rows using the same envelope and a page-scoped key.
- Allocate an acquisition ID per response and reuse it for persistence retries. A fresh API response is a new observation, even when its content is identical. Coalesce overlapping rules **before** sending requests. Use raw digests to detect inconsistent retries, not to erase repeat polls. A manual consumer records its own request ID; retain all authorizing rule and mapping revisions for a shared acquisition.
- Persist raw data first. Validate, then idempotently create or reference a snapshot and record the processing outcome. A crash between writes leaves a recoverable pending capture. Replay never calls the provider. Quarantine malformed rows with field paths and reason, not a partially valid training row.

## Capture modes and final revisions

Approved policy, not yet deployed. The [delivery plan](5df_implementation_plan.md) defines scheduling, verification and rollout. **A check is not necessarily a new analytical snapshot.** These offsets are configurable defaults. Eligibility and timing use the pinned policy, not hardcoded values.

| `football_rules.captureMode` | Live | Initial final | Correction check |
|---|---|---|---|
| `FINAL_ONLY` | None | Once for completed historical fixtures; FT + 60 min for new ones | None scheduled |
| `LIVE_AND_FINAL` | Independent interval (Pro starts at 120 s) or follow odds | FT + 60 min | FT + 24 h |
| `FINAL_WITH_RECONCILIATION` | None | FT + 60 min | FT + 24 h |

- **Rules:** Store sparse `schedule` overrides (`mode`, `liveSeconds`, `finalDelayMinutes`, `recheckHours`) and applicable `sections` on the football rule revision, not on the HKJC job. Missing means inherit, null means inapplicable. Pin resolved values on each intent. Account limits never belong to a rule. Every monitored HKJC odds game inherits live plus final once enabled. Separate football policies may add selected games but cannot downgrade odds coverage. Historical imports default to final only. Authorized saved one-off odds fetches enroll their match; one-off football reads do not.
- **Deadlines:** retain `finishedAnchorAt` with `anchorSource` (`provider` or `first_observed`), `finalDueAt` and nullable `recheckDueAt` in durable `football_runtime` work records. Both deadlines use confirmed completion after stoppage, extra time and any shootout; never infer it from an odds boundary. On resumed play invalidate pending deadlines and re-anchor when finished again. These are operational fields, never an assertion of exact event time. At the configured offset (default +24 h) the recheck becomes eligible for spare quota, not guaranteed dispatch. Persist deferral lag. Initial finals remain protected.
- **Capture audit:** distinguish acquisition `mode` from rule `captureMode` and `phase` (`live`, `final`, `recheck`). A manual or backfill acquisition can check a final. Record `slotKey`, `checkedAt`, result (`created`, `unchanged`, `revised`, `quarantined`) and linked `snapshotId` for each processed projection version. Record failed requests separately in runtime state. Persist the raw response even for an unchanged check. Replays preserve old audit outcomes.
- **Live samples:** keep one snapshot per successful due slot, even when statistics do not change. A quiet interval differs from a failed poll. Use a unique partial index on `(fixtureId, slotKey, schemaVersion, mapperVersion)` for live snapshots. Share slots across overlapping rules; retries reuse the logical slot. Manual consumers sharing a scheduled response reuse its slot; distinct manual observations use their own request IDs. Never fabricate missed samples.
- **Final series:** use a partial unique index on `(fixtureId, schemaVersion, mapperVersion, finalRevision)` for final snapshots. The first valid final is revision 1, separate from any live sample even when totals agree. Later revisions point to their predecessor. A final-only backfill that encounters an existing final uses the same comparison policy. Never sum revisions.

### Change detection and audit

1. Validate the same fixture and requested sections. A missing or regressed section, malformed response or unexpected status goes to review, not automatic deletion of previously known facts. A genuine removal from a complete, valid timeline can be a correction.
2. Compare the latest accepted final within the same schema and mapper version. Compute `factsHash` from canonical, typed game facts: team identity and status, half/full metrics, ordered events, and supported lineup or injury fields. Preserve repeated events and their order. Include only approved, versioned analytical extensions. Ignore object-key ordering, request/receipt times, polling metadata and unrelated extras. A raw `payloadDigest` and this semantic hash answer different questions.
3. If unchanged, record the new capture and its check time, referencing the prior final. **Do not** update that snapshot's `availableAt`. If different, append a revision with its own availability, `supersedesId` and changed field paths. A return to a former value after a correction is a new revision, so the hash must not be globally unique.
4. Serialize final decisions per fixture and projection version. In one transaction verify the expected latest revision, append if changed and record the processing outcome. On a conflict reread and compare; never let a late retry of an older response supersede a newer check. Quarantine an ambiguous order. Recover pending work from durable capture IDs after restart.

Example: FT + 60 min records 10 corners. FT + 24 h still shows 10 with no other change: two captures, one final snapshot. If the provider corrects the total to 9 and updates the timeline, retain both revisions. A query before the correction still returns 10. Changing the mapper alone creates a different projection, not a new sporting fact.

**Other bookmakers:** keep price changes out of `factsHash`. A future separate price series would reference fixture, bookmaker, market, line, selection, provider recording time and first receipt. No Bet365/HKJC prices are silently substituted. The football timeline cannot recover historic xG paths, missing HKJC odds, or player identities absent from 5DF.

## Snapshot contract

| Field | Type / meaning |
|---|---|
| `_id`, `fixtureId`, `captureId` | Internal identifiers. Follow `captureId` to provider version and acquisition context. |
| `kind`, `slotKey` | `live` or `final`; live slots identify the scheduled sample. |
| `finalRevision`, `supersedesId`, `factsHash`, `changedPaths` | Final comparison lineage. Null where not applicable. |
| `schemaVersion`, `mapperVersion` | Stored contract and exact immutable transform release. |
| `receivedAt`, `availableAt` | Receipt time copied from capture; time this validated version became available. Do not backdate replays. |
| `core.leagueId`, `core.season`, `core.kickoffAt`, `core.status` | Provider league ID, optional season, observed scheduled kickoff, normalized game state. Preserve unknown source status in extras. |
| `core.clock` | Nullable period, provider minute and stoppage minute if separately supplied. Never infer a precise clock from final score. |
| `core.home`, `core.away` | Identically typed side objects below. |
| `core.events[]` | Ordered timeline **as known at this observation**, not a lifetime append log. |
| `core.coverage` | Per-section `present`, `not_requested`, `unsupported`, `missing` or `invalid`; plus quality flags. |
| `extensions` | Optional namespaced fields. Keep JSON values bounded and validate field names, types, depth and size. |

### Side schema — applies independently to home and away

Each side contains `teamId`, `name`, `totals`, `firstHalf`, `lineup` and `injuries`. `totals` means cumulative **at this poll**, not a prediction of the final total. `firstHalf` uses the same metric keys when actually supplied. Null is unknown; zero is an observed zero. Preserve source precision.

| Core path under each side | Type | Source and priority |
|---|---|---|
| `totals.goals`, `totals.corners` | nonnegative integer or null | **High**. Side totals; map `half_home` / `half_away` to `firstHalf`. |
| `totals.yellowCards`, `totals.redCards` | nonnegative integer or null | **High**. `cards.{side}.yellow/red`; do not invent half splits. |
| `totals.shotsOnTarget`, `totals.shotsOffTarget` | nonnegative integer or null | **High**. `statistics.shots_on_target` and `shots_off_target` by side. Do not assume a blocked-shot count. |
| `totals.xG` | finite nonnegative double or null | **High**. `statistics.xg`. Latest cumulative value, not a shot ledger. |
| `totals.attacks`, `totals.dangerousAttacks` | nonnegative integer or null | **High**. `attacks`, `dangerous_attacks`. Use changes between valid polls. |
| `totals.possessionPct` | double 0–100 or null | Context. Flag simultaneous 0/0 as suspect; preserve raw values. |
| `firstHalf.*` | corresponding metric types or null | `statistics.first_half` and explicit half scores/corners only. |
| `lineup` | nullable object: `formation`, `starters[]`, `bench[]` | **High, future feed**. Player ref = ID/name/position/shirt number, nullable by field. Unknown bench is not an empty bench. |
| `injuries[]` | nullable list of player, status, reported time | Future feed. Do not infer injuries from substitutions. |

5DF currently supplies **used substitutions**, not the starting XI, full bench, formation or injury list. Keep reserved core slots null and mark unsupported. If a second feed later supplies them, keep its own fixture, capture, version and availability; combine only through approved match links.

### Event schema and revisions

Each `core.events[]` entry has `ordinal` within this response, `type`, nullable `side` (`home` / `away`), `minute`, `period`, `addedMinute`, `occurredAt`, `providerEventId`, source `count`, optional `playerIn`, `playerOut`, `score` and `details`. Minute can exceed 90. Null side/minute are valid for period scores. Player refs may have names only.

- Known types: `goal`, `corner`, `yellow_card`, `red_card`, `substitution`, `missed_penalty`, `period_score`. Reserve `penalty_awarded`, `injury` and `var` for explicit evidence only. Preserve unknown events as `other` with raw type and extras by ordinal. No assumed scorer, converted penalty or dismissal reason.
- Use the latest complete eligible event list at a cutoff, not the sum of repeated lists. Two corners in the same minute can be real. Do not deduplicate on minute/type/side. A confirmed removal or minute correction creates a new snapshot; earlier evidence stands. Compare consecutive lists for first observation; mark ambiguous correspondences uncertain.
- Store events together because a single match timeline is bounded in practice and 5DF may not supply durable IDs. No unbounded array of polls inside a fixture. For very large histories, project event rows for analysis later; keep the original snapshots authoritative.

## Versioning and point-in-time research

| Change | Record | Treatment |
|---|---|---|
| Provider API or response changes | `apiVersion` + local `sourceSchema` per endpoint/expansion + observed shape fingerprint | Do not equate `/v1` with a frozen payload. Register compatible optional shapes; capture unexpected additions in extras. Missing identity, incompatible units or types: quarantine and alert. |
| Local stored fields change | `schemaVersion` on each document | Add optional fields compatibly; issue a new major version for changed meaning, unit or required path. Maintain version-specific readers/validators. |
| Mapper correction without a schema change | `mapperVersion` | New immutable mapping release and projection, never overwrite the original. |
| Provider revises game facts | New capture and changed final revision or live sample | Same versions may remain valid. Keep old times and values. |
| Rule or fixture match changes | `revision`, actor and validity interval | Historical decisions use the revision known at the time. |

Example: a new provider field first lands in `extensions.fiveDf`. After confirming units and coverage, introduce a typed optional core field, update the mapper, rebuild into a parallel version and compare null rates, counts and sample fixtures. Switch the selected reader only after parity checks. Roll back by selecting the previous version. Keep original captures and previous projections available for replay.

**Example research query: what CHL price was observable after corner five?** Resolve the approved link valid at decision time T. Pin a schema/mapper pair. Find the first eligible timeline showing five corners; its `availableAt` is the earliest defensible observation time, not the physical kick time. At T select the latest eligible snapshot and last HKJC `matchId` + `oddsType=CHL` price with `fetchedAt <= T`. Check line, side and suspension. Record both ages, skip missing links and leave quote-age criteria to the research strategy. A five-minute odds poll cannot prove the exact price at the kick.

An offline backfill received today cannot show what was known live yesterday. Separate retrospective outcomes from point-in-time features. For each study record cutoff, mapping revision, input versions and accepted staleness. Keep BSON UTC timestamps; convert to Asia/Hong_Kong only for display.

**Storage guardrails:** validate core with typed models and MongoDB validators. Reject executable or unsafe extension keys; bound extension size (proposed 64 KiB per snapshot). Quarantine oversized content before MongoDB's 16 MiB document limit, keeping a digest and safe diagnostic. Never silently truncate. Measure raw + repeated timeline growth during the pilot. Apply operational TTL only to safe runtime records, never to captures or snapshots.
