# -*- coding: utf-8 -*-

"""
优化工具调用输入/结果显示
"""

import json
import re
from typing import Any


def _to_display_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    if isinstance(value, dict):
        try:
            return json.dumps(value, ensure_ascii=False, indent=2, default=str)
        except Exception:
            return str(value)
    if isinstance(value, (list, tuple, set)):
        parts = [_to_display_text(item) for item in value]
        return "\n".join(parts)
    return str(value)


def _maybe_pretty_json(text: str) -> str:
    if not isinstance(text, str):
        return _to_display_text(text)
    stripped = text.strip()
    if not stripped:
        return ""
    if not (
        (stripped.startswith("{") and stripped.endswith("}"))
        or (stripped.startswith("[") and stripped.endswith("]"))
    ):
        return text
    try:
        parsed = json.loads(stripped)
    except Exception:
        return text
    try:
        return json.dumps(parsed, ensure_ascii=False, indent=2, default=str)
    except Exception:
        return str(parsed)


def format_tool_payload(kind: str, name: str, value: Any) -> str:
    """Render tool data as literal text, including payloads containing Markdown fences."""
    payload = _maybe_pretty_json(_to_display_text(value))
    longest = max((len(run) for run in re.findall(r"`+", payload)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}{kind} name={json.dumps(name, ensure_ascii=False)}\n{payload}\n{fence}"


def close_pending_tool_panels(history: list[dict[str, Any]], label: str) -> None:
    """Close unfinished panels in the current turn, including on UI cancellation."""
    for index in range(len(history) - 1, -1, -1):
        message = history[index]
        if message["role"] == "user":
            break
        metadata = message.get("metadata") or {}
        if metadata.get("status") == "pending":
            history[index] = {
                **message,
                "metadata": {**metadata, "status": "done", "log": label},
            }
