---
title: macOS menu bar launcher for local-file-viewer
date: 2026-04-29
status: approved
type: feature-spec
---

# macOS menu bar launcher for local-file-viewer

## Goal

Eliminate the terminal-based workflow of starting `python3 server.py --root <path> --port <n>` for each project. Provide a macOS menu bar app that lists bookmarked project folders and lets the user start/stop a dedicated `server.py` instance per bookmark on its own port — with one click. Multiple bookmarks can run simultaneously.

## Why a separate repo

The launcher is a distinct product:
- It targets macOS; the viewer itself runs in any browser.
- It depends on `rumps` (macOS menu bar API); the viewer has no Python deps beyond stdlib.
- It can ship and version independently.
- It references the viewer only loosely: through the path of `server.py` and a shared config file.

Repo: `local-file-viewer-mac` at `/Users/karelsimek/Documents/_app-projects/local-file-viewer-mac`.

## Architecture

Three pieces:

### 1. Launcher process (`launcher.py`)
Long-running Python process built on `rumps`. Holds in-memory state and renders the menu bar UI.

**State:**
```
servers: dict[str, ServerHandle]   # keyed by bookmark name
bookmarks: list[Bookmark]          # loaded from ~/.local-file-viewer/bookmarks.json
```

`ServerHandle` carries: `process` (subprocess.Popen), `port`, `started_at`.

**Lifecycle:**
- On launch: read bookmarks, build menu, start nothing.
- On bookmark click (server stopped): spawn `server.py` as subprocess on the bookmark's port; wait up to 2s for the port to LISTEN; on success open `http://localhost:<port>/_browser.html` in the default browser; on failure mark item with ⚠ and tooltip "Port obsazen / Spuštění selhalo".
- On bookmark click (server running): open the URL in browser (no second start).
- On submenu "Stop": SIGTERM the process, wait up to 3s, SIGKILL if still alive, remove handle.
- On "Stop all": Stop every running handle in parallel.
- On "Quit": Stop all, then exit.

**Health check timer:** every 5 seconds, for each `ServerHandle`, call `process.poll()`. If non-None (process died), update menu badge to ⚠ and keep handle in a `crashed` state. User clicks ⚠ item → relaunch attempt.

**Status badge in menu bar title:** title is `lfv N/M` where N = running count, M = total bookmarks. Updates on any state change.

### 2. Bookmark config (`~/.local-file-viewer/bookmarks.json`)
Shared by web viewer and launcher. Migrated from `local-file-viewer/bookmarks.json` (web viewer falls back to repo path if user-config is missing — preserves backward compat).

Schema (extended with `port`):
```json
[
  { "name": "AI Hub",         "path": "/Users/karelsimek/Documents/_app-projects/_hyw_ai-hub-project", "port": 8765 },
  { "name": "Tipmaster2",     "path": "/Users/.../2026-04 Tipmaster2",                                  "port": 8766 },
  { "name": "FEOS Apps 2026", "path": "/Users/.../2026-feos-apps",                                      "port": 8767 }
]
```

`port` is required for each entry. Conflicts (two bookmarks with same port) are flagged at load time → both items get ⚠ + tooltip; neither will start until JSON is fixed.

### 3. `.app` bundle (built via `py2app`)
Distribution format: `local-file-viewer-mac.app` in `/Applications/`. Built from `launcher.py` + `setup.py` once; afterwards launched from Spotlight or Login Items. Hides Dock icon (`LSUIElement = True` in `Info.plist`) so the app exists only as a menu bar item.

## Menu structure

```
[lfv 0/3]                                ← menu bar title (updates with state)
  │
  ├─ AI Hub          :8765  ●            ← primary click = open in browser
  │   ├─ Open in browser                  (submenu)
  │   ├─ Stop
  │   └─ Reveal folder in Finder
  ├─ Tipmaster2      :8766  ○            ← primary click = start + open
  │   ├─ Start & open
  │   └─ Reveal folder in Finder
  ├─ FEOS Apps 2026  :8767  ○
  ├─ ─────────────────────────
  ├─ Stop all
  ├─ ─────────────────────────
  ├─ Reload bookmarks                     (re-read JSON, update menu)
  ├─ Edit bookmarks…                      (open JSON in default editor via `open -t`)
  └─ Quit
```

**Status indicators:** `●` running, `○` stopped, `⚠` crashed/failed. Rendered as the trailing character in each item's title.

## Data flow

```
User clicks "AI Hub" (stopped)
  → launcher reads bookmark { name, path, port }
  → spawn: subprocess.Popen([python3, <viewer-repo>/server.py, --root <path>, --port <port>],
                            stdout=DEVNULL, stderr=PIPE)
  → poll port via socket.connect(('127.0.0.1', port)) up to 2s
  → on connect: webbrowser.open(f"http://localhost:{port}/_browser.html")
              update menu: AI Hub ● + add Stop submenu
  → on timeout: kill process, set ⚠ badge, capture stderr for tooltip
```

```
Health timer (every 5s)
  → for each handle: if process.poll() is not None
    → set state to "crashed"
    → update menu to ⚠
    → keep stderr tail in tooltip
```

