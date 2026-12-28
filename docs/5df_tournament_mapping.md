# HKJC → 5DF tournament audit · 28 December 2026 HKT

[Module II tracker](5df_tracker.md) · [Full CSV: one row per HKJC ID](5df_tournament_mapping.csv) · [Coordinator](5df_request_coordinator.md) · [Versioned links](5df_database.md)

**29 December update:** This is the original Free baseline. The [Pro account audit](5df_pro_audit.md) subsequently confirmed entitlement to all four priority competitions and UCL qualifying. Nine of the twelve discovered league candidates were listed. Access is not a new cross-provider fixture verification. The CSV retains its original plan hints.

**Research snapshot, not a production allowlist.** HKJC returned **178 tournament IDs, 121 distinct codes**. The separate odds discovery call returned **71 fixtures in 12 tournaments** before rule filtering. The reference list includes older editions, not just competitions taking bets today. A code can span IDs; a provider can split a competition by phase. No AWS rule or database was changed.

## What was checked

- Used the [HKJC client](../src/hkjc_scrapper/client.py) methods `send_tournament_list_request` and `send_basic_match_list_request`. Matched English/Chinese labels, geography, tier, gender and stage against the public 5DF quality catalog [5] (2,828 leagues, generated 2026-12-28 05:05 UTC) and coverage list [4]. No fuzzy-name auto-approval.
- Account `GET /v1/leagues` [1] returned five leagues, no further pages: EPL, SFL, FFL, GSL, ISA. **Free** means listed on this account. Other access hints use the public plan labels, not paid-account tests. The CSV's semicolon-separated names, plans and 365-day counts follow the ID order. Counts describe each entire provider league, not HKJC editions or guaranteed future fields. Zero recent finals does not prove a competition was discontinued.
- `GET /v1/fixtures?league=4160026622&status=all&start_time=1798560000&end_time=1798646400&include=events,stats&per_page=50&page=1` [2] returned three games; the following HKT day returned seven. EPL `status=live` accepted the filter but was empty. SFL returned HTTP 200 with no games in the tested window. AD1 and main UCL returned 403 `insufficient_plan`, **not zero fixtures**. A comma-separated EPL + SFL filter returned 404 `league_not_found`.
- Two outdated IDs in [4] resolved through `GET /v1/leagues/{id}`: Saudi `1796782054` → `1989521627`, UAE `960090100` → `448448227` (301 `league_moved`, `error.canonical_id`). Both canonical IDs returned 403 on Free. Keep redirects for historical lookup, not as extra competitions.

## Evidence by distinct HKJC code

| Evidence | Codes | HKJC IDs | What it proves |
| --- | --- | --- | --- |
| fixture-verified | 1 | 1 | Ordered teams and kickoff match for sampled games only. |
| catalog | 93 | 140 | One plausible competition in catalog; edition and fixtures unverified. |
| split | 13 | 15 | Multiple phases or divisions; resolve before dispatch. |
| review | 7 | 12 | Ambiguous competition, level or special edition. Do not route. |
| no-recent-finals | 6 | 8 | Named entry but zero finished games in the quality window. |
| unresolved | 1 | 2 | Generic CUP has no safe single target. |

## Four priority competitions

| HKJC code | HKJC ID | 5DF league IDs | Current evidence |
| --- | --- | --- | --- |
| EPL | 50071337 | 4160026622 | Free · 10 exact fixture pairs |
| SFL | 50072540 | 4212821298 | Free · filter accepted, no sample in window |
| UCL | 50070797 | 2187079931; 1318331555 | Pro · main then qualifying; main 403 on Free |
| AD1 | 50077785 | 813011793 | Pro · 403 on Free |

These are the design's original targets, not a fresh read of deployed rules. Only EPL and SFL are entitled on the tested Free key. Across the 94 single-candidate codes with recent results (including EPL), 5 were Free, 33 more labelled Pro and 56 labelled Ultra. Count split competitions per phase instead: for example, Belgian First Division A and its play-offs have different plan labels.

## Competitions in the odds discovery response

| Code | HKJC ID | Games | 5DF candidate ID | Access hint | Evidence |
| --- | --- | --- | --- | --- | --- |
| AD1 | 50077785 | 3 | 813011793 | pro | catalog |
| AD1W | 50078340 | 1 | 2604633125 | ultra | catalog |
| ED1 | 50073224 | 12 | 1161691669 | pro | catalog |
| ED2 | 50073225 | 12 | 3374240921 | ultra | catalog |
| EPL | 50071337 | 10 | 4160026622 | free | fixture-verified |
| EYP | 50081129 | 8 | 3723688071 | pro | catalog |
| PFL | 50072755 | 6 | 650171110 | pro | catalog |
| QSC | 50076130 | 2 | 3215605449 | ultra | catalog |
| SDL | 50072976 | 3 | 1989521627 | pro | catalog |
| SPL | 50072147 | 6 | 231360575 | pro | catalog |
| TL1 | 50075052 | 2 | 2947754633 | pro | catalog |
| UPR | 50073223 | 6 | 448448227 | pro | catalog |

