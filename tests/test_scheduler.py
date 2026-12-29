"""Unit tests for scheduler.py - time computation and rule evaluation logic."""

from datetime import datetime, timedelta, timezone

import pytest

from hkjc_scrapper.models import (
    Match,
    MatchFilter,
    Observation,
    Schedule,
    ScheduleTrigger,
    Team,
    Tournament,
    WatchRule,
)
from hkjc_scrapper.scheduler import (
    MATCH_DURATION_MINUTES,
    compute_event_boundary,
    compute_trigger_time,
    parse_kickoff_time,
)

# Fixed kickoff for tests: 2026-03-10 20:00 HK time
HK_TZ = timezone(timedelta(hours=8))
KICKOFF = datetime(2026, 3, 10, 20, 0, 0, tzinfo=HK_TZ)
KICKOFF_STR = "2026-03-10T20:00:00.000+08:00"


# ============================================================================
# parse_kickoff_time
# ============================================================================

class TestParseKickoffTime:

    def test_parse_standard_format(self):
        dt = parse_kickoff_time("2026-03-10T20:00:00.000+08:00")
        assert dt.year == 2026
        assert dt.month == 3
        assert dt.day == 10
        assert dt.hour == 20
        assert dt.minute == 0

    def test_parse_preserves_timezone(self):
        dt = parse_kickoff_time("2026-03-10T20:00:00.000+08:00")
        assert dt.utcoffset() == timedelta(hours=8)

    def test_parse_invalid_raises(self):
        with pytest.raises(ValueError):
            parse_kickoff_time("not-a-date")


# ============================================================================
# compute_trigger_time
# ============================================================================

class TestComputeTriggerTime:

    def test_before_kickoff(self):
        result = compute_trigger_time(KICKOFF, "before_kickoff", 30)
        expected = KICKOFF - timedelta(minutes=30)
        assert result == expected

    def test_before_kickoff_no_minutes(self):
        result = compute_trigger_time(KICKOFF, "before_kickoff", None)
        assert result is None

    def test_at_kickoff(self):
        result = compute_trigger_time(KICKOFF, "at_kickoff")
        assert result == KICKOFF

    def test_at_halftime(self):
        result = compute_trigger_time(KICKOFF, "at_halftime")
        expected = KICKOFF + timedelta(minutes=45)
        assert result == expected

    def test_after_kickoff(self):
        result = compute_trigger_time(KICKOFF, "after_kickoff", 60)
        expected = KICKOFF + timedelta(minutes=60)
        assert result == expected

    def test_after_kickoff_no_minutes(self):
        result = compute_trigger_time(KICKOFF, "after_kickoff", None)
        assert result is None

    def test_unknown_event(self):
        result = compute_trigger_time(KICKOFF, "unknown_event")
        assert result is None


# ============================================================================
# compute_event_boundary
# ============================================================================

class TestComputeEventBoundary:

    def test_kickoff(self):
        result = compute_event_boundary(KICKOFF, "kickoff")
        assert result == KICKOFF

    def test_halftime(self):
        result = compute_event_boundary(KICKOFF, "halftime")
        assert result == KICKOFF + timedelta(minutes=45)

    def test_fulltime(self):
        result = compute_event_boundary(KICKOFF, "fulltime")
        assert result == KICKOFF + timedelta(minutes=MATCH_DURATION_MINUTES)

    def test_unknown(self):
        result = compute_event_boundary(KICKOFF, "extra_time")
        assert result is None


# ============================================================================
# MatchScheduler._schedule_observation (unit-level logic tests)
# ============================================================================

def _make_match(
    match_id="50001111",
    front_end_id="FB9999",
    kickoff_str=KICKOFF_STR,
    status="SCHEDULED",
) -> Match:
    """Create a minimal Match for testing."""
    return Match(
        id=match_id,
        frontEndId=front_end_id,
        matchDate="2026-03-10+08:00",
        kickOffTime=kickoff_str,
        status=status,
        updateAt="2026-03-10T10:00:00.000+08:00",
        homeTeam=Team(id="T1", name_en="Team A", name_ch="A隊"),
        awayTeam=Team(id="T2", name_en="Team B", name_ch="B隊"),
        tournament=Tournament(
            id="TN1", code="EPL", name_en="Eng Premier", name_ch="英超"
        ),
    )


