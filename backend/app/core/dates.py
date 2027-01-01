from datetime import date, datetime, timezone
from typing import Optional
import zoneinfo


def resolve_user_timezone(tz_name: Optional[str]) -> zoneinfo.ZoneInfo:
    """IANA timezone for a user or family; Asia/Kolkata if missing or invalid."""
    if not tz_name:
        return zoneinfo.ZoneInfo("Asia/Kolkata")
    try:
        return zoneinfo.ZoneInfo(tz_name)
    except Exception:
        return zoneinfo.ZoneInfo("Asia/Kolkata")


def utc_now() -> datetime:
    """Current UTC timestamp (isolated here for timezone boundary tests)."""
    return datetime.now(timezone.utc)


def local_today(tz_name: Optional[str], now_utc: Optional[datetime] = None) -> date:
    """Today's calendar date in the user's or family's timezone."""
    now = now_utc or utc_now()
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return now.astimezone(resolve_user_timezone(tz_name)).date()
