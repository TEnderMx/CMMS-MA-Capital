from __future__ import annotations

from datetime import date, datetime


def parse_date(value: str) -> date | None:
    if not value:
        return None
    try:
        return datetime.strptime(value[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def days_open(value: str) -> int:
    d = parse_date(value)
    if not d:
        return 0
    return max(0, (date.today() - d).days)


def pm_status(value: str) -> tuple[str, str]:
    d = parse_date(value)
    if not d:
        return ("Not Scheduled", "na")
    delta = (d - date.today()).days
    if delta < 0:
        return ("OVERDUE", "crit")
    if delta <= 30:
        return ("Due Soon", "high")
    return ("OK", "ok")
