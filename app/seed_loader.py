import json
import re
from pathlib import Path
from typing import Any

CONSTANTS = (
    "DEVICE_DATA",
    "EVENT_DATA",
    "VENDOR_DATA",
    "SUPPLIER_DATA",
    "PARTS_HISTORY_DATA",
    "GAHAR_DATA",
)


def _extract_array(text: str, name: str) -> list[dict[str, Any]]:
    marker = re.search(fr"const\s+{re.escape(name)}\s*=\s*\[", text)
    if not marker:
        return []
    start = marker.end() - 1
    depth = 0
    in_string = False
    escape = False
    for idx in range(start, len(text)):
        ch = text[idx]
        if in_string:
            if escape:
                escape = False
                continue
            if ch == "\\":
                escape = True
                continue
            if ch == "\"":
                in_string = False
            continue
        if ch == "\"":
            in_string = True
            continue
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth == 0:
                return json.loads(text[start : idx + 1])
    return []


def load_seed_data(html_path: Path) -> dict[str, list[dict[str, Any]]]:
    text = html_path.read_text(encoding="utf-8")
    return {name: _extract_array(text, name) for name in CONSTANTS}
