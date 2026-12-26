"""Message format, free of any UI so it can be tested on its own."""
from __future__ import annotations

import re
from datetime import datetime, time

PREFIX = "claude_"
DEFAULT_ANSWERS = ["OK"]
MAX_ANSWERS = 4
#: input_text helpers hold at most 255 characters
MAX_REPLY = 255
_ANSWERS = re.compile(r"\s*\[\[([^\[\]]+)\]\]\s*$")


def parse(message: str) -> tuple[str, list[str]]:
    """Split "Text [[Ja|Nein]]" into the text and its answer buttons."""
    match = _ANSWERS.search(message or "")
    if not match:
        return (message or "").strip(), list(DEFAULT_ANSWERS)
    answers = [part.strip() for part in match.group(1).split("|") if part.strip()][:MAX_ANSWERS]
    return message[: match.start()].strip(), answers or list(DEFAULT_ANSWERS)


def reply(message_id: str, answer: str, moment: datetime) -> str:
    """Value stored in the reply helper: "<id>|<answer>|<ISO time>"."""
    stamp = moment.isoformat(timespec="seconds")
    room = MAX_REPLY - len(stamp) - 2
    message_id = message_id.replace("|", "_")[: room // 2]
    return f"{message_id}|{answer.replace('|', '/')[: room - len(message_id)]}|{stamp}"


def is_quiet(now: time, start_hour: int, end_hour: int) -> bool:
    """True inside the quiet hours; they may span midnight. Equal hours switch them off."""
    if start_hour == end_hour:
        return False
    if start_hour < end_hour:
        return start_hour <= now.hour < end_hour
    return now.hour >= start_hour or now.hour < end_hour
