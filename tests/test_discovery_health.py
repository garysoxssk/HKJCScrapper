"""Exercise discovery against a simulated hourly clock and in-memory MongoDB."""
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest

from hkjc_scrapper.config import Settings
from hkjc_scrapper.scheduler import MatchScheduler


@pytest.fixture
def cycle(mock_db, sample_watch_rule, mocker):
    clock = mocker.patch("hkjc_scrapper.scheduler.datetime", wraps=datetime)
    client, tg = Mock(), Mock(enabled=True)
    client.send_tournament_list_request.return_value = {"data": {"tournamentList": []}}
    settings = Settings(_env_file=None, DISCOVERY_INTERVAL_SECONDS=3600)
    sample_watch_rule.match_filter.teams = []
    sample_watch_rule.match_filter.tournaments = ["NOT_WATCHED"]
    mock_db.add_watch_rule(sample_watch_rule)

    def tick(hour, rows=None, errors=None):
        clock.now.return_value = datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(hours=hour)
        client.send_basic_match_list_request.return_value = {
            "data": {"matches": rows or []}, "errors": errors,
        }
        # Recreate scheduler to exercise restart persistence.
        MatchScheduler(client, mock_db, settings, tg).run_discovery()
        tg.notify_error.assert_not_called()
        return tg.notify_custom.call_count

    return tick


def test_daily_warning_survives_restart(cycle):
    for hour in range(49):
        assert cycle(hour) == hour // 24


@pytest.mark.parametrize("reason", ["outside_rule", "disabled", "malformed", "graphql", "gap"])
def test_interrupted_streak(cycle, reason, mock_db, sample_watch_rule, sample_match):
    for hour in range(24):
        assert cycle(hour) == 0
    if reason == "disabled":
        mock_db.disable_watch_rule(sample_watch_rule.name)
        assert cycle(24) == 0
        mock_db.enable_watch_rule(sample_watch_rule.name)
    elif reason == "graphql":
        assert cycle(24, errors=[{"message": "partial failure"}]) == 0
    elif reason != "gap":
        row = sample_match.model_dump() if reason == "outside_rule" else {"id": "bad"}
        assert cycle(24, [row]) == 0
    for hour in range(25, 49):
        assert cycle(hour) == 0
    assert cycle(49) == 1
