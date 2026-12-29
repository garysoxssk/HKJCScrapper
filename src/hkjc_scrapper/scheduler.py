"""Rule-based scheduler for HKJC odds fetching.

Two-layer architecture:
  Layer 1 (Discovery): Periodic job that discovers matches matching watch rules
    and schedules/updates fetch jobs.
  Layer 2 (Fetch): One-shot or interval jobs that actually call API, parse, save.

Tournament discovery is also run during each discovery cycle.
"""

import json
import logging
import signal
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Callable, TypeVar

import requests
from apscheduler.events import EVENT_JOB_ERROR, EVENT_JOB_EXECUTED
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.date import DateTrigger
from apscheduler.triggers.interval import IntervalTrigger
from pydantic import ValidationError

from hkjc_scrapper.client import HKJCGraphQLClient
from hkjc_scrapper.config import Settings
from hkjc_scrapper.discovery_health import record_discovery
from hkjc_scrapper.db import MongoDBClient
from hkjc_scrapper.models import Match, Observation, WatchRule
from hkjc_scrapper.parser import (
    filter_matches_by_rule,
    format_validation_errors,
    get_match_description,
    parse_matches_response,
)
from hkjc_scrapper.tg_msg_client import TGMessageClient

logger = logging.getLogger(__name__)

T = TypeVar("T")


# Retryable network exceptions (transport-level only; HTTP 4xx/5xx and parse
# errors are intentionally NOT retried — see compute_retry_budget docstring).
_RETRYABLE_EXCEPTIONS = (
    requests.Timeout,
    requests.ConnectionError,
    requests.exceptions.ChunkedEncodingError,
)