Only EPL overlapped the Free list: 10 games. Eight more competitions (46 games) carry Pro labels. The other three (15 games: AD1W, ED2 and QSC) carry Ultra labels. These are discovery counts, **not** the user's selected matches. Pro would not automatically cover every new rule.

## Fixture evidence · EPL 50071337 → 4160026622

Matched **10/10** distinct provider games by exact UTC second and ordered home/away pair. Display HKT. Explicit name pairs: Hull City/Hull, Manchester City/Man City, Manchester Utd/Man Utd, Nottingham Forest/Nottm Forest. Revalidate if rescheduled. This verifies fixture identity, not live-stat completeness.

| HKJC match ID | 5DF fixture ID | Kickoff HKT | HKJC home | HKJC away |
| --- | --- | --- | --- | --- |
| 50082814 | 279435888 | 2026-12-30 03:30 | Tottenham | Brighton |
| 50082813 | 2406277575 | 2026-12-30 03:30 | Hull City | Leeds |
| 50082812 | 2924361578 | 2026-12-30 04:15 | Everton | Manchester City |
| 50082859 | 3931226442 | 2026-12-31 03:30 | Manchester Utd | Sunderland |
| 50082862 | 2578582706 | 2026-12-31 03:30 | Coventry | Brentford |
| 50082860 | 704090840 | 2026-12-31 03:30 | Crystal Palace | Bournemouth |
| 50082861 | 1933179968 | 2026-12-31 03:30 | Fulham | Arsenal |
| 50082816 | 3262305187 | 2026-12-31 03:30 | Newcastle | Nottingham Forest |
| 50082815 | 507555838 | 2026-12-31 04:15 | Aston Villa | Liverpool |
| 50082725 | 1321701612 | 2026-12-31 04:15 | Ipswich | Chelsea |

## All tournament codes and ID candidates

