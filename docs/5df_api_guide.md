# 5DF — 5DollarFootballAPI user manual for HKJC research

[Module II tracker](5df_tracker.md) · Reviewed 2026-12-28 · Native REST v1 · [Module II and III roadmap](project_modules_high_level.md)

**Use 5DF for match context; keep Module I for HKJC prices.** Start with `include=events,stats` on a fixture list. It returns both teams in one request. No odds subscription is needed for that query within your plan's competitions. Use individual endpoints to investigate gaps. [1][2][11]

## What can we analyse?

Ratings are research priorities, not evidence of a betting edge. **High** = useful directly; **Context** = supporting feature; **Gap** = another source needed. Availability varies by competition and date. [3][4][5][10]

| Data | 5DF representation | Priority and use |
|---|---|---|
| Goals 入球 | `goals` totals and half-time splits; `goal` events with side and minute | **High** — score state, time since goal, HAD/HHA settlement and reaction |
| Corners 角球 | `corners` totals and half-time splits; `corner` events with side and minute | **High** — CHL pace, clusters, time to next corner, remaining corners |
| Shots 射門 | `shots_on_target`, `shots_off_target` by side | **High** — pressure and accuracy. No individual shot clock or locations; do not infer blocked shots. |
| Expected goals (xG) | `xg` per side; Bet365 latest value, not a per-shot series | **High** — chance quality and xG differential. Coverage starts 2026-10-28 for selected top divisions and major cups; nullable. |
| Attacks / dangerous attacks | `attacks`, `dangerous_attacks` per side | **High** — compare rolling changes and pressure imbalance. Provider counts are not possession sequences. |
| Yellow / red cards | `cards.home` and `cards.away` totals; `yellow_card`, `red_card` events | **High** — game-state changes, especially dismissals. No reliable player identity or second-yellow classification. |
| Substitutions 換人 | `substitution`, side, minute, `player_in`, `player_out` | **Context** — substitution timing and intensity. Names are not stable player IDs. |
| Penalties 十二碼 | `missed_penalty` with side and minute | **Context** — missed kicks only. No complete penalty-awarded, converted-penalty, own-goal or VAR classification. |
| Possession | `possession` per side | **Context** — flag 0/0 as suspect, not equal possession. |
| Period boundaries | `period_score` with `period` and `score`; minute and team can be null | **Context** — reconcile score by half; not a precise half-time clock. |
| Starting XI, bench, formations, injuries | No documented lineup, unused-substitute, formation or injury feed | **Gap / high interest** — cannot reconstruct lineups from substitutions. No player ratings, scorer names or assists. |

`statistics` contains cumulative values and a `first_half` block. A finished fixture is **not** a replay of earlier statistics. To estimate five-minute pressure or xG changes, save successive observations and their receipt times. Mark missing intervals and corrections rather than forcing negative changes to zero. [5]

## Access and quick start

Base `https://api.5dollarfootballapi.com/v1` · read-only `GET` · JSON · `Authorization: Bearer <key>`. Paths below are relative to this base. The project stores `FIVEDOLLARFOOTBALL_API_KEY` in ignored `.env.local`; do not paste a key into a URL, logs or Git. [1]

From the repository root, with the project Python environment active, this example reads one page without writing to MongoDB:

```python
from dotenv import dotenv_values
import requests

key = dotenv_values(".env.local")["FIVEDOLLARFOOTBALL_API_KEY"]
response = requests.get(
    "https://api.5dollarfootballapi.com/v1/leagues/4160026622/fixtures",
    headers={"Authorization": f"Bearer {key}"},
    params={"status": "finished", "include": "events,stats", "per_page": 50, "page": 1},
    timeout=20,
)
response.raise_for_status()
body = response.json()
for match in body["data"]:
    print(match["id"], match["kickoff_utc"], len(match.get("events") or []))
print("More pages:", body["pagination"]["has_more"])
```

## Endpoint lookup

| GET path | Use |
|---|---|
| `/status` | Account plan, limits and usage; check before a backfill. [1] |
| `/countries`, `/leagues?country=GB-ENG&search=Premier`, `/leagues/{id}` | Resolve IDs, names and supported seasons. [1] |
| `/fixtures?league=4160026622&status=live&include=events,stats` | One league in play; live ignores the date window. Omitting `league` spans entitled leagues and is not used by the coordinator. [2] |
| `/fixtures?league=4160026622&start_time={start}&end_time={end}&include=events,stats` | One kickoff window, at most 24 hours; default today UTC. [2] |
| `/leagues/{id}/fixtures?status=finished&order=asc&include=events,stats` | Historical batch. Add `season` or bounded timestamps; no 24-hour cap. [11] |
| `/teams/{id}`, `/teams/{id}/fixtures` | Team reference and match history. [1] |
| `/standings?league={id}` | League standings; corner/card tables via `type`. Use only data available before prediction. [1] |
| `/fixtures/{id}?include=events,stats` | Single match, team IDs, kickoff, status, score, cards, corners, odds summary and requested details. [3] |
| `/fixtures/{id}/events`, `/fixtures/{id}/statistics` | Timeline or aggregate statistics alone. [4][5] |
| `/bookmakers`, `/fixtures/{id}/odds?bookmakers=bet365` | Bookmaker slugs and full single-match market prices. [6] |
| `/fixtures/{id}/odds/history?bookmaker=hkjc&market=asian` | Tick history, one bookmaker and market at a time, subject to plan and coverage. [7] |

