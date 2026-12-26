"""German date texts, independent of the locales installed on the system."""
from __future__ import annotations

from datetime import datetime

WEEKDAYS = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
MONTHS = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August",
          "September", "Oktober", "November", "Dezember"]


def long_date(moment: datetime, year: bool = False) -> str:
    text = f"{WEEKDAYS[moment.weekday()]}, {moment.day}. {MONTHS[moment.month - 1]}"
    return f"{text} {moment.year}" if year else text


def short_date(moment: datetime) -> str:
    return f"{WEEKDAYS[moment.weekday()][:2]}, {moment.day}. {MONTHS[moment.month - 1][:3]}"


def ago(moment: datetime, now: datetime | None = None) -> str:
    """Compact age such as 'jetzt', '5 Min.' or '3 Std.'; older entries show the date."""
    seconds = max(0, int(((now or datetime.now()) - moment).total_seconds()))
    if seconds < 60:
        return "jetzt"
    if seconds < 3600:
        return f"{seconds // 60} Min."
    if seconds < 86400:
        return f"{seconds // 3600} Std."
    return f"{moment.day}.{moment.month}. {moment:%H:%M}"
