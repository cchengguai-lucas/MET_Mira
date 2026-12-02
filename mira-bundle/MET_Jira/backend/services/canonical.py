from __future__ import annotations

import re
from datetime import datetime, timezone

_ESCAPE = re.compile(r'["\\\x00-\x1f]')


def utc_text(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _escape(match: re.Match[str]) -> str:
    char = match.group()
    return "\\" + char if char in {'"', "\\"} else f"\\u{ord(char):04x}"


def _encode(value: object) -> str:
    if value is None:
        return "null"
    if type(value) is bool:
        return "true" if value else "false"
    if type(value) is int and abs(value) <= 9_007_199_254_740_991:
        return str(value)
    if type(value) is str:
        return '"' + _ESCAPE.sub(_escape, value) + '"'
    if type(value) is list:
        return "[" + ",".join(map(_encode, value)) + "]"
    if type(value) is dict and all(type(key) is str for key in value):
        return "{" + ",".join(_encode(k) + ":" + _encode(value[k]) for k in sorted(value)) + "}"
    raise ValueError("Value cannot be encoded as mira-cjson-v1")


def cjson(value: object) -> bytes:
    return _encode(value).encode("utf-8")