**Project league IDs:** EPL `4160026622`, La Liga `4212821298`, A-League Men `813011793`, UEFA Champions League `2187079931` and `1318331555` including qualifying. Verify the phase via `/leagues/{id}`. Store IDs as strings or 64-bit integers, not signed 32-bit. [9]

**Tournament filter tested 2026-12-28:** `league` takes one ID. EPL `status=all` returned HTTP 200; `league=4160026622,4212821298` returned 404 `league_not_found`. Use one request per approved league, compatible window and page. Combine live and due finished games with `status=all` and local selection. See the [HKJC ID audit](5df_tournament_mapping.md) and [batch examples](5df_request_coordinator.md#batch-contract).

### Batch vs single response

The following are trimmed excerpts from the project's EPL checks, not complete payloads. Batch `data` is a list. `include=stats` returns **`statistics`**, not `stats`. [2][11]

```json
{
  "success": 1,
  "data": [{
    "id": 1443262292,
    "kickoff_utc": "2026-12-26T17:30:00+00:00",
    "kickoff_ts": 1798306200,
    "teams": {"home": {"name": "Hull"}, "away": {"name": "Liverpool"}},
    "goals": {"home": 1, "away": 1, "half_home": 0, "half_away": 1},
    "corners": {"home": 2, "away": 8, "half_home": 1, "half_away": 7},
    "events": [{"type": "corner", "minute": 6, "team": "away", "count": 1}],
    "statistics": {"xg": {"home": 1.32, "away": 2.52}, "attacks": {"home": 86, "away": 132}}
  }],
  "pagination": {"page": 1, "per_page": 50, "count": 3, "has_more": false}
}
```

Here `count: 3` describes the original page; only one fixture is shown. Do not use the event `count` as a team total. Count events by `type` and `team`, then reconcile against fixture totals.

Single responses use a `data` **object**. `/fixtures/{id}` returns the fixture directly as `data.id`, `data.events`, `data.statistics` when expanded. Dedicated endpoints use `data.fixture_id` plus `data.events` (array), `data.statistics` (object) or `data.bookmakers` (array). Example: single-match odds, trimmed. [3][4][5][6]

```json
{
  "success": 1,
  "data": {
    "fixture_id": 114984537,
    "bookmakers": [{"slug": "bet365", "odds": {
      "1x2": {"closing": {"home": 3.75, "draw": 3.8, "away": 1.9}},
      "corner_line": {"closing": {"line": 10.5, "over": 1.9, "under": 1.9}}
    }}]
  }
}
```

- **Pagination:** start `page=1`, advance while `pagination.has_more`. Normal fixture lists max 100 per page, 50 with `include`; `/fixtures` documents up to 500 for live. Use 50 for expanded requests and check pagination. Pin historical windows and deduplicate by fixture ID. [2][11]
- **Time:** `start_time` inclusive, `end_time` exclusive, UTC Unix seconds. For a Hong Kong day, convert consecutive `Asia/Hong_Kong` midnights to UTC. The Hull kickoff above is **2026-12-27 01:30 HKT**. Store UTC, display UTC+8. [2]
- **Events:** minute and side, not exact wall-clock timestamps. Do not add minutes to scheduled kickoff to infer exact UTC: stoppage time, half-time and feed delay matter. Preserve raw minute (including values above 90), period order, `first_seen_at` and revisions. Multiple events can share a minute. [4]

## Odds and HKJC limitations

- List `include=odds` returns **Bet365** summaries, often only a numeric line for totals/handicaps. `bookmaker=hkjc` filters fixtures by coverage; it does **not** switch list prices. Use plural `bookmakers=hkjc` on single-match odds. [1][2][6]
- Full odds use `opening`, `closing`, `inplay`; missing prices can be null. Bet365 includes 1X2, Asian handicap, goal/corner/card lines, selected half-time markets, BTTS and fixed goal lines. One `inplay` value is not a price path. [6]
- **HKJC coverage matrix:** 1X2 (HAD) pre-match only; Asian handicap (HDC) and goal line (HIL) pre-match and live. No listed HKJC corner line (CHL), three-way handicap (HHA), half-time or card lines. Asian handicap is not HHA. Do not assume a historical HKJC backfill is possible because a generic market parameter exists. [1]
- History uses singular `bookmaker` and `market` (e.g. `1x2`, `asian`, `goalline`, `corner`). `data.ticks[]` is oldest first, with `recorded_at` UTC, nullable match minute, score, prices and applicable line. Regular pages default 100, max 500. Bet365 `goalline_fixed` groups ticks by line under `lines`, max 1,000. Recording time is not event time. [7]

## Plan and request budget

Monthly USD list prices; verify `/status` and league coverage before a run. History limits are access ceilings, not a guarantee of complete events or prices. [1][8][9][10][12]

| Plan | Requests per account | Coverage and limits |
|---|---|---|
| Free, $0 | 60/hour, also max 20/min | Top five European leagues; 3 months; batch events/stats, single Bet365 odds. No batch odds. |
| Community, $0 if eligible | 300/hour, also max 20/min | Free coverage plus one country's leagues; 12 months. Check actual entitlements. |
| Pro, $5 | 10/min | 130+ competitions including all four above; 12 months; Bet365 list odds, no tick history or HKJC. |
| Ultra, $25 | 40/min | All leagues, 20 bookmakers, tick history where available; some competitions back to 2014. $35/45/55/65 for 60/80/100/120 requests per minute respectively. |
| Education, partner course | Baseline 10/min | Pro competitions, 12 months, 20 books and tick history; course terms vary. |
| Business | Custom | Contract-specific; `include=odds_full` requires activation and `status=live`. [2] |

Quota is shared across keys. No separate daily/monthly pool on standard plans. Monitor `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`. One page per minute uses all 60 Free requests/hour; reserve capacity for pagination and retries. [1]

- Errors: `success: 0` with `error.code`, `message` and `request_id`. Check HTTP status before treating an empty list as no fixtures. Check `notice` for plan filtering. [1][2]
- `301 league_moved`: resolve `error.canonical_id`. `400`: fix parameters. `401`: check credentials. `403 insufficient_plan`: change query or entitlement, not retries. `429`: respect `Retry-After`. For transient server failures, use bounded backoff. [1][2]

## Project policy and dated access check

Our [collection plan](5df_implementation_plan.md) uses one final per historical game, not one request per game. Batch by league with `include=events,stats`; one expanded page can cover 50 matches. For every odds-covered game, use [configurable sampling](5df_controls.md) (Pro starting interval: two minutes, independent of HKJC) plus a final by default at FT + 60 minutes. Use spare quota to recheck from FT + 24 hours and append a [new final revision](5df_database.md) only for a meaningful change. These are project choices, not 5DF delivery guarantees. Route all callers through the [shared account coordinator](5df_request_coordinator.md); backfill also uses spare quota only.

**EPL check on 2026-12-28 (Free):** `season=26/27&status=finished&order=asc` on `/leagues/4160026622/fixtures` returned 120 distinct finished fixtures over two unexpanded pages, starting 10 October. Explicit August and September month windows returned 403. The [provider's EPL coverage report](https://5dollarfootballapi.com/docs/data-quality/4160026622.json) then listed 169 finished games starting 22 August, a gap of 49. These are dated counts, not a permanent cutoff. A successful season query alone does not establish full coverage.

**Pro check on 2026-12-29 HKT:** `/status` returned `pro`, 10 requests per 60 s. The [read-only Pro audit](5df_pro_audit.md) returned 170 EPL finals from the opening round, 499 across the four main leagues and 90 additional UCL qualifiers. This is access evidence, not independent verification of every fixture. Preserve xG gaps and timeline discrepancies. No import performed.

## Research checks before backtesting

1. Confirm the HKJC tournament edition and phase against a reviewed 5DF league first. Map 5DF fixture IDs to HKJC IDs using competition, normalized home/away names and UTC kickoff. Review ambiguous matches and reschedules. Never join on team names alone.
2. For a decision at time T, use only observations received by T. Join the latest prior HKJC snapshot, record its age and reject stale prices. Five-minute odds sampling cannot price an event to the second. Never substitute Bet365 prices for HKJC execution.
3. Validate coverage per league. In one project check of 50 finished EPL fixtures, one team-level corner timeline disagreed with its total and seven games showed 0/0 possession. These are sample findings, not provider-wide error rates.
4. Free-key checks succeeded for batch events/stats and single Bet365 odds. Batch odds, HKJC odds and price history returned HTTP 403. After upgrade, Pro allowed Bet365 batch odds but not the tested HKJC prices or Bet365 tick history. See the [Pro results](5df_pro_audit.md).

Football data by [5DollarFootballAPI](https://5dollarfootballapi.com/). Check attribution and redistribution terms before publishing. [1]

## Sources

[1] https://5dollarfootballapi.com/docs
[2] https://5dollarfootballapi.com/docs/fixtures
[3] https://5dollarfootballapi.com/docs/fixture
[4] https://5dollarfootballapi.com/docs/events
[5] https://5dollarfootballapi.com/docs/statistics
[6] https://5dollarfootballapi.com/docs/odds
[7] https://5dollarfootballapi.com/docs/odds-history
[8] https://5dollarfootballapi.com/pricing
[9] https://5dollarfootballapi.com/docs/league-coverage
[10] https://5dollarfootballapi.com/llms.txt
[11] https://5dollarfootballapi.com/docs/league-fixtures
[12] https://5dollarfootballapi.com/docs/education
