"""Integration tests for client.py - actually calls HKJC API.

Live tests are marked with @pytest.mark.integration and skipped by default.

Run with: pytest -m integration
Or skip with: pytest -m "not integration"
"""

import pytest

from hkjc_scrapper.client import HKJCGraphQLClient
from hkjc_scrapper.config import Settings
from hkjc_scrapper.parser import parse_matches_response


def test_discovery_selects_markets_without_requesting_pool_data(mocker):
    client = HKJCGraphQLClient(Settings(_env_file=None))
    post = mocker.patch.object(client, "_post_graphql")
    client.send_basic_match_list_request()
    variables = post.call_args.args[0]["variables"]
    assert {"HAD", "CHL"} <= set(variables["fbOddsTypesM"])
    assert variables["fbOddsTypes"] == []


@pytest.mark.integration
def test_fetch_basic_match_list():
    """Test fetching basic match list from live API."""
    client = HKJCGraphQLClient(Settings())

    response = client.send_basic_match_list_request()

    assert "data" in response
    assert "matches" in response["data"]
    assert isinstance(response["data"]["matches"], list)

    # An empty result is legitimate only if the detailed feed is quiet too.
    matches = parse_matches_response(response)
    if not matches:
        assert not parse_matches_response(client.send_detailed_match_list_request(["HAD"])), (
            "Discovery returned no matches while HAD markets are live"
        )
    assert all(not match.foPools for match in matches)

    print(f"\nFetched {len(response['data']['matches'])} matches (basic)")


@pytest.mark.integration
def test_fetch_detailed_match_list_with_odds():
    """Test fetching detailed match list with odds from live API."""
    client = HKJCGraphQLClient(Settings())

    # Fetch HAD and CHL odds
    response = client.send_detailed_match_list_request(
        odds_types=["HAD", "CHL"]
    )

    assert "data" in response
    assert "matches" in response["data"]

    matches = response["data"]["matches"]
    assert isinstance(matches, list)

    if matches:
        # Check first match has odds
        first_match = matches[0]
        print(f"\nMatch {first_match.get('frontEndId')}: {first_match['homeTeam']['name_en']} vs {first_match['awayTeam']['name_en']}")
        print(f"FoPools: {len(first_match.get('foPools', []))}")

        # Verify foPools exist
        if first_match.get("foPools"):
            odds_types = [pool["oddsType"] for pool in first_match["foPools"]]
            print(f"Odds types: {odds_types}")


@pytest.mark.integration
def test_fetch_and_parse_integration():
    """End-to-end test: fetch from API and parse into models."""
    client = HKJCGraphQLClient(Settings())

    # Fetch with specific odds types
    response = client.fetch_matches_for_odds(
        odds_types=["HAD", "HHA", "CHL"],
        with_preflight=True
    )

    # Parse into Pydantic models
    matches = parse_matches_response(response)

    assert len(matches) > 0
    assert all(hasattr(m, "frontEndId") for m in matches)

    print(f"\nSuccessfully parsed {len(matches)} matches from live API")
    for match in matches[:3]:
        print(f"  {match.frontEndId}: {match.homeTeam.name_en} vs {match.awayTeam.name_en} [{match.status}]")
        print(f"    Odds types: {[p.oddsType for p in match.foPools]}")


@pytest.mark.integration
def test_options_preflight():
    """Test OPTIONS preflight request."""
    client = HKJCGraphQLClient(Settings())

    response = client.send_options_preflight()

    # OPTIONS should return 2xx status
    assert response.status_code in [200, 204]


@pytest.mark.integration
def test_fetch_tournament_list():
    """Test fetching tournament list from live API."""
    client = HKJCGraphQLClient(Settings())

    response = client.send_tournament_list_request()

    assert "data" in response
    assert "tournamentList" in response["data"]

    tournaments = response["data"]["tournamentList"]
    assert isinstance(tournaments, list)
    assert len(tournaments) > 0

    # Verify structure
    first = tournaments[0]
    assert "id" in first
    assert "code" in first
    assert "name_en" in first
    assert "name_ch" in first

    print(f"\nFetched {len(tournaments)} tournaments")
    for t in tournaments[:5]:
        print(f"  {t['code']}: {t['name_en']} / {t['name_ch']}")