def _make_rule(name: str = "Test Rule") -> WatchRule:
    """Minimal WatchRule for scheduler tests that need the rule arg."""
    return WatchRule(
        name=name,
        enabled=True,
        match_filter=MatchFilter(),
        observations=[],
    )


class TestSchedulerScheduleLogic:
    """Tests for the scheduling logic via MatchScheduler._schedule_observation."""

    def _make_scheduler(self):
        """Create a MatchScheduler with mocked dependencies."""
        from unittest.mock import MagicMock

        from hkjc_scrapper.scheduler import MatchScheduler

        scheduler = MatchScheduler.__new__(MatchScheduler)
        scheduler.client = MagicMock()
        scheduler.db = MagicMock()
        scheduler.settings = MagicMock()
        scheduler._scheduler = MagicMock()
        scheduler._shutdown_event = MagicMock()
        scheduler._scheduled_keys = set()
        return scheduler

    def test_event_mode_schedules_future_trigger(self):
        """Event trigger in the future gets scheduled."""
        scheduler = self._make_scheduler()
        match = _make_match()
        obs = Observation(
            odds_types=["HAD", "HHA"],
            schedule=Schedule(
                mode="event",
                triggers=[ScheduleTrigger(event="before_kickoff", minutes=30)],
            ),
        )

        # "now" is well before kickoff - 30min
        now = KICKOFF - timedelta(hours=2)
        count = scheduler._schedule_observation(match, obs, now, _make_rule())

        assert count == 1
        scheduler._scheduler.add_job.assert_called_once()

    def test_event_mode_skips_past_trigger(self):
        """Event trigger in the past is not scheduled."""
        scheduler = self._make_scheduler()
        match = _make_match()
        obs = Observation(
            odds_types=["HAD"],
            schedule=Schedule(
                mode="event",
                triggers=[ScheduleTrigger(event="before_kickoff", minutes=30)],
            ),
        )

        # "now" is after kickoff already
        now = KICKOFF + timedelta(hours=1)
        count = scheduler._schedule_observation(match, obs, now, _make_rule())

        assert count == 0
        scheduler._scheduler.add_job.assert_not_called()

    def test_event_mode_deduplicates(self):
        """Same trigger is not scheduled twice."""
        scheduler = self._make_scheduler()
        match = _make_match()
        obs = Observation(
            odds_types=["HAD"],
            schedule=Schedule(
                mode="event",
                triggers=[ScheduleTrigger(event="at_kickoff")],
            ),
        )

        now = KICKOFF - timedelta(hours=1)
        count1 = scheduler._schedule_observation(match, obs, now, _make_rule())
        count2 = scheduler._schedule_observation(match, obs, now, _make_rule())

        assert count1 == 1
        assert count2 == 0  # Deduplicated

    def test_continuous_mode_schedules_interval(self):
        """Continuous mode with valid window gets scheduled."""
        scheduler = self._make_scheduler()
        match = _make_match()
        obs = Observation(
            odds_types=["CHL"],
            schedule=Schedule(
                mode="continuous",
                interval_seconds=300,
                start_event="kickoff",
                end_event="fulltime",
            ),
        )

        # "now" is before kickoff
        now = KICKOFF - timedelta(hours=1)
        count = scheduler._schedule_observation(match, obs, now, _make_rule())

        assert count == 1
        scheduler._scheduler.add_job.assert_called_once()

    def test_continuous_mode_skips_ended_window(self):
        """Continuous mode where window already ended is not scheduled."""
        scheduler = self._make_scheduler()
        match = _make_match()
        obs = Observation(
            odds_types=["CHL"],
            schedule=Schedule(
                mode="continuous",
                interval_seconds=300,
                start_event="kickoff",
                end_event="fulltime",
            ),
        )

        # "now" is well after fulltime
        now = KICKOFF + timedelta(hours=3)
        count = scheduler._schedule_observation(match, obs, now, _make_rule())

        assert count == 0

    def test_multiple_triggers_in_event_mode(self):
        """Multiple triggers all get scheduled if in the future."""
        scheduler = self._make_scheduler()
        match = _make_match()
        obs = Observation(
            odds_types=["HAD"],
            schedule=Schedule(
                mode="event",
                triggers=[
                    ScheduleTrigger(event="before_kickoff", minutes=30),
                    ScheduleTrigger(event="at_kickoff"),
                    ScheduleTrigger(event="at_halftime"),
                ],
            ),
        )

        now = KICKOFF - timedelta(hours=2)
        count = scheduler._schedule_observation(match, obs, now, _make_rule())

        assert count == 3