## Configuration

| Item | Source |
|---|---|
| Bookmarks | `~/.local-file-viewer/bookmarks.json` |
| Path to `server.py` | `~/.local-file-viewer/config.json` → `viewer_path` (default: `/Users/karelsimek/Documents/_app-projects/local-file-viewer/server.py`) |
| Python interpreter | `~/.local-file-viewer/config.json` → `python_path` (default: `python3` from PATH) |

`config.json` is created on first launch with defaults if missing.

## Migration of bookmarks.json

One-time migration on first launcher start:
1. If `~/.local-file-viewer/bookmarks.json` exists → use it.
2. Else if `<viewer-repo>/bookmarks.json` exists → copy to `~/.local-file-viewer/bookmarks.json`, leave the original in place (don't delete — web viewer still reads it as fallback).
3. Else → write empty array `[]`.

`server.py` in the web viewer is also updated (separate PR in viewer repo) to read user-config first, fall back to repo path. This is a small change (~10 lines) but lives in the viewer repo, not here.

## Pre-condition for first run

Before first launch of the launcher, any manually-running `server.py` instances on the target ports must be stopped. (Decision: launcher does not adopt external processes — keeps its logic simple.) README documents:

```bash
pkill -f "local-file-viewer/server.py"
```

## Build & distribution

Phase 2 = `.app` bundle from day 1 (user is committed to using this).

**Build pipeline (`build.sh`):**
```
pip install rumps py2app
python setup.py py2app
# output: dist/local-file-viewer-mac.app
```

**`setup.py` highlights:**
- `OPTIONS = { 'argv_emulation': False, 'plist': { 'LSUIElement': True, 'CFBundleName': 'lfv', 'CFBundleIdentifier': 'cz.simek.lfv' } }`
- Icon: `assets/icon.icns` (placeholder ok for v1, can polish later).

**Install:**
```
cp -r dist/local-file-viewer-mac.app /Applications/
open /Applications/local-file-viewer-mac.app
```

**Autostart:** user manually adds to System Settings → General → Login Items. Not automated by the build.

## Error handling

| Failure | Behavior |
|---|---|
| `bookmarks.json` malformed JSON | Menu shows single item "⚠ bookmarks.json broken — Edit"; clicking opens file in editor. |
| Two bookmarks share a port | Both items get ⚠ + tooltip "Port :XXXX duplicate". Start blocked until fixed. |
| Bookmark `path` doesn't exist on disk | ⚠ + tooltip "Folder missing"; Start blocked. |
| Port already in use by external process | Spawn returns, port-LISTEN check fails fast; ⚠ + tooltip "Port obsazen". |
| `server.py` exits within 2s of start | Treat as crash; ⚠ + tooltip with stderr tail (~200 chars). |
| `server.py` path in `config.json` is wrong | ⚠ on every item + persistent tooltip "Viewer path missing"; Start blocked. |
| Health timer detects crash | Item → ⚠; user clicks to relaunch. |

## Files in this repo

| File | Purpose |
|---|---|
| `launcher.py` | Main app code (rumps menu, server lifecycle, health timer) |
| `config.py` | Load/write `~/.local-file-viewer/{bookmarks,config}.json` |
| `server_handle.py` | `ServerHandle` class: spawn, poll, kill, port check |
| `setup.py` | py2app build config |
| `build.sh` | One-shot build script |
| `requirements.txt` | `rumps`, `py2app` |
| `assets/icon.icns` | App icon (placeholder for v1) |
| `README.md` | Install + usage |
| `docs/superpowers/specs/2026-04-29-menu-bar-launcher-design.md` | This document |

## Acceptance criteria

1. Running `python3 launcher.py` starts a menu bar app with title `lfv 0/3` (assuming 3 bookmarks).
2. Clicking a stopped bookmark starts its `server.py` on the configured port and opens the browser at `http://localhost:<port>/_browser.html` within ~2s.
3. Title updates to `lfv 1/3` after first server starts.
4. Clicking a running bookmark only opens the browser (no double-start).
5. Bookmark submenu has "Open in browser", "Stop", "Reveal folder in Finder".
6. Stop terminates the process within ~3s; menu updates immediately.
7. Killing a server externally (`kill <pid>`) is detected within 5s; item shows ⚠.
8. "Stop all" stops every running server.
9. "Quit" stops all servers, then exits.
10. `pip install rumps py2app && python setup.py py2app` produces `dist/local-file-viewer-mac.app`.
11. Launching the `.app` from `/Applications/` works identically to running `python3 launcher.py`, with no Dock icon.
12. Web viewer in the other repo reads `~/.local-file-viewer/bookmarks.json` first, falls back to repo file (separate change in viewer repo).

## Out of scope (vědomě NEdělám)

- Auto-start of any server at launcher boot.
- Auto-restart of crashed servers.
- Editing bookmarks via UI — JSON only.
- Adopting externally-started `server.py` processes.
- Notifications / toasts about state changes (status visible in menu).
- Linux / Windows support.
- Multi-user installations.
- Code signing / notarization (local use only for now).