Read left to right, **not** positionally across providers. IDs in the same HKJC cell are separate editions/records, not one composite ID. Multiple 5DF IDs are alternatives, not a request to fetch every phase. Consult the CSV for the Chinese labels, provider names and exceptions. The catalog is a dated source, not proof that a league or all its seasons are accessible. For new rules, use the [approval and backfill process](5df_request_coordinator.md#adding-rules-and-backfilling).

| Code | Competition | HKJC IDs | Candidate 5DF IDs | Evidence |
| --- | --- | --- | --- | --- |
| AC2 | Asian Champions League 2 | 50075119 | 645518147 | catalog |
| ACL | Asian Champions League Elite | 50075755 | 258357995 | catalog |
| ACLW | Women Asian Champions League | 50073760 | 2847930934 | catalog |
| AD1 | A-League Men | 50077785 | 813011793 | catalog |
| AD1W | A-League Women | 50078340 | 2604633125 | catalog |
| AD2 | Australian Championship | 50077786 | 460268426 | catalog |
| AFA | Australia Cup | 50066753 | 265250194; 1634263399 | split |
| ANQ | Africa Cup of Nations Qualifiers | 50065698, 50076033 | 2810922035 | catalog |
| APLW | Women Argentine Division 1 | 50064772 | 181224491 | catalog |
| ASQ | Asian Cup Qualifiers | 50049043, 50069908 | 1612789205 | catalog |
| AT1 | Austrian Bundesliga | 50071739 | 3942501079 | catalog |
| ATC | Austrian Cup | 50071925 | 723721511 | catalog |
| BD1 | Brazilian Division 1 | 50045209, 50060945 | 3118717965 | catalog |
| BD1W | Women Brazilian Division 1 | 50046350 | 2173635391 | catalog |
| BD2 | Brazilian Division 2 | 50069839 | 522514093 | catalog |
| BDC | Brazilian Cup | 50065165, 50083043 | 2813670450 | catalog |
| BFC | Belgian Cup | 50078408 | 3540122518 | catalog |
| BFL | Belgian Division 1 | 50050161, 50072736 | 3960966399; 531696062 | split |
| BPC | Brazilian Paulista League | 50082969 | 3205453074 | catalog |
| BPCW | Women Brazilian Paulista League | 50068520 | 874673942 | catalog |
| CD1 | Chilean Division 1 | 50042548, 50060946, 50082547 | 1126893247 | catalog |
| CHC | Chilean Cup | 50061296 | 504204263 | catalog |
| CLB | Club Matches | 50030464, 50049466, 50070582 | 1330172603; 2452062237 | review |
| CNL | CONCACAF Nations League | 50076611 | 426261457; 719405155 | split |
| CUP | Cup Competition | 50030466, 50050517 | — | unresolved |
| DAC | Dutch Cup | 50079045 | 1180430599 | catalog |
| DACW | Women Dutch Cup | 50044559, 50058892, 50082386 | 2074865118 | catalog |
| DF2 | Dutch Division 2 | 50072683 | 3076036023 | catalog |
| DFL | Dutch Division 1 | 50072702 | 137325260 | catalog |
| DFLW | Women Dutch Division 1 | 50036008, 50052904, 50073343 | 2879907255 | catalog |
| DK1 | Danish Superliga | 50071735 | 357008264 | catalog |
| DKC | Danish Cup | 50075565 | 686557132 | catalog |
| DSCW | Women Dutch Super Cup | 50052113, 50072151 | 2348300454 | catalog |
| EAC | East Asian Championship | 50049488 | 2527230244 | no-recent-finals |
| EAW | Women East Asian Championship | 50049490 | 4037491965 | no-recent-finals |
| ED1 | English Championship | 50073224 | 1161691669 | catalog |
| ED2 | English League 1 | 50073225 | 3374240921 | catalog |
| ED3 | English League 2 | 50073226 | 1811185908 | catalog |
| EFA | FA Cup | 50080028 | 4270478511; 1803830772 | split |
| ELC | English League Cup | 50072185 | 1992465581 | catalog |
| ELCW | Women English League Cup | 50053763, 50076502 | 3942242303 | catalog |
| ELT | English League Trophy | 50073757 | 3715787885 | catalog |
| ENL | Euro Nations League | 50076219 | 80636319; 2272692175; 997232971; 2095840468; 2020098592 | split |
| EPL | English Premier League | 50071337 | 4160026622 | fixture-verified |
| EPLW | Women English Super League | 50034767, 50052906, 50069593, 50075060 | 289821894 | catalog |
| EYP | Egyptian Premier League | 50081129 | 3723688071 | catalog |
| FF2 | French Division 2 | 50032628, 50072775 | 3019278554 | catalog |
| FFA | French FA Cup | 50080560 | 2003453852 | catalog |
| FFL | French Division 1 | 50072542 | 3614399544 | catalog |
| FFLW | Women French Division 1 | 50036007, 50075062 | 4220211195 | catalog |
| FVL | Finnish Division 1 | 50045730, 50066265 | 2455284446 | catalog |
| GD2 | German Division 2 | 50031764, 50072721 | 2408766419 | catalog |
| GSC | German Cup | 50073517 | 367052296 | catalog |
| GSCW | Women German Cup | 50079549 | 1420865752 | catalog |
| GSL | German Division 1 | 50072572 | 686337048 | catalog |
| GSLW | Women German Division 1 | 50034442, 50052903, 50073859 | 4002329077 | catalog |
| IFC | Italian Cup | 50073389 | 3059168045 | catalog |
| IFCW | Women Italian Cup | 50082685 | 2691159548 | catalog |
| INT | International Matches | 50030465, 50049443, 50071381 | 1967686768; 1614730220; 4114123187; 2452062237 | review |
| ISA | Italian Division 1 | 50072541 | 3405541143 | catalog |
| ISAW | Women Italian Division 1 | 50034443, 50054504, 50076758 | 2054117208 | catalog |
| ISC | Italian Super Cup | 50082719 | 1942479514 | catalog |
| JD1 | Japanese Division 1 | 50072146 | 3836571083 | catalog |
| JD1W | Women Japanese Division 1 | 50034444, 50051055, 50073863 | 3189334773 | catalog |
| JD2 | Japanese Division 2 | 50042477, 50072297 | 3492701972 | catalog |
| JEC | Emperor's Cup | 50073507 | 505727925 | catalog |
| JECW | Empress's Cup | 50082008 | 2020691062 | catalog |
| JLC | Japanese League Cup | 50074377 | 3880488975 | catalog |
| JLCW | Women Japanese League Cup | 50075714 | 127350152 | catalog |
| JV1 | J1 100Y Vision League | 50061893 | 3836571083 | review |
| KD1 | Korean Division 1 | 50042478, 50063585 | 2270596712 | catalog |
| KD2 | Korean Division 2 | 50063709 | 3876892362 | catalog |
| KFA | Korean FA Cup | 50071352 | 3360583775 | catalog |
| LBC | Copa Libertadores | 50066382, 50072955 | 3899038422; 2455214366 | split |
| MCCW | Women Mexican Champion Cup | 50049992 | 3848089572 | catalog |
| MD1 | Mexican Division 1 | 50069644, 50071767 | 1591323032 | review |
| MLS | US Major League | 50062774 | 2221499861; 751043315 | split |
| MXL | Mexican Premier | 50071090 | 2540173422 | catalog |
| MXLW | Women Mexican Premier | 50049677, 50072148 | 407518865 | catalog |
| NTL | Norwegian Division 1 | 50045199, 50064599 | 3962220103 | catalog |
| NTLW | Women Norwegian Division 1 | 50046423, 50065203, 50080730 | 2236109490 | catalog |
| NWC | Norwegian Cup | 50077563 | 238871804 | catalog |
| PFC | Portuguese Cup | 50078330 | 765053036 | catalog |
| PFL | Portuguese Premier | 50051157, 50072755 | 650171110 | catalog |
| PLC | Portuguese League Cup | 50079115 | 2336067491 | catalog |
| QAC | Qatar Amir Cup | 50083162 | 1486768788 | catalog |
| QSC | Qatar Stars Cup | 50076130 | 3215605449 | catalog |
| QSL | Qatar Stars League | 50051180, 50068909, 50073750 | 2049158096 | catalog |
| RFC | Russian Cup | 50072387 | 2254808749 | no-recent-finals |
| RFCW | Women Russian Cup | 50070783 | 476394374 | no-recent-finals |
| RPL | Russian Premier | 50050024, 50071760 | 4293969916 | no-recent-finals |
| RPLW | Women Russian Premier | 50044721, 50064616 | 2486554444 | no-recent-finals |
| SAC | Copa Sudamericana | 50066407 | 42854782 | catalog |
| SAL | Swedish Division 1 | 50045208, 50066251 | 112989244 | catalog |
| SALW | Women Swedish Division 1 | 50047093, 50065711 | 38470722 | catalog |
| SAP | South African Premiership | 50081495 | 3356183732 | catalog |
| SDL | Saudi Pro League | 50033206, 50072976 | 1989521627 | catalog |
| SF2 | Spanish Division 2 | 50032641, 50073227 | 3685896960 | catalog |
| SFC | Spanish Cup | 50079132 | 1533388495 | catalog |
| SFCW | Women Spanish Cup | 50039892, 50081110 | 916115565 | catalog |
| SFL | Spanish Division 1 | 50072540 | 4212821298 | catalog |
| SFLW | Women Spanish Division 1 | 50035997, 50052925, 50074373 | 4202623990 | catalog |
| SKC | Saudi King's Cup | 50073293 | 3086687297 | review |
| SLCW | Women Scottish League Cup | 50065767, 50071846 | 521028854 | catalog |
| SPL | Scottish Premier | 50031774, 50072147 | 231360575 | catalog |
| SPLW | Women Scottish Premier | 50035998, 50052924, 50073353 | 840158711 | catalog |
| SU1 | Swiss Super League | 50071722 | 1810150156 | catalog |
| SUC | Swiss Cup | 50073484 | 3117380178 | catalog |
| SWC | Swedish Cup | 50074515 | 1286751475 | catalog |
| TL1 | Thai League 1 | 50059478, 50075052 | 2947754633 | catalog |
| UCL | UE Champions | 50070797 | 2187079931; 1318331555 | split |
| UCLW | Women UE Champions | 50071538 | 2056654954; 421069692 | split |
| UD1 | Uruguayan Division 1 | 50061959 | 2166640695; 3983423265; 3416987254 | split |
| UDC | Uruguayan Cup | 50074248 | 2013579621 | catalog |
| UEC | UE Cup | 50070798 | 2629778952; 2515803737 | split |
| UECW | Women Europa Cup | 50074019 | 1748420910; 62743878 | split |
| UEF | UE Conference | 50070799 | 51996766; 2009834352 | split |
| ULP | UAE League Cup | 50076034 | 1634151423 | catalog |
| UPP | UAE President Cup | 50076585 | 2209461175 | review |
| UPR | UAE Pro League | 50051587, 50073223 | 448448227 | catalog |
| WWCQ | Women World Championship Qualifiers | 50081517 | 1686960344 | review |

## Sources

- [1] https://5dollarfootballapi.com/docs/leagues
- [2] https://5dollarfootballapi.com/docs/fixtures
- [3] https://5dollarfootballapi.com/docs/league-fixtures
- [4] https://5dollarfootballapi.com/docs/league-coverage
- [5] https://5dollarfootballapi.com/docs/data-quality.json
- [6] https://5dollarfootballapi.com/docs
