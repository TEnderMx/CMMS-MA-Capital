from __future__ import annotations

import json
import os
from pathlib import Path


def load_tab_visibility(path: Path, tab_names: list[str]) -> dict[str, bool]:
    visibility = {name: True for name in tab_names}
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return visibility
    if isinstance(saved, dict):
        for name in tab_names:
            if isinstance(saved.get(name), bool):
                visibility[name] = saved[name]
    return visibility


def save_tab_visibility(path: Path, visibility: dict[str, bool]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_name(f".{path.name}.tmp")
    try:
        temporary_path.write_text(
            json.dumps(visibility, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        if os.name != "nt":
            temporary_path.chmod(0o600)
        temporary_path.replace(path)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()