# ============================================================================
# MatchScheduler error notification tests
# ============================================================================

class TestSchedulerErrorNotifications:
    """Tests that errors during discovery/fetch trigger TG notifications."""

    def _make_scheduler(self, tg=None):
        from unittest.mock import MagicMock
        from hkjc_scrapper.config import Settings
        from hkjc_scrapper.scheduler import MatchScheduler
        scheduler = MatchScheduler.__new__(MatchScheduler)
        scheduler.client = MagicMock()
        scheduler.db = MagicMock()
        # Use a real Settings instance so retry-budget math works; only
        # override the toggles we care about.
        scheduler.settings = Settings()
        scheduler.settings.TG_DISCOVERY_INCLUDE_RULES = False
        scheduler._scheduler = MagicMock()
        scheduler._shutdown_event = MagicMock()
        scheduler._scheduled_keys = set()
        scheduler.tg = tg
        return scheduler

    def test_five_market_fetch_scopes_graphql_by_internal_match_id(self, sample_response_data):
        from unittest.mock import MagicMock
        from hkjc_scrapper.client import HKJCGraphQLClient

        scheduler = self._make_scheduler(tg=MagicMock())
        scheduler.client = HKJCGraphQLClient(scheduler.settings)
        target = sample_response_data["data"]["matches"][0]
        markets = ["HAD", "HIL", "HDC", "CHL", "HHA"]

        def post(payload, op_name):
            if not payload["variables"]["matchIds"]:
                return {"errors": [{"message": "Invalid queration arguments. Try double-checking it!"}],
                        "data": {"matches": None}}
            return {"data": {"matches": [target]}}

        scheduler.client._post_graphql = MagicMock(side_effect=post)
        scheduler.db.save_matches.return_value = {"matches_upserted": 1, "odds_snapshots": 5}
        scheduler.execute_fetch(target["id"], target["frontEndId"], markets)
        variables = scheduler.client._post_graphql.call_args.args[0]["variables"]
        assert variables["matchIds"] == [target["id"]]
        assert variables["fbOddsTypes"] == variables["fbOddsTypesM"] == markets
        scheduler.db.save_matches.assert_called_once()
        scheduler.tg.notify_fetch.assert_called_once()
        scheduler.tg.notify_error.assert_not_called()

    def test_execute_fetch_notifies_tg_on_error(self):
        from unittest.mock import MagicMock
        tg = MagicMock()
        scheduler = self._make_scheduler(tg=tg)
        # Make the API call raise
        scheduler.client.send_detailed_match_list_request.side_effect = RuntimeError("API timeout")

        scheduler.execute_fetch("50001111", "FB9999", ["HAD"])

        tg.notify_error.assert_called_once()
        call_args = tg.notify_error.call_args[0]
        assert "FB9999" in call_args[0]
        assert isinstance(call_args[1], RuntimeError)

    def test_execute_fetch_no_tg_does_not_crash(self):
        scheduler = self._make_scheduler(tg=None)
        scheduler.client.send_detailed_match_list_request.side_effect = RuntimeError("boom")
        # Should not raise
        scheduler.execute_fetch("50001111", "FB9999", ["HAD"])

    def test_run_discovery_notifies_tg_on_error(self):
        from unittest.mock import MagicMock
        tg = MagicMock()
        scheduler = self._make_scheduler(tg=tg)
        scheduler.client.send_basic_match_list_request.side_effect = ConnectionError("Network error")

        # _discover_tournaments also uses client - make it not raise
        scheduler.client.send_tournament_list_request.return_value = {"data": {"tournamentList": []}}

        scheduler.run_discovery()

        tg.notify_error.assert_called_once()
        call_args = tg.notify_error.call_args[0]
        assert "Discovery" in call_args[0]

    def test_run_discovery_no_tg_does_not_crash(self):
        scheduler = self._make_scheduler(tg=None)
        scheduler.client.send_tournament_list_request.return_value = {"data": {"tournamentList": []}}
        scheduler.client.send_basic_match_list_request.side_effect = ConnectionError("boom")
        # Should not raise
        scheduler.run_discovery()


