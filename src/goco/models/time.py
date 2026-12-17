import re
from dataclasses import dataclass
from datetime import datetime, timezone
from zoneinfo import ZoneInfo


def utcnow():
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class MonthWindow:
    month: str
    start_epoch: int
    end_epoch: int


def parse_month(value: str, tz: str = "Europe/Berlin") -> MonthWindow:
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}", value):
        raise ValueError("month: expected YYYY-MM")
    year, month = map(int, value.split("-"))
    start = datetime(year, month, 1, tzinfo=ZoneInfo(tz))
    end = datetime(year + (month == 12), month % 12 + 1, 1, tzinfo=ZoneInfo(tz))
    return MonthWindow(value, int(start.timestamp()), int(end.timestamp()))


def today_in(tz: str = "Europe/Berlin"):
    """Today's calendar date in the configured time zone."""
    return datetime.now(ZoneInfo(tz)).date()


def recent_closed_months(today, count: int = 12) -> list[str]:
    """The last completed calendar months before today, newest first (YYYY-MM)."""
    year, month = today.year, today.month
    months = []
    for _ in range(count):
        year, month = (year - 1, 12) if month == 1 else (year, month - 1)
        months.append(f"{year:04d}-{month:02d}")
    return months
