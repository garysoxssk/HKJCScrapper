# Module II · 5DF delivery tracker

**Status: design and read-only feasibility complete. Implementation not started. Production blocked.** This page tracks the 5DollarFootballAPI (5DF) football data collector alongside HKJC odds. A document, successful API probe or passing existing HKJC suite is not a feature acceptance test.

## Start here

| Question | Authoritative document |
|---|---|
| What ships, in what order, and what is out of scope? | [Implementation phases and CLI inventory](5df_implementation_plan.md) · [Project roadmap](project_modules_high_level.md) |
| How do I configure it, including Telegram buttons and explanations? | [Settings, defaults, permissions and menus](5df_controls.md) · [Existing HKJC commands](commands.md) |
| How are matches scheduled, combined and recovered? | [Request coordinator](5df_request_coordinator.md) · [Flowchart](5df_request_coordinator.jpg) · [Graphviz](5df_request_coordinator.dot) |
| What is stored and how do we prevent hindsight? | [MongoDB schema and revisions](5df_database.md) · [Diagram](5df_database.jpg) · [Graphviz](5df_database.dot) · [Existing odds schema](database.md) |
| Which data and competitions can we actually access? | [API guide](5df_api_guide.md) · [Pro audit](5df_pro_audit.md) · [HKJC tournament audit](5df_tournament_mapping.md) · [All ID candidates](5df_tournament_mapping.csv) |
| What must pass before deployment? | [Unit coverage matrix](5df_unit_testing.md) · [Integration and release gates](5df_integration_testing.md) · [Telegram Desktop walkthrough](5df_integration_testing.md#telegram-desktop-acceptance) |

Use the controls document for defaults, the schema for data invariants, the coordinator for dispatch behavior and this tracker for delivery status. Dated audits record observations, not current permissions or approved routes. Update the owning document first, then diagrams, links and tests in the same change.

## Delivery gates

Close a gate only with evidence for the exact candidate. **Open** means no passing result is claimed. If a later change invalidates a check, reopen it and its dependents.

| Gate | Status | Required evidence |
|---|---|---|
| D · Design and feasibility | Documented | [Pro response and metric audit](5df_pro_audit.md), scoped mapping inventory and reviewed operating decisions. No season import. |
| P0 · Safe test environment | Blocked | Dedicated test chat and allowlist, confirmed bot identity, fresh session, Docker running, isolated replica set, no production destination. I01. |
| P1 · Offline provider contract | Open | U01–U03: parsing, validation, missing fields and provider changes. |
| P2 · Storage and identity | Open | U04–U06, I02–I03: real indexes, transaction safety, replay and safe joins. |
| P3 · Coordinator and settings | Open | U07–U10, service portions of I04–I06: account limits, failover, hot changes and retries. |
| P4 · Odds integration and lifecycle | Open | U11–U14, I07–I09: shared match enrollment, independent timing, final revisions, warnings and controlled backfill. |
| P5 · CLI and Telegram | Open | U15–U17, I10–I11 and UI reruns of I04/I06: command parity, permission failures, real bot and Desktop test results. |
| P6 · Release qualification | Open | I12–I15: live evidence, load and recovery, migration/rollback rehearsal, full regression and sign-off. |
| P7 · Production | Blocked | All earlier gates passed, evidence reviewed and explicit release approval for the exact image, Telegram target and rollout scope. |

P1 can run offline while P0 is blocked. Run service-level portions of I04/I06 in P3 and close their UI checks in P5. No live integration, bot changes or deployment may bypass the applicable isolation gate.

## Local readiness · 29 December 2026 HKT

- Telegram's read-only identity check recognized the local test bot; the default command list was empty. The app registers Telethon handlers separately. See the [test-only connection checklist](5df_integration_testing.md#test-bot-and-docker-isolation).
- **Do not start the current local profile as-is.** The configured local chat matched production and a direct local settings check resolved the production bot. Docker Compose parsed both services, but Docker Engine was unreachable. The current bundled MongoDB is standalone, not transaction-ready.
- The desktop app is installed. Test group membership, user authorization, foreground control, actual message exchange and all new behavior remain unverified. No commands published, service launched or production data changed by this review.
- Baseline on the documentation change: current Python wheel built; default pytest run passed 303 existing tests, 16 deselected. This is **not** evidence for the proposed 5DF tests, local Docker acceptance or production readiness.

## Evidence register

For each gate append a row here or link an access-controlled test report. Record run ID, commit, image digest, environment, UTC range, test IDs, expected vs observed, request/page and unique-write counts, failures or skips, corrective retest and reviewer. Use redacted summaries only. Never commit credentials, sessions, private chat screenshots or raw provider dumps.

| Gate / run | Evidence | Result | Reviewer / decision |
|---|---|---|---|
| D · provider baseline | [Pro test](5df_pro_audit.md) | Read access verified at audit time, not full-season certification | Not a release sign-off |
| P0–P7 | Awaiting evidence | Not passed | Production remains blocked |