# ============================================================================
# Retry budget + call_with_retry
# ============================================================================

class TestRetryBudget:
    """compute_retry_budget rules described in scheduler.compute_retry_budget."""

    def test_continuous_60s_with_30s_timeout_allows_one_retry(self):
        from hkjc_scrapper.scheduler import compute_retry_budget
        # budget = 60-5 = 55; cost = 30+1 = 31; 55 // 31 = 1; capped at 3 -> 1
        assert compute_retry_budget(60, 30, 1.0, 3) == 1

    def test_continuous_long_interval_hits_cap(self):
        from hkjc_scrapper.scheduler import compute_retry_budget
        # budget = 300-5 = 295; 295 // 31 ~= 9; capped at 3 -> 3
        assert compute_retry_budget(300, 30, 1.0, 3) == 3

    def test_continuous_short_interval_yields_zero_retries(self):
        from hkjc_scrapper.scheduler import compute_retry_budget
        # budget = 20-5 = 15; 15 // 31 = 0
        assert compute_retry_budget(20, 30, 1.0, 3) == 0

    def test_event_mode_uses_fixed_budget(self):
        from hkjc_scrapper.scheduler import compute_retry_budget
        # event budget default 120; 120 // 31 ~= 3; capped at 3 -> 3
        assert compute_retry_budget(None, 30, 1.0, 3) == 3

    def test_event_mode_capped_at_max_retries(self):
        from hkjc_scrapper.scheduler import compute_retry_budget
        # huge event budget, low cap
        assert compute_retry_budget(None, 1, 0.0, 2, event_budget_seconds=10_000) == 2


class TestCallWithRetry:
    """call_with_retry should retry transient errors only."""

    def _settings(self, timeout=30, backoff=0.0, cap=3):
        from hkjc_scrapper.config import Settings
        s = Settings()
        s.HKJC_REQUEST_TIMEOUT_SECONDS = timeout
        s.HKJC_RETRY_BACKOFF_SECONDS = backoff
        s.HKJC_MAX_RETRIES = cap
        return s

    def test_retries_on_timeout_then_succeeds(self):
        import requests
        from hkjc_scrapper.scheduler import call_with_retry
        calls = {"n": 0}

        def fn():
            calls["n"] += 1
            if calls["n"] < 2:
                raise requests.Timeout("slow")
            return "ok"

        result = call_with_retry(
            fn, "test", self._settings(), interval_seconds=300
        )
        assert result == "ok"
        assert calls["n"] == 2

    def test_raises_after_exhausting_retries(self):
        import requests
        from hkjc_scrapper.scheduler import call_with_retry

        def fn():
            raise requests.Timeout("always slow")

        with pytest.raises(requests.Timeout):
            call_with_retry(
                fn, "test", self._settings(cap=1), interval_seconds=300
            )

    def test_does_not_retry_validation_error(self):
        from pydantic import ValidationError as VErr
        from hkjc_scrapper.scheduler import call_with_retry
        from hkjc_scrapper.models import Match
        calls = {"n": 0}

        def fn():
            calls["n"] += 1
            # Raise a real ValidationError
            Match(id="x")  # missing required fields -> ValidationError

        with pytest.raises(VErr):
            call_with_retry(
                fn, "test", self._settings(), interval_seconds=300
            )
        assert calls["n"] == 1  # no retry

    def test_does_not_retry_http_error(self):
        import requests
        from hkjc_scrapper.scheduler import call_with_retry
        calls = {"n": 0}

        def fn():
            calls["n"] += 1
            raise requests.HTTPError("500 server error")

        with pytest.raises(requests.HTTPError):
            call_with_retry(
                fn, "test", self._settings(), interval_seconds=300
            )
        assert calls["n"] == 1  # no retry
