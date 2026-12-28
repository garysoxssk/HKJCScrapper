# Football data in MongoDB — proposed schema v1

**Design only.** No migration or live collector. See the [5DF manual](5df_api_guide.md), [existing HKJC schema](database.md) and [delivery plan](5df_implementation_plan.md).

![Graphviz diagram of the HKJC join, 5DF captures and two-level snapshots](5df_database.jpg)

[Editable Graphviz source](5df_database.dot) · [Full-size JPG](5df_database.jpg). Arrows show logical relationships, not enforced foreign keys. Read cardinalities along the arrows. The capture-to-snapshot arrow counts newly created projections; unchanged checks may reference an earlier final. Render from the repository root with `dot -Tjpg docs/5df_database.dot -o docs/5df_database.jpg`.

## Decision: two levels in one observation

A **capture** records what the provider sent for one fixture. A **snapshot** records a live sample or a distinct version of a final result. An unchanged final recheck links to an existing snapshot. A batch of 50 fixtures yields up to 50 independent captures, never one giant match document. Every snapshot has two data levels:

1. **`core`** — stable typed fields for modelling, equality/range filters and repeated research. Home and away have identical shapes. Store numerical metrics as numbers, never display strings.
2. **`extensions`** — optional JSON-compatible BSON object for extra provider fields or experiments. Namespace by source, e.g. `extensions.fiveDf` and `extensions.research`. No field here can override a core value. No default wildcard index. An older reader can ignore the entire object.

Raw capture data supports replay; it is not a third analytics contract. Keep the current HKJC documents unchanged: `upsert_match()` replaces `matches_current`, so embedding 5DF fields there would risk losing them on the next odds fetch.

## Collections and keys

Use regular MongoDB collections for the five collections below. Transient scheduling and quota state is separate from this data model; see the delivery plan. They need unique keys for replay, link integrity and rule revisions. Keep the existing `odds_history` time series. IDs from external systems are strings, including large numeric IDs. Internal IDs are ObjectIds. Times are BSON Dates in UTC unless explicitly marked as match minutes. All mutable control records carry `createdAt`, `updatedAt` and a document `schemaVersion`.

| Collection | One record represents | Keys and access paths |
|---|---|---|
| `matches_current` (existing) | Latest HKJC fixture | `_id` = HKJC match ID, **not** the display `frontEndId` |
| `odds_history` (existing) | One odds market at one fetch | `matchId`, `oddsType`, `fetchedAt`, `lines`, `inplay` |
| `football_fixtures` | One provider fixture, including unmatched games | Unique `(provider, providerFixtureId)`; index `(provider, leagueId, kickoffAt)`. Latest identities, status and kickoff for lookup only. |
| `football_links` | One revision of a candidate, approval, rejection or unlink | Unique `(fixtureId, revision)`. Partial unique `fixtureId` when `current=true`; partial unique `(provider, hkjcMatchId)` only for current approved links. Index `(fixtureId, validFrom desc)`. |
| `football_rules` | One version of a football collection policy | Unique `(ruleId, revision)`; partial unique `ruleId` and separate unique normalized `name` for current versions. Index `(current, enabled, provider)`. |
| `football_captures` | One fixture response per acquisition, including unchanged checks | Unique `(provider, acquisitionId, itemKey)`; index `(fixtureId, receivedAt desc)` and `(state, receivedAt)`. Raw content never edited; processing status may advance. |
| `football_snapshots` | One live sample or distinct final per projection version | Unique `(captureId, schemaVersion, mapperVersion)`; index `(fixtureId, schemaVersion, mapperVersion, availableAt desc)` and `(core.leagueId, core.kickoffAt)`. |

### Fixture identity and links

- Store the provider's league, season, team IDs and names, kickoff and status on the fixture; repeat the **observed** identities in each snapshot. Refresh the lookup only from newer captures. A postponed match keeps its identity if its provider ID remains unchanged.
- Link by canonical competition, normalized home/away aliases and UTC kickoff. At launch, auto-approve only a single exact mapped pair with identical kickoff and correct venue order. Other candidates require review. Never force the nearest kickoff. Keep candidate HKJC IDs, evidence, method, actor, reason and decision time. `hkjcMatchId` is nullable until approved. One HKJC game can have one approved fixture per provider.
- Resolve HKJC display IDs against match date and competition. Keep the stable `match.id` from discovery even if `matches_current` has not been saved yet. Do not invent placeholder HKJC matches. Unmatched 5DF observations remain useful.
- Close old link and rule revisions and insert replacements atomically, using expected revision for concurrency. Validity is `[validFrom, validTo)` with null end for current. Unlink or disable by new revision, never by erasing the audit trail. Recheck approvals on reschedules and provider ID merges.

### Capture envelope

`football_captures` holds provider, endpoint family, API version, `sourceSchema`, shape fingerprint, capture format version, sanitized request scope, batch/page reference, `acquisitionId`, `itemKey`, `fixtureId`, `ruleRefs[]` (ID + revision), mode (`live`, `manual`, `backfill`), `requestedAt`, `receivedAt`, payload digest, raw fixture object and processing state. Never store authorization headers or credentials.

- Split batch rows, preserving original IDs and fields. Single and batch responses normalize into the same core; retain the endpoint and included sections to distinguish absent from empty. For invalid rows use page and ordinal as fallback item key, null fixture reference and quarantine; no normalized output. Store malformed page evidence separately from valid rows using the same envelope and a page-scoped key.
- Allocate an acquisition ID per response and reuse it for persistence retries. A fresh API response is a new observation, even when its content is identical. Coalesce overlapping rules **before** sending requests. Use raw digests to detect inconsistent retries, not to erase repeat polls. A manual fetch has no rule refs unless explicitly requested.
- Persist raw data first. Validate, then idempotently create or reference a snapshot and record the processing outcome. A crash between writes leaves a recoverable pending capture. Replay never calls the provider. Quarantine malformed rows with field paths and reason, not a partially valid training row.