def compute_retry_budget(
    interval_seconds: int | None,
    timeout_seconds: int,
    backoff_seconds: float,
    max_retries_cap: int,
    event_budget_seconds: int = 120,
) -> int:
    """Compute the maximum number of retries that fit within the schedule.

    Rules:
    - Continuous mode: budget is `interval_seconds - safety_margin (5s)`.
    - Event/one-shot mode (interval_seconds is None): use a fixed budget
      (default 120s) capped at max_retries_cap.

    The number of retries that fit is `budget // (timeout + backoff)`.
    Capped at max_retries_cap. Floor of zero.

    Args:
        interval_seconds: polling interval for continuous jobs, or None for event
        timeout_seconds: per-request timeout
        backoff_seconds: base backoff between attempts
        max_retries_cap: absolute ceiling (e.g., 3)
        event_budget_seconds: fixed budget for event jobs

    Returns:
        Max number of retries (NOT counting the initial attempt). 0 means
        "no retries, just one attempt".
    """
    if interval_seconds is None:
        budget = event_budget_seconds
    else:
        budget = interval_seconds - 5  # safety margin before next poll
    if budget <= 0:
        return 0
    cost_per_attempt = timeout_seconds + max(backoff_seconds, 0)
    if cost_per_attempt <= 0:
        return max_retries_cap
    fits = int(budget // cost_per_attempt)
    return max(0, min(max_retries_cap, fits))


def call_with_retry(
    fn: Callable[[], T],
    op_name: str,
    settings: Settings,
    interval_seconds: int | None = None,
) -> T:
    """Run `fn` with budget-aware retries on transient network failures.

    Only transport-level exceptions (Timeout/ConnectionError/ChunkedEncoding)
    are retried. HTTP 4xx/5xx, JSONDecodeError, ValidationError, etc. fall
    through unchanged — those are not transient.

    Args:
        fn: callable that performs the network operation
        op_name: short label for logs
        settings: app settings (for timeout/backoff/cap)
        interval_seconds: budget hint — polling interval for continuous,
            None for event/one-shot
    """
    max_retries = compute_retry_budget(
        interval_seconds=interval_seconds,
        timeout_seconds=settings.HKJC_REQUEST_TIMEOUT_SECONDS,
        backoff_seconds=settings.HKJC_RETRY_BACKOFF_SECONDS,
        max_retries_cap=settings.HKJC_MAX_RETRIES,
    )

    attempt = 0
    while True:
        try:
            return fn()
        except _RETRYABLE_EXCEPTIONS as e:
            if attempt >= max_retries:
                logger.warning(
                    "[Retry] %s failed after %d attempt(s) (cap=%d, interval=%s): %s",
                    op_name, attempt + 1, max_retries, interval_seconds, e,
                )
                raise
            backoff = settings.HKJC_RETRY_BACKOFF_SECONDS * (2 ** attempt)
            logger.info(
                "[Retry] %s attempt %d/%d failed (%s: %s), sleeping %.1fs",
                op_name, attempt + 1, max_retries + 1,
                type(e).__name__, e, backoff,
            )
            time.sleep(backoff)
            attempt += 1


def _truncate_for_log(raw, limit: int = 2000) -> str:
    """Render a raw response as a truncated JSON string for logging."""
    try:
        return json.dumps(raw, default=str)[:limit]
    except (TypeError, ValueError):
        return str(raw)[:limit]


def _notify_error_with_details(
    tg: TGMessageClient | None, context: str, error: Exception
) -> None:
    """Send a TG error notification, including formatted ValidationError details."""
    if not tg:
        return
    details = None
    if isinstance(error, ValidationError):
        details = format_validation_errors(error)
    tg.notify_error(context, error, details=details)


def _extract_odds_details(foPools) -> list[dict]:
    """Extract all line odds from foPools for Telegram notification.

    Args:
        foPools: List of FoPool model instances

    Returns:
        List of dicts suitable for TGMessageClient.notify_fetch(odds_details=...)
    """
    details = []
    for pool in foPools:
        lines = []
        for line in pool.lines:
            combs = [
                {"str": c.str, "currentOdds": c.currentOdds}
                for c in line.combinations
            ]
            lines.append({
                "condition": line.condition,
                "main": line.main,
                "combinations": combs,
            })
        details.append({"oddsType": pool.oddsType, "lines": lines})
    return details


# HK timezone offset (+08:00)
HK_TZ = timezone(timedelta(hours=8))

# How long a match typically lasts (used for fulltime estimates)
MATCH_DURATION_MINUTES = 105  # 90 min + 15 min added time buffer


def parse_kickoff_time(kickoff_str: str) -> datetime:
    """Parse HKJC kickOffTime string into a timezone-aware datetime.

    The API returns times like '2026-03-01T20:00:00.000+08:00'.

    Args:
        kickoff_str: ISO-format kickoff time string from API

    Returns:
        timezone-aware datetime
    """
    return datetime.fromisoformat(kickoff_str)


def compute_trigger_time(
    kickoff: datetime, trigger_event: str, minutes: int | None = None
) -> datetime | None:
    """Compute absolute trigger time from a kickoff time and trigger event.

    Args:
        kickoff: Match kickoff datetime
        trigger_event: One of 'before_kickoff', 'at_kickoff', 'at_halftime',
                       'after_kickoff'
        minutes: Number of minutes (for before_kickoff / after_kickoff)

    Returns:
        Absolute datetime for the trigger, or None if invalid
    """
    if trigger_event == "before_kickoff":
        if minutes is None:
            return None
        return kickoff - timedelta(minutes=minutes)
    elif trigger_event == "at_kickoff":
        return kickoff
    elif trigger_event == "at_halftime":
        return kickoff + timedelta(minutes=45)
    elif trigger_event == "after_kickoff":
        if minutes is None:
            return None
        return kickoff + timedelta(minutes=minutes)
    else:
        logger.warning("Unknown trigger event: %s", trigger_event)
        return None


def compute_event_boundary(kickoff: datetime, event_name: str) -> datetime | None:
    """Compute absolute time for a named match event.

    Used for continuous mode start_event / end_event boundaries.

    Args:
        kickoff: Match kickoff datetime
        event_name: One of 'kickoff', 'halftime', 'fulltime'

    Returns:
        Absolute datetime, or None if unknown event
    """
    if event_name == "kickoff":
        return kickoff
    elif event_name == "halftime":
        return kickoff + timedelta(minutes=45)
    elif event_name == "fulltime":
        return kickoff + timedelta(minutes=MATCH_DURATION_MINUTES)
    else:
        logger.warning("Unknown event boundary: %s", event_name)
        return None


class MatchScheduler:
    """Rule-based match scheduler with discovery + fetch layers."""

    def __init__(
        self,
        client: HKJCGraphQLClient,
        db: MongoDBClient,
        settings: Settings,
        tg: TGMessageClient | None = None,
    ):
        self.client = client
        self.db = db
        self.settings = settings
        self.tg = tg
        self._scheduler = BackgroundScheduler()
        self._shutdown_event = threading.Event()
        # Track scheduled job IDs to avoid duplicates: set of
        # "matchId:oddsTypes:triggerTime"
        self._scheduled_keys: set[str] = set()

    # ========================================================================
    # Lifecycle
    # ========================================================================

    def start(self):
        """Start the scheduler with the discovery job loop."""
        self._scheduler.add_listener(
            self._on_job_event, EVENT_JOB_EXECUTED | EVENT_JOB_ERROR
        )

        # Reload persisted jobs from DB before starting
        self._reload_scheduled_jobs()

        # Schedule the recurring discovery job
        self._scheduler.add_job(
            self.run_discovery,
            trigger=IntervalTrigger(
                seconds=self.settings.DISCOVERY_INTERVAL_SECONDS
            ),
            id="discovery",
            name="Discovery Job",
            next_run_time=datetime.now(timezone.utc),  # Run immediately
            replace_existing=True,
        )

        self._scheduler.start()
        logger.info(
            "Scheduler started (discovery every %ds)",
            self.settings.DISCOVERY_INTERVAL_SECONDS,
        )

    def stop(self):
        """Graceful shutdown."""
        logger.info("Shutting down scheduler...")
        self._shutdown_event.set()
        self._scheduler.shutdown(wait=True)
        logger.info("Scheduler stopped")

    def wait(self):
        """Block until shutdown signal received (SIGINT/SIGTERM)."""
        self._shutdown_event.wait()

    def setup_signal_handlers(self):
        """Register SIGINT/SIGTERM handlers for graceful shutdown."""
        def _handler(signum, frame):
            sig_name = signal.Signals(signum).name
            logger.info("Received %s, initiating shutdown...", sig_name)
            self.stop()

        signal.signal(signal.SIGINT, _handler)
        signal.signal(signal.SIGTERM, _handler)

    def _on_job_event(self, event):
        """Handle APScheduler job events for logging."""
        if event.exception:
            logger.error("Job %s failed: %s", event.job_id, event.exception)

    def _reload_scheduled_jobs(self):
        """Reload persisted scheduled jobs from MongoDB on startup.

        Cleans up expired entries, then re-schedules future jobs into
        APScheduler and rebuilds the _scheduled_keys dedup set.
        """
        now = datetime.now(timezone.utc)

        # 1. Clean up expired entries
        expired = self.db.delete_expired_scheduled_jobs(now)
        if expired:
            logger.info("[Startup] Cleaned up %d expired scheduled jobs", expired)

        # 2. Load remaining future jobs
        jobs = self.db.get_all_scheduled_jobs()
        reloaded = 0

        for job_doc in jobs:
            dedup_key = job_doc["dedup_key"]
            self._scheduled_keys.add(dedup_key)

            if job_doc["job_type"] == "event":
                trigger_time = job_doc["trigger_time"]
                # Ensure timezone-aware (MongoDB may strip tzinfo)
                if trigger_time and trigger_time.tzinfo is None:
                    trigger_time = trigger_time.replace(tzinfo=timezone.utc)
                self._scheduler.add_job(
                    self.execute_fetch,
                    trigger=DateTrigger(run_date=trigger_time),
                    id=f"reload:{dedup_key}",
                    name=f"Reload fetch {job_doc['front_end_id']}",
                    replace_existing=True,
                    kwargs={
                        "match_id": job_doc["match_id"],
                        "front_end_id": job_doc["front_end_id"],
                        "odds_types": job_doc["odds_types"],
                        "dedup_key": dedup_key,
                        "interval_seconds": None,
                    },
                )
                reloaded += 1

            elif job_doc["job_type"] == "continuous":
                start_time = job_doc.get("start_time")
                end_time = job_doc["end_time"]
                interval = job_doc["interval_seconds"]
                # Ensure timezone-aware (MongoDB may strip tzinfo)
                if start_time and start_time.tzinfo is None:
                    start_time = start_time.replace(tzinfo=timezone.utc)
                if end_time and end_time.tzinfo is None:
                    end_time = end_time.replace(tzinfo=timezone.utc)
                # Respect original start boundary — don't start before kickoff
                if start_time:
                    effective_start = max(start_time, now)
                else:
                    effective_start = now
                # Skip if window has already ended
                if end_time and end_time <= now:
                    self.db.delete_scheduled_job(dedup_key)
                    self._scheduled_keys.discard(dedup_key)
                    continue
                self._scheduler.add_job(
                    self.execute_fetch,
                    trigger=IntervalTrigger(
                        seconds=interval,
                        start_date=effective_start,
                        end_date=end_time,
                    ),
                    id=f"reload:{dedup_key}",
                    name=f"Reload continuous {job_doc['front_end_id']}",
                    replace_existing=True,
                    kwargs={
                        "match_id": job_doc["match_id"],
                        "front_end_id": job_doc["front_end_id"],
                        "odds_types": job_doc["odds_types"],
                        "dedup_key": dedup_key,
                        "interval_seconds": interval,
                    },
                )
                reloaded += 1

        if reloaded:
            logger.info("[Startup] Reloaded %d scheduled jobs from DB", reloaded)

    # ========================================================================
    # Layer 1: Discovery
    # ========================================================================

    def run_discovery(self):
        """
        Discovery job: fetch match list, evaluate rules, schedule fetch jobs.

        Also refreshes tournament reference data.
        """
        logger.info("[Discovery] Running discovery cycle...")

        try:
            # 0. Clean up expired scheduled jobs
            now_cleanup = datetime.now(timezone.utc)
            expired = self.db.delete_expired_scheduled_jobs(now_cleanup)
            if expired:
                logger.info(
                    "[Discovery] Cleaned up %d expired scheduled jobs", expired
                )
                remaining_keys = {
                    j["dedup_key"] for j in self.db.get_all_scheduled_jobs()
                }
                self._scheduled_keys &= remaining_keys

            # 1. Refresh tournament data
            self._discover_tournaments()

            # 2. Fetch basic match list (no odds - lightweight)
            raw = call_with_retry(
                self.client.send_basic_match_list_request,
                op_name="discovery basic_match_list",
                settings=self.settings,
                interval_seconds=self.settings.DISCOVERY_INTERVAL_SECONDS,
            )
            try:
                matches = parse_matches_response(raw)
            except Exception:
                logger.exception(
                    "[Discovery] Failed to parse basic match list. raw=%s",
                    _truncate_for_log(raw),
                )
                raise
            logger.info("[Discovery] Found %d matches from HKJC", len(matches))

            # 3. Load enabled watch rules
            rules = self.db.get_active_watch_rules()
            record_discovery(
                self.db.db, self.tg, now_cleanup, self.settings.DISCOVERY_INTERVAL_SECONDS,
                len(rules), not raw["data"]["matches"] and not raw.get("errors"),
            )
            if not rules:
                logger.info("[Discovery] No active watch rules, skipping")
                return

            logger.info(
                "[Discovery] Evaluating %d active watch rules", len(rules)
            )

            # 4. Evaluate each rule against matches
            now = datetime.now(timezone.utc)
            jobs_scheduled = 0
            rule_details: list[dict] = []

            for rule in rules:
                matched = filter_matches_by_rule(matches, rule)
                if not matched:
                    continue

                logger.info(
                    "[Discovery] Rule '%s' matched %d matches",
                    rule.name,
                    len(matched),
                )

                jobs_before = jobs_scheduled
                for match in matched:
                    for obs in rule.observations:
                        jobs_scheduled += self._schedule_observation(
                            match, obs, now, rule
                        )
                jobs_for_rule = jobs_scheduled - jobs_before

                rule_details.append({
                    "name": rule.name,
                    "matched": len(matched),
                    "jobs": jobs_for_rule,
                })

            logger.info(
                "[Discovery] Cycle complete: %d new jobs scheduled",
                jobs_scheduled,
            )

            # Notify via Telegram (only when jobs were scheduled)
            if jobs_scheduled > 0 and self.tg:
                details = rule_details if self.settings.TG_DISCOVERY_INCLUDE_RULES else None
                self.tg.notify_discovery(
                    len(matches), len(rules), jobs_scheduled,
                    rule_details=details,
                )

        except Exception as e:
            logger.exception("[Discovery] Error during discovery cycle")
            _notify_error_with_details(self.tg, "Discovery cycle", e)

    def _discover_tournaments(self):
        """Fetch and upsert tournament list from API."""
        try:
            response = call_with_retry(
                self.client.send_tournament_list_request,
                op_name="tournament_list",
                settings=self.settings,
                interval_seconds=self.settings.DISCOVERY_INTERVAL_SECONDS,
            )
            tournaments = response.get("data", {}).get("tournamentList", [])
            if tournaments:
                result = self.db.upsert_tournaments(tournaments)
                if result["inserted"] > 0:
                    logger.info(
                        "[Discovery] Tournaments: %d new, %d updated",
                        result["inserted"],
                        result["updated"],
                    )
        except Exception:
            logger.exception("[Discovery] Failed to fetch tournament list")

    # ========================================================================
    # Layer 1 -> Layer 2: Schedule observations
    # ========================================================================

    def _schedule_observation(
        self, match: Match, obs: Observation, now: datetime, rule: WatchRule
    ) -> int:
        """Schedule fetch jobs for a (match, observation) pair.

        Returns number of new jobs scheduled.
        """
        try:
            kickoff = parse_kickoff_time(match.kickOffTime)
        except (ValueError, TypeError):
            logger.warning(
                "Cannot parse kickoff time for %s: %s",
                match.frontEndId,
                match.kickOffTime,
            )
            return 0

        odds_key = ",".join(sorted(obs.odds_types))
        scheduled = 0

        if obs.schedule.mode == "event":
            for trigger in obs.schedule.triggers:
                trigger_time = compute_trigger_time(
                    kickoff, trigger.event, trigger.minutes
                )
                if trigger_time is None:
                    continue

                # Skip if trigger time is in the past
                if trigger_time <= now:
                    continue

                # Dedup key
                dedup_key = (
                    f"{match.id}:{odds_key}:{trigger_time.isoformat()}"
                )
                if dedup_key in self._scheduled_keys:
                    continue

                job_id = (
                    f"fetch:{match.frontEndId}:{odds_key}:{trigger.event}"
                )
                self._scheduler.add_job(
                    self.execute_fetch,
                    trigger=DateTrigger(run_date=trigger_time),
                    id=job_id,
                    name=(
                        f"Fetch {odds_key} for {match.frontEndId}"
                        f" ({trigger.event})"
                    ),
                    replace_existing=True,
                    kwargs={
                        "match_id": match.id,
                        "front_end_id": match.frontEndId,
                        "odds_types": obs.odds_types,
                        "dedup_key": dedup_key,
                        "interval_seconds": None,
                    },
                )
                self._scheduled_keys.add(dedup_key)
                self.db.insert_scheduled_job({
                    "dedup_key": dedup_key,
                    "job_type": "event",
                    "match_id": match.id,
                    "front_end_id": match.frontEndId,
                    "odds_types": obs.odds_types,
                    "trigger_time": trigger_time,
                    "created_at": datetime.now(timezone.utc),
                    "rule_name": rule.name,
                    "home_team": match.homeTeam.name_en,
                    "away_team": match.awayTeam.name_en,
                })
                scheduled += 1

                logger.info(
                    "[Scheduler] Scheduled %s fetch for %s at %s (%s)",
                    odds_key,
                    match.frontEndId,
                    trigger_time.astimezone(HK_TZ).strftime(
                        "%Y-%m-%d %H:%M HKT"
                    ),
                    trigger.event,
                )

        elif obs.schedule.mode == "continuous":
            start_time = compute_event_boundary(
                kickoff, obs.schedule.start_event
            )
            end_time = compute_event_boundary(
                kickoff, obs.schedule.end_event
            )
            interval = obs.schedule.interval_seconds or 300

            if start_time is None or end_time is None:
                return 0

            # Adjust start if it's in the past (start now instead)
            effective_start = max(start_time, now)

            # Skip if the window has already ended
            if end_time <= now:
                return 0

            dedup_key = (
                f"{match.id}:{odds_key}:continuous"
                f":{start_time.isoformat()}"
            )
            if dedup_key in self._scheduled_keys:
                return 0

            job_id = f"fetch:{match.frontEndId}:{odds_key}:continuous"
            self._scheduler.add_job(
                self.execute_fetch,
                trigger=IntervalTrigger(
                    seconds=interval,
                    start_date=effective_start,
                    end_date=end_time,
                ),
                id=job_id,
                name=(
                    f"Fetch {odds_key} for {match.frontEndId}"
                    f" (continuous {interval}s)"
                ),
                replace_existing=True,
                kwargs={
                    "match_id": match.id,
                    "front_end_id": match.frontEndId,
                    "odds_types": obs.odds_types,
                    "dedup_key": dedup_key,
                    "interval_seconds": interval,
                },
            )
            self._scheduled_keys.add(dedup_key)
            self.db.insert_scheduled_job({
                "dedup_key": dedup_key,
                "job_type": "continuous",
                "match_id": match.id,
                "front_end_id": match.frontEndId,
                "odds_types": obs.odds_types,
                "interval_seconds": interval,
                "start_time": start_time,
                "end_time": end_time,
                "created_at": datetime.now(timezone.utc),
                "rule_name": rule.name,
                "home_team": match.homeTeam.name_en,
                "away_team": match.awayTeam.name_en,
            })
            scheduled += 1

            logger.info(
                "[Scheduler] Scheduled %s continuous for %s"
                " every %ds (%s to %s HKT)",
                odds_key,
                match.frontEndId,
                interval,
                effective_start.astimezone(HK_TZ).strftime("%Y-%m-%d %H:%M"),
                end_time.astimezone(HK_TZ).strftime("%H:%M"),
            )

        return scheduled

    # ========================================================================
    # Layer 2: Fetch execution
    # ========================================================================

    def execute_fetch(
        self,
        match_id: str,
        front_end_id: str,
        odds_types: list[str],
        dedup_key: str | None = None,
        interval_seconds: int | None = None,
    ):
        """Execute a fetch job: call API, parse, save to DB.

        Args:
            match_id: Internal match ID
            front_end_id: Display match ID (e.g., FB4342)
            odds_types: Odds type codes to fetch
            dedup_key: Optional dedup key for DB cleanup after execution
            interval_seconds: Polling interval (continuous jobs) used to
                compute the retry budget. None for event/one-shot jobs.
        """
        logger.info(
            "[Fetch] Fetching %s for %s (id=%s)",
            ",".join(odds_types),
            front_end_id,
            match_id,
        )

        raw = None
        try:
            raw = call_with_retry(
                lambda: self.client.send_detailed_match_list_request(
                    odds_types=odds_types,
                    match_id=match_id,  # HKJC rejects broad five-market queries.
                ),
                op_name=f"fetch {front_end_id}",
                settings=self.settings,
                interval_seconds=interval_seconds,
            )

            try:
                matches = parse_matches_response(raw)
            except Exception:
                logger.exception(
                    "[Fetch] Failed to parse response for %s. raw=%s",
                    front_end_id, _truncate_for_log(raw),
                )
                raise

            # Find our specific match
            target = None
            for m in matches:
                if m.id == match_id:
                    target = m
                    break

            if target is None:
                logger.warning(
                    "[Fetch] Match %s not found in API response"
                    " (%d matches returned)",
                    front_end_id,
                    len(matches),
                )
                return

            result = self.db.save_matches([target])
            logger.info(
                "[Fetch] Saved %s: %d match, %d odds snapshots",
                front_end_id,
                result["matches_upserted"],
                result["odds_snapshots"],
            )

            if self.tg and result["odds_snapshots"] > 0:
                odds_details = None
                if self.settings.TG_FETCH_INCLUDE_ODDS and target.foPools:
                    odds_details = _extract_odds_details(target.foPools)
                self.tg.notify_fetch(
                    front_end_id=front_end_id,
                    home=target.homeTeam.name_en,
                    away=target.awayTeam.name_en,
                    odds_types=odds_types,
                    odds_snapshots=result["odds_snapshots"],
                    odds_details=odds_details,
                )

        except Exception as e:
            logger.exception("[Fetch] Error fetching %s", front_end_id)
            _notify_error_with_details(self.tg, f"Fetch {front_end_id}", e)

        # Clean up persistent schedule entry
        if dedup_key:
            self._cleanup_scheduled_job(dedup_key)

    def _cleanup_scheduled_job(self, dedup_key: str) -> None:
        """Remove a scheduled job from DB after execution.

        Event jobs are always deleted (they fire once).
        Continuous jobs are only deleted when their window has ended.
        """
        try:
            job_doc = self.db.scheduled_jobs.find_one({"dedup_key": dedup_key})
            if not job_doc:
                return

            if job_doc["job_type"] == "event":
                self.db.delete_scheduled_job(dedup_key)
                self._scheduled_keys.discard(dedup_key)
            elif job_doc["job_type"] == "continuous":
                end_time = job_doc.get("end_time")
                if end_time:
                    # Ensure timezone-aware comparison (MongoDB may strip tzinfo)
                    if end_time.tzinfo is None:
                        end_time = end_time.replace(tzinfo=timezone.utc)
                if end_time and end_time <= datetime.now(timezone.utc):
                    self.db.delete_scheduled_job(dedup_key)
                    self._scheduled_keys.discard(dedup_key)
        except Exception:
            logger.exception("[Scheduler] Error cleaning up scheduled job %s", dedup_key)

    # ========================================================================
    # One-shot mode
    # ========================================================================

    def run_once(self):
        """Single discovery + fetch cycle, then exit.

        Discovers matches, evaluates rules, fetches matching odds immediately,
        saves to DB.
        """
        logger.info("[Once] Running single fetch cycle...")

        try:
            # Refresh tournaments
            self._discover_tournaments()

            # Fetch all matches (no odds - lightweight)
            raw = call_with_retry(
                self.client.send_basic_match_list_request,
                op_name="run_once basic_match_list",
                settings=self.settings,
                interval_seconds=None,
            )
            try:
                matches = parse_matches_response(raw)
            except Exception:
                logger.exception(
                    "[Once] Failed to parse basic match list. raw=%s",
                    _truncate_for_log(raw),
                )
                raise
            logger.info("[Once] Found %d matches from HKJC", len(matches))

            # Load rules
            rules = self.db.get_active_watch_rules()
            if not rules:
                logger.info("[Once] No active watch rules")
                return

            # Collect all needed odds types and matched match IDs
            all_odds_types: set[str] = set()
            matched_match_ids: set[str] = set()

            for rule in rules:
                matched = filter_matches_by_rule(matches, rule)
                if matched:
                    logger.info(
                        "[Once] Rule '%s' matched %d matches",
                        rule.name,
                        len(matched),
                    )
                    for m in matched:
                        matched_match_ids.add(m.id)
                    for obs in rule.observations:
                        all_odds_types.update(obs.odds_types)

            if not matched_match_ids:
                logger.info("[Once] No matches matched any rules")
                return

            logger.info(
                "[Once] Fetching odds [%s] for %d matched matches...",
                ",".join(sorted(all_odds_types)),
                len(matched_match_ids),
            )

            # Fetch with odds
            raw = call_with_retry(
                lambda: self.client.fetch_matches_for_odds(
                    odds_types=list(all_odds_types),
                    with_preflight=True,
                ),
                op_name="run_once fetch_matches_for_odds",
                settings=self.settings,
                interval_seconds=None,
            )
            try:
                all_matches = parse_matches_response(raw)
            except Exception:
                logger.exception(
                    "[Once] Failed to parse detailed match list. raw=%s",
                    _truncate_for_log(raw),
                )
                raise

            # Filter to matched matches only
            target_matches = [
                m for m in all_matches if m.id in matched_match_ids
            ]

            # Save
            result = self.db.save_matches(target_matches)
            logger.info(
                "[Once] Complete: saved %d matches, %d odds snapshots",
                result["matches_upserted"],
                result["odds_snapshots"],
            )

        except Exception:
            logger.exception("[Once] Error during single fetch cycle")
