from __future__ import annotations

import base64
import hashlib
import hmac
import json
from typing import Any

from ..config import get_settings
from .canonical import cjson


def _signature(purpose: str, content: bytes) -> bytes:
    return hmac.digest(
        get_settings().secret.encode(), purpose.encode() + b"\0" + content, hashlib.sha256
    )


def seal(purpose: str, claims: dict[str, Any]) -> str:
    content = cjson(claims)
    return base64.urlsafe_b64encode(_signature(purpose, content) + content).decode().rstrip("=")


def unseal(purpose: str, token: str, *, limit: int = 2048) -> dict[str, Any]:
    if not 0 < len(token) <= limit:
        raise ValueError("Invalid delivery token")
    try:
        data = base64.b64decode(token + "=" * (-len(token) % 4), altchars=b"-_", validate=True)
        signature, content = data[:32], data[32:]
        if not hmac.compare_digest(signature, _signature(purpose, content)):
            raise ValueError("Invalid delivery token")
        value = json.loads(content)
    except (ValueError, UnicodeError) as error:
        raise ValueError("Invalid delivery token") from error
    if not isinstance(value, dict):
        raise ValueError("Invalid delivery token")
    return value