## Capture modes and final revisions

Approved policy, not yet deployed. The [delivery plan](5df_implementation_plan.md) defines scheduling, verification and rollout. **A check is not necessarily a new analytical snapshot.**

| `football_rules.captureMode` | Live | Initial final | Correction check |
|---|---|---|---|
| `FINAL_ONLY` | None | Once for completed historical fixtures; FT + 15 min for new ones | None scheduled |
| `LIVE_AND_FINAL` | Every 300 seconds during play | FT + 15 min | FT + 24 h |
| `FINAL_WITH_RECONCILIATION` | None | FT + 15 min | FT + 24 h |

- **Rules:** store `schedule.liveSeconds`, `finalDelayMinutes`, `recheckHours` and `sections` on the rule revision. Inapplicable schedule fields are null. The four target competitions use live plus final for future games. Season backfills use final only. Manual one-off reads do not create schedules.
- **Deadlines:** retain `finishedAnchorAt` with `anchorSource` (`provider` or `first_observed`), `finalDueAt` and nullable `recheckDueAt` in durable `football_runtime` work records. Both deadlines use the same anchor. These are operational fields, never an assertion of exact event time.
- **Capture audit:** distinguish acquisition `mode` from rule `captureMode` and `phase` (`live`, `final`, `recheck`). A manual or backfill acquisition can check a final. Record `slotKey`, `checkedAt`, result (`created`, `unchanged`, `revised`, `quarantined`) and linked `snapshotId` for each processed projection version. Record failed requests separately in runtime state. Persist the raw response even for an unchanged check. Replays preserve old audit outcomes.
- **Live samples:** keep one snapshot per successful due slot, even when statistics do not change. A quiet interval differs from a failed poll. Use a unique partial index on `(fixtureId, slotKey, schemaVersion, mapperVersion)` for live snapshots. Share slots across overlapping rules; retries reuse the logical slot. Distinct manual live observations use their own request IDs. Never fabricate missed samples.
- **Final series:** use a partial unique index on `(fixtureId, schemaVersion, mapperVersion, finalRevision)` for final snapshots. The first valid final is revision 1, separate from any live sample even when totals agree. Later revisions point to their predecessor. A final-only backfill that encounters an existing final uses the same comparison policy. Never sum revisions.

### Change detection and audit

1. Validate the same fixture and requested sections. A missing or regressed section, malformed response or unexpected status goes to review, not automatic deletion of previously known facts. A genuine removal from a complete, valid timeline can be a correction.
2. Compare the latest accepted final within the same schema and mapper version. Compute `factsHash` from canonical, typed game facts: team identity and status, half/full metrics, ordered events, and supported lineup or injury fields. Preserve repeated events and their order. Include only approved, versioned analytical extensions. Ignore object-key ordering, request/receipt times, polling metadata and unrelated extras. A raw `payloadDigest` and this semantic hash answer different questions.
3. If unchanged, record the new capture and its check time, referencing the prior final. **Do not** update that snapshot's `availableAt`. If different, append a revision with its own availability, `supersedesId` and changed field paths. A return to a former value after a correction is a new revision, so the hash must not be globally unique.
4. Serialize final decisions per fixture and projection version. In one transaction verify the expected latest revision, append if changed and record the processing outcome. On a conflict reread and compare; never let a late retry of an older response supersede a newer check. Quarantine an ambiguous order. Recover pending work from durable capture IDs after restart.

Example: FT + 15 min records 10 corners. FT + 24 h still shows 10 with no other change: two captures, one final snapshot. If the provider corrects the total to 9 and updates the timeline, retain both revisions. A query before the correction still returns 10. Changing the mapper alone creates a different projection, not a new sporting fact.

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

Example: a new provider field first lands in `extensions.fiveDf`. After confirming units and coverage, introduce a typed optional core field, update the mapper, rebuild into a parallel version and compare null rates, counts and sample fixtures. Switch the selected reader only after parity checks. Roll back by selecting the previous version. Keep raw data and previous projections until the replay and retention policy is approved.

**Example research query: what CHL price was observable after corner five?** Resolve the approved link valid at decision time T. Pin a schema/mapper pair. Find the first eligible timeline showing five corners; its `availableAt` is the earliest defensible observation time, not the physical kick time. At T select the latest eligible snapshot and last HKJC `matchId` + `oddsType=CHL` price with `fetchedAt <= T`. Check line, side, suspension and staleness. Skip unusable quotes. Record both ages and skip missing links. A five-minute odds poll cannot prove the exact price at the kick.

An offline backfill received today cannot show what was known live yesterday. Separate retrospective outcomes from point-in-time features. For each study record cutoff, mapping revision, input versions and accepted staleness. Keep BSON UTC timestamps; convert to Asia/Hong_Kong only for display.

**Storage guardrails:** validate core with typed models and MongoDB validators. Reject executable or unsafe extension keys; bound extension size (proposed 64 KiB per snapshot). Quarantine oversized content before MongoDB's 16 MiB document limit, keeping a digest and safe diagnostic. Never silently truncate. Measure raw + repeated timeline growth during the pilot. No automatic deletion or TTL until an archive, restoration test and retention decision exist.
