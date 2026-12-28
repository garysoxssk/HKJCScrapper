# 5DF Pro access and season audit · 29 December 2026 HKT

[Module II tracker](5df_tracker.md) · **Read-only test with the existing local credential. No import, schedule, deployment or subscription changes.** [API guide](5df_api_guide.md) · [Controls](5df_controls.md) · [Tournament audit](5df_tournament_mapping.md)

## Actual account result

`GET /v1/status` returned `data.plan=pro`, `data.limits.rate_limit=10`, `data.limits.rate_window_seconds=60`. Burst and daily limits were null. The response headers also showed a 10-request limit. These are observed settings, not a stress test. The provider documents a shared account window and 12 months of Pro history.[1][10]

`GET /v1/leagues?include=seasons&per_page=100` returned 169 distinct IDs across two pages. All four priority competitions and the separate UCL qualifying ID were included. Of the earlier HKJC discovery sample, nine of twelve candidate league IDs were present (56 of 71 games by league membership). AD1W, ED2 and QSC were absent. This checks access, **not** fixture identity or routing approval.[3][4]

## Finished matches · 2026/27 to the audit cutoff

Expanded **14 pages, 589 distinct finished fixtures**: 499 across the four main competitions, plus 90 qualifiers. UCL qualifying is a separate 2026 date-based route, not part of the main-stage count. Do not enable it under a main-stage rule without approval.

| Route | 5DF ID | First HKT | Report FT | API FT | Score + corners + events | Shots + pressure | xG | 1X2 close | Possession 0:0 | Corner mismatch |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| EPL | 4160026622 | 2026-08-22 | 169 | 170 | 170 | 170 | 90 | 170 | 7 | 7 |
| SFL | 4212821298 | 2026-08-16 | 172 | 172 | 172 | 172 | 73 | 170 | 0 | 0 |
| AD1 | 813011793 | 2026-10-16 | 49 | 49 | 49 | 49 | 38 | 49 | 2 | 1 |
| UCL | 2187079931 | 2026-09-09 | 108 | 108 | 108 | 108 | 54 | 108 | 0 | 0 |
| UCLQ | 1318331555 | 2026-07-08 | 90 | 90 | 90 | 90 | 0 | 90 | 2 | 2 |
| Total | — | — | 588 | 589 | 589 | 589 | 255 | 587 | 11 | 10 |

- Counts are fixtures, not individual sides. Both sides must be non-null for the paired metrics. Shots + pressure requires shots on and off target, attacks and dangerous attacks. Events must be nonempty. Presence does not establish accuracy. 1X2 close means all three quoted Bet365 outcomes, **not** historical ticks.
- **EPL:** another query with `season=26/27` returned the same 170 fixture IDs over two unexpanded pages. All 20 teams appeared 17 times each, with 170 distinct ordered pairings. Free previously returned 120. The 50 additional games include the opening round. The public report listed 170 fixtures but only 169 finished; do not force the API down to that count. The report does not identify the differing fixture.[5]
- La Liga and A-League counts agree with their published season totals.[6][7]
- Both UCL phases agree with their separate reports.[8][9] The provider is **not** an independent results source; reconcile against official results before calling a season complete. This verifies access back to the opening rounds, not the exact 12-month boundary or future retention.
- xG was missing in 334 games. Keep nulls. No starting lineups, formations or injuries appeared in the expanded fixture fields. Substitution records are not team sheets. Finished data cannot restore the in-play path, receipt times or historical HKJC prices.
- Ten fixtures had at least one side whose `corner` event count disagreed with its total. Four had a similar `goal` discrepancy. Eleven showed possession 0:0. Flags can overlap. Keep original values, tag the affected metrics, check period/extra-time definitions and exclude unresolved timelines from timing studies. Example: EPL `2627952518` returned six home corner events but a home total of five. Do not silently overwrite either.
- Pro accepted `include=events,stats,odds` in bulk. On fixture `1443262292`, Bet365 single odds returned 200; `bookmakers=hkjc` and Bet365 `odds/history?bookmaker=bet365&market=asian` each returned 403 `insufficient_plan`. Keep HKJC as the source of execution prices.

## Reproduction boundary

Use `/v1/leagues/{id}/fixtures` with `status=finished`, `order=asc`, `per_page=50`, `include=events,stats,odds`. Begin at 00:00 UTC the calendar day before the listed HKT opening date. Pin `end_time` exclusively to 2026-12-28 05:05:04 UTC, the quality reports' publication time. Follow `pagination.has_more` to false, verify league, status and unique IDs across pages. API status reflects retrieval time, **not** a reconstructed as-of view at the kickoff cutoff.[2]

For the four main competitions the account catalog listed `26/27`; UCL qualifying had `season_addressing=date` and no season list. Record dates and IDs rather than assuming a common token. The expanded page count excludes metadata, control queries and entitlement tests. Across all 22 authenticated GETs the observed peak was nine calls in a rolling minute; no 429 was returned. The probe did not run a live match or measure feed delay.

## Sources

[1] https://5dollarfootballapi.com/docs
[2] https://5dollarfootballapi.com/docs/league-fixtures
[3] https://5dollarfootballapi.com/docs/leagues
[4] https://5dollarfootballapi.com/docs/league-coverage
[5] https://5dollarfootballapi.com/docs/data-quality/4160026622.json
[6] https://5dollarfootballapi.com/docs/data-quality/4212821298.json
[7] https://5dollarfootballapi.com/docs/data-quality/813011793.json
[8] https://5dollarfootballapi.com/docs/data-quality/2187079931.json
[9] https://5dollarfootballapi.com/docs/data-quality/1318331555.json
[10] https://5dollarfootballapi.com/pricing
