"""Load and persist launcher configuration.

Two files in ~/.local-file-viewer/:
  - bookmarks.json: list of {name, path, port}
  - config.json:    {viewer_path, python_path}

Migrates bookmarks.json from the viewer repo on first run if user-local copy is missing.
Auto-assigns ports starting at 18765 when migrating entries that don't carry one.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass, asdict, field
from pathlib import Path
from typing import Optional

CONFIG_DIR = Path.home() / ".local-file-viewer"
BOOKMARKS_PATH = CONFIG_DIR / "bookmarks.json"
CONFIG_PATH = CONFIG_DIR / "config.json"

DEFAULT_VIEWER_PATH = "/Users/karelsimek/Documents/_app-projects/local-file-viewer/server.py"
DEFAULT_PYTHON_PATH = "python3"
DEFAULT_BASE_PORT = 18765

LEGACY_BOOKMARKS_PATH = Path(DEFAULT_VIEWER_PATH).parent / "bookmarks.json"


@dataclass
class Bookmark:
    name: str
    path: str
    port: int


@dataclass
class LauncherConfig:
    viewer_path: str = DEFAULT_VIEWER_PATH
    python_path: str = DEFAULT_PYTHON_PATH


@dataclass
class LoadResult:
    bookmarks: list[Bookmark]
    config: LauncherConfig
    bookmarks_error: Optional[str] = None
    duplicate_ports: set[int] = field(default_factory=set)


def ensure_config_dir() -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)


def _migrate_bookmarks() -> None:
    """Copy legacy bookmarks.json from the viewer repo if user-local copy missing.

    Adds `port` field (auto-assigned from DEFAULT_BASE_PORT) when entries lack it.
    Leaves the legacy file in place so the web viewer keeps working as before.
    """
    if BOOKMARKS_PATH.exists():
        return
    ensure_config_dir()
    if LEGACY_BOOKMARKS_PATH.exists():
        try:
            raw = json.loads(LEGACY_BOOKMARKS_PATH.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            BOOKMARKS_PATH.write_text("[]", encoding="utf-8")
            return
        if isinstance(raw, list):
            used: set[int] = set()
            for entry in raw:
                if isinstance(entry, dict) and "port" in entry:
                    try:
                        used.add(int(entry["port"]))
                    except (TypeError, ValueError):
                        pass
            next_port = DEFAULT_BASE_PORT
            for entry in raw:
                if not isinstance(entry, dict):
                    continue
                if "port" not in entry:
                    while next_port in used:
                        next_port += 1
                    entry["port"] = next_port
                    used.add(next_port)
                    next_port += 1
            BOOKMARKS_PATH.write_text(
                json.dumps(raw, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            return
    BOOKMARKS_PATH.write_text("[]", encoding="utf-8")


def _load_bookmarks() -> tuple[list[Bookmark], Optional[str], set[int]]:
    try:
        raw = json.loads(BOOKMARKS_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        return [], f"bookmarks.json: {e}", set()
    except OSError as e:
        return [], f"bookmarks.json: {e}", set()
    if not isinstance(raw, list):
        return [], "bookmarks.json: top-level must be a list", set()

    bookmarks: list[Bookmark] = []
    seen_ports: dict[int, int] = {}
    duplicates: set[int] = set()
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        name = entry.get("name")
        path = entry.get("path")
        port = entry.get("port")
        if not isinstance(name, str) or not isinstance(path, str):
            continue
        try:
            port_int = int(port)
        except (TypeError, ValueError):
            continue
        bookmarks.append(Bookmark(name=name, path=path, port=port_int))
        seen_ports[port_int] = seen_ports.get(port_int, 0) + 1

    for port, count in seen_ports.items():
        if count > 1:
            duplicates.add(port)

    return bookmarks, None, duplicates


def _load_config() -> LauncherConfig:
    if not CONFIG_PATH.exists():
        ensure_config_dir()
        cfg = LauncherConfig()
        CONFIG_PATH.write_text(
            json.dumps(asdict(cfg), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return cfg
    try:
        raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return LauncherConfig()
    if not isinstance(raw, dict):
        return LauncherConfig()
    return LauncherConfig(
        viewer_path=str(raw.get("viewer_path") or DEFAULT_VIEWER_PATH),
        python_path=str(raw.get("python_path") or DEFAULT_PYTHON_PATH),
    )


def load() -> LoadResult:
    """One-stop load: migrate if needed, then read bookmarks + config."""
    _migrate_bookmarks()
    bookmarks, err, dup = _load_bookmarks()
    cfg = _load_config()
    return LoadResult(bookmarks=bookmarks, config=cfg, bookmarks_error=err, duplicate_ports=dup)


def open_bookmarks_in_editor() -> None:
    ensure_config_dir()
    if not BOOKMARKS_PATH.exists():
        BOOKMARKS_PATH.write_text("[]", encoding="utf-8")
    subprocess.run(["open", "-t", str(BOOKMARKS_PATH)], check=False)
