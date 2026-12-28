"""Persist discovery streak and atomically reserve daily Telegram warnings."""
import logging
from datetime import datetime, timedelta

from pymongo.database import Database

from hkjc_scrapper.tg_msg_client import TGMessageClient

logger = logging.getLogger(__name__)
_KEY = {"_id": "empty_match_feed"}
_DAY = timedelta(days=1)


def record_discovery(db: Database, tg: TGMessageClient | None, now: datetime,
                     interval: int, active_rules: int, empty_feed: bool) -> None:
    try:
        state = db["discovery_health"]
        if not active_rules or not empty_feed:
            state.update_one(_KEY, {"$unset": {"since": "", "last": ""}})
            return

        # Allow scheduler jitter, but never count a long outage as empty cycles.
        cutoff = now - timedelta(seconds=1.5 * interval)
        state.update_one(_KEY, [{"$set": {
            "since": {"$cond": [
                {"$gte": [{"$ifNull": ["$last", cutoff - _DAY]}, cutoff]},
                "$since", now,
            ]},
            "last": now,
        }}], upsert=True)
        if not tg or not tg.enabled:
            return

        # Claim before sending so concurrent workers cannot double-notify.
        claim = state.update_one({
            **_KEY,
            "since": {"$lte": now - _DAY},
            "$or": [{"warned": {"$exists": False}}, {"warned": {"$lte": now - _DAY}}],
        }, {"$set": {"warned": now}})
        if claim.modified_count:
            tg.notify_custom(
                "⚠️ <b>HKJC discovery warning</b>\n"
                "HKJC returned zero matches across all competitions for at least 24 hours.\n"
                f"Active watch rules: {active_rules}. Check the match feed."
            )
    except Exception:
        # Monitoring must never block normal odds scheduling.
        logger.exception("Failed to record discovery health or send warning")
