# lfv-reset and 18765 default port — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a `bin/lfv-reset` script that frees launcher ports (with a prompt before killing foreign processes) and shift the default auto-assigned port range from 8765 to 18765 to reduce collisions.

**Architecture:** Three independent changes — (1) one-line constant change in `config.py`, (2) a new standalone Python script in `bin/lfv-reset` (no imports from the launcher, reads `~/.local-file-viewer/bookmarks.json` directly, uses stdlib + `lsof`/`ps`/`kill`), (3) README updates and a manual `~/.zshrc` install step. The repo has no test framework — verification is via the manual smoke tests defined in the spec.

**Tech Stack:** Python 3.9+ stdlib (`json`, `argparse`, `subprocess`, `signal`, `pathlib`, `time`), system `lsof` / `ps` / `kill`.

**Spec:** `docs/superpowers/specs/2026-05-10-lfv-reset-and-port-defaults-design.md`

---

## File Structure

| File | Status | Responsibility |
|---|---|---|
| `config.py` | modify line 25 | Bump `DEFAULT_BASE_PORT` and update module docstring |
| `bin/lfv-reset` | create | Standalone CLI: read bookmarks, list/classify/kill processes on those ports |
| `README.md` | modify | Update port examples, add `lfv-reset` install + usage section |

`bin/lfv-reset` is intentionally one file. It's small (~120 lines), single responsibility, and standalone (no imports from `config.py` so it works even if the launcher install is broken). Splitting it into modules would add ceremony with no payoff.

---

## Task 1: Bump DEFAULT_BASE_PORT to 18765

**Files:**
- Modify: `config.py:8` (docstring), `config.py:25` (constant)

- [ ] **Step 1: Update the constant**

In `config.py`, change line 25:

```python
DEFAULT_BASE_PORT = 18765
```

(Was: `DEFAULT_BASE_PORT = 8765`)

- [ ] **Step 2: Update the module docstring**

In `config.py`, change line 8 from:

```
Auto-assigns ports starting at 8765 when migrating entries that don't carry one.
```

to:

```
Auto-assigns ports starting at 18765 when migrating entries that don't carry one.
```

- [ ] **Step 3: Smoke-test the migration path**

The migration only fires when `~/.local-file-viewer/bookmarks.json` does NOT exist. Verify in a temp dir without touching the user's real config:

```bash
cd /Users/karelsimek/Documents/_app-projects/local-file-viewer-mac
python3 -c "
import sys, tempfile, json, os
from pathlib import Path
tmp = Path(tempfile.mkdtemp())
os.environ['HOME'] = str(tmp)
# Force re-import with patched HOME
import importlib, config
importlib.reload(config)
# Pretend the legacy file exists with one no-port entry
legacy = Path(config.DEFAULT_VIEWER_PATH).parent / 'bookmarks.json'
print('legacy exists:', legacy.exists())
print('DEFAULT_BASE_PORT:', config.DEFAULT_BASE_PORT)
"
```

Expected output includes: `DEFAULT_BASE_PORT: 18765`.

(We don't need to run the full migration end-to-end — the constant is the only thing that changed, and `_migrate_bookmarks()` reads it via the module-level name.)

- [ ] **Step 4: Commit**

```bash
git add config.py
git commit -m "$(cat <<'EOF'
feat(config): change default auto-assigned port from 8765 to 18765

Reduces collisions with other dev tools clustered in the 87xx range.
Existing bookmarks.json files are not rewritten; this only affects
the auto-assignment path used during first-run migration.
EOF
)"
```

---

## Task 2: Create bin/ directory and shebang skeleton

**Files:**
- Create: `bin/lfv-reset`

- [ ] **Step 1: Create the directory and file**

```bash
cd /Users/karelsimek/Documents/_app-projects/local-file-viewer-mac
mkdir -p bin
```

- [ ] **Step 2: Write the skeleton with shebang and module docstring**

Create `bin/lfv-reset` with this exact content:

```python
#!/usr/bin/env python3
"""lfv-reset — free the ports used by the local-file-viewer launcher.

Reads ~/.local-file-viewer/bookmarks.json, finds processes holding each
listed port, and kills them. Processes whose command line contains
'local-file-viewer/server.py' are killed without prompting; any other
("foreign") process triggers a y/N confirmation.

Standalone: does not import from the launcher package. Works even when
the launcher install is broken.
"""

from __future__ import annotations

import argparse
import json
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

BOOKMARKS_PATH = Path.home() / ".local-file-viewer" / "bookmarks.json"
OUR_SERVER_MARKER = "local-file-viewer/server.py"
SIGTERM_GRACE_SECONDS = 2.0


def main() -> int:
    raise NotImplementedError("filled in by later tasks")


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 3: Make it executable and verify shebang**

```bash
chmod +x bin/lfv-reset
./bin/lfv-reset
```

Expected: exits with `NotImplementedError` traceback. (Just confirms the shebang resolves and the file is runnable.)

- [ ] **Step 4: Commit**

```bash
git add bin/lfv-reset
git commit -m "feat(lfv-reset): add executable skeleton"
```

---

## Task 3: Implement bookmark loading

**Files:**
- Modify: `bin/lfv-reset` (add `load_ports()` function)

- [ ] **Step 1: Add the loader**

Add this function above `main()` in `bin/lfv-reset`:

```python
def load_ports() -> list[int]:
    """Read bookmarks.json and return the unique ports, sorted ascending.

    Exits with code 1 on missing/invalid file. Returns [] for an empty list
    so the caller can print 'No bookmarks configured.' and exit 0.
    """
    if not BOOKMARKS_PATH.exists():
        print(f"error: {BOOKMARKS_PATH} does not exist", file=sys.stderr)
        sys.exit(1)
    try:
        raw = json.loads(BOOKMARKS_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as e:
        print(f"error: cannot read {BOOKMARKS_PATH}: {e}", file=sys.stderr)
        sys.exit(1)
    if not isinstance(raw, list):
        print(f"error: {BOOKMARKS_PATH} top-level must be a list", file=sys.stderr)
        sys.exit(1)

    ports: set[int] = set()
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        port = entry.get("port")
        try:
            ports.add(int(port))
        except (TypeError, ValueError):
            continue
    return sorted(ports)
```

- [ ] **Step 2: Wire main() to call it (temporary print)**

Replace the body of `main()` with:

```python
def main() -> int:
    ports = load_ports()
    if not ports:
        print("No bookmarks configured.")
        return 0
    print(f"ports: {ports}")
    return 0
```

- [ ] **Step 3: Smoke-test against real bookmarks**

```bash
./bin/lfv-reset
```

Expected: prints something like `ports: [8765, 8766, 8767]` (Karel's existing bookmarks still on 87xx — that's fine, they're not auto-migrated).

- [ ] **Step 4: Smoke-test the empty case in a temp file**

```bash
TMPHOME=$(mktemp -d)
mkdir -p "$TMPHOME/.local-file-viewer"
echo '[]' > "$TMPHOME/.local-file-viewer/bookmarks.json"
HOME="$TMPHOME" ./bin/lfv-reset
```

Expected: `No bookmarks configured.` and exit 0.

- [ ] **Step 5: Smoke-test the missing-file case**

```bash
TMPHOME=$(mktemp -d)
HOME="$TMPHOME" ./bin/lfv-reset; echo "exit=$?"
```

Expected: stderr `error: <path> does not exist`, `exit=1`.

- [ ] **Step 6: Commit**

```bash
git add bin/lfv-reset
git commit -m "feat(lfv-reset): load and validate bookmark ports"
```

---

## Task 4: Discover processes holding each port

**Files:**
- Modify: `bin/lfv-reset` (add `find_pids_on_port()` and `describe_pid()`)

- [ ] **Step 1: Add the lsof wrapper**

Add this function above `main()`:

```python
def find_pids_on_port(port: int) -> list[int]:
    """Return PIDs listening on the given port. Empty list if none.

    Exits with code 1 if `lsof` is not on PATH (we can't continue).
    """
    if shutil.which("lsof") is None:
        print("error: lsof not found on PATH", file=sys.stderr)
        sys.exit(1)
    try:
        result = subprocess.run(
            ["lsof", "-ti", f":{port}"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as e:
        print(f"error: lsof failed on port {port}: {e}", file=sys.stderr)
        return []
    pids: list[int] = []
    for line in result.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            pids.append(int(line))
        except ValueError:
            continue
    return pids
```

- [ ] **Step 2: Add the ps wrapper**

Add this function above `main()`:

```python
def describe_pid(pid: int) -> str:
    """Return the full command string for a PID, or '<unknown>' if ps fails."""
    try:
        result = subprocess.run(
            ["ps", "-p", str(pid), "-o", "command="],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return "<unknown>"
    cmd = result.stdout.strip()
    return cmd if cmd else "<unknown>"
```

- [ ] **Step 3: Wire main() to enumerate (temporary print)**

Replace `main()` body:

```python
def main() -> int:
    ports = load_ports()
    if not ports:
        print("No bookmarks configured.")
        return 0
    for port in ports:
        pids = find_pids_on_port(port)
        if not pids:
            print(f"port {port}: free")
            continue
        for pid in pids:
            print(f"port {port}: PID {pid} -> {describe_pid(pid)}")
    return 0
```

- [ ] **Step 4: Smoke-test enumeration**

Make sure the launcher is running with at least one bookmark started (so we have a known process on a known port).

```bash
./bin/lfv-reset
```

Expected: lists each port, shows `free` for stopped bookmarks and `PID NNN -> python3 .../local-file-viewer/server.py ...` for running ones.

- [ ] **Step 5: Commit**

```bash
git add bin/lfv-reset
git commit -m "feat(lfv-reset): enumerate processes on each port"
```

---

## Task 5: Classify, prompt, and kill

**Files:**
- Modify: `bin/lfv-reset` (add `kill_pid()`, classification + prompt logic, argparse, summary)

- [ ] **Step 1: Add the killer**

Add this function above `main()`:

```python
def kill_pid(pid: int) -> bool:
    """Send SIGTERM, wait up to SIGTERM_GRACE_SECONDS, then SIGKILL if needed.

    Returns True if the process is gone afterwards, False if we couldn't kill it.
    """
    try:
        import os
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        return True
    except PermissionError:
        print(f"warning: permission denied killing PID {pid}", file=sys.stderr)
        return False

    deadline = time.monotonic() + SIGTERM_GRACE_SECONDS
    while time.monotonic() < deadline:
        try:
            import os
            os.kill(pid, 0)  # signal 0 = existence check
        except ProcessLookupError:
            return True
        time.sleep(0.1)

    try:
        import os
        os.kill(pid, signal.SIGKILL)
    except ProcessLookupError:
        return True
    except PermissionError:
        print(f"warning: permission denied SIGKILL on PID {pid}", file=sys.stderr)
        return False

    time.sleep(0.1)
    try:
        import os
        os.kill(pid, 0)
        print(f"warning: PID {pid} still alive after SIGKILL", file=sys.stderr)
        return False
    except ProcessLookupError:
        return True
```

- [ ] **Step 2: Replace main() with the full driver**

Replace the entire `main()` function:

```python
def main() -> int:
    parser = argparse.ArgumentParser(
        prog="lfv-reset",
        description="Free the ports used by the local-file-viewer launcher.",
    )
    parser.add_argument(
        "-y", "--yes",
        action="store_true",
        help="Kill foreign processes without prompting.",
    )
    parser.add_argument(
        "-n", "--dry-run",
        action="store_true",
        help="Print what would be killed; kill nothing.",
    )
    args = parser.parse_args()

    ports = load_ports()
    if not ports:
        print("No bookmarks configured.")
        return 0

    killed: list[tuple[int, int]] = []  # (port, pid)

    for port in ports:
        pids = find_pids_on_port(port)
        if not pids:
            continue
        for pid in pids:
            cmd = describe_pid(pid)
            is_ours = OUR_SERVER_MARKER in cmd

            if is_ours:
                print(f"port {port}: killing our server.py (PID {pid})")
                should_kill = True
            else:
                print(f"port {port} held by PID {pid}: {cmd}")
                if args.yes:
                    should_kill = True
                else:
                    answer = input("Kill? [y/N] ").strip().lower()
                    should_kill = answer == "y"

            if not should_kill:
                continue
            if args.dry_run:
                print(f"  (dry-run) would kill PID {pid}")
                killed.append((port, pid))
                continue
            if kill_pid(pid):
                killed.append((port, pid))

    if not killed:
        print("Nothing to kill.")
        return 0

    unique_ports = sorted({p for p, _ in killed})
    verb = "Would kill" if args.dry_run else "Killed"
    print(
        f"{verb} {len(killed)} process{'es' if len(killed) != 1 else ''} "
        f"on port{'s' if len(unique_ports) != 1 else ''} "
        f"{', '.join(str(p) for p in unique_ports)}."
    )
    return 0
```

- [ ] **Step 3: Smoke-test --help**

```bash
./bin/lfv-reset --help
```

Expected: argparse usage with `-y/--yes`, `-n/--dry-run`, `-h/--help`.

- [ ] **Step 4: Smoke-test the happy path (ours only)**

Start the launcher, start a bookmark, then:

```bash
./bin/lfv-reset
```

Expected: prints `port NNN: killing our server.py (PID XXX)`, then `Killed 1 process on port NNN.` Verify `lsof -ti :NNN` returns nothing.

- [ ] **Step 5: Smoke-test the foreign-process prompt (decline)**

Pick a port from `bookmarks.json` (e.g. 8765 if that's still in your file). Start a foreign listener:

```bash
python3 -m http.server 8765 &
FAKE_PID=$!
./bin/lfv-reset
```

When prompted, type `N` (or just press Enter). Expected: `Nothing to kill.` and the foreign server is still alive.

```bash
kill $FAKE_PID 2>/dev/null
```

- [ ] **Step 6: Smoke-test the foreign-process prompt (accept)**

```bash
python3 -m http.server 8765 &
./bin/lfv-reset
```

When prompted, type `y`. Expected: `Killed 1 process on port 8765.` and `lsof -ti :8765` returns nothing.

- [ ] **Step 7: Smoke-test --yes**

```bash
python3 -m http.server 8765 &
./bin/lfv-reset --yes
```

Expected: no prompt, foreign process killed, `Killed 1 process on port 8765.`

- [ ] **Step 8: Smoke-test --dry-run**

```bash
python3 -m http.server 8765 &
FAKE_PID=$!
./bin/lfv-reset --dry-run --yes
```

Expected: prints `(dry-run) would kill PID NNN`, then `Would kill 1 process on port 8765.` The foreign server is still alive.

```bash
kill $FAKE_PID 2>/dev/null
```

- [ ] **Step 9: Smoke-test all-free**

Stop all bookmarks via the launcher menu. Then:

```bash
./bin/lfv-reset
```

Expected: `Nothing to kill.` and exit 0.

- [ ] **Step 10: Commit**

```bash
git add bin/lfv-reset
git commit -m "$(cat <<'EOF'
feat(lfv-reset): classify, prompt, and kill processes on bookmark ports

- Distinguishes our server.py (kill silently with info line) from foreign
  processes (y/N prompt unless --yes).
- --dry-run prints classification without killing.
- SIGTERM with 2s grace, SIGKILL fallback.
EOF
)"
```

---

## Task 6: Update README

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Update the bookmarks.json example**

In `README.md` around lines 41-45, change:

```json
[
  { "name": "AI Hub",         "path": "/path/to/ai-hub", "port": 8765 },
  { "name": "Tipmaster2",     "path": "/path/to/tm",     "port": 8766 }
]
```

to:

```json
[
  { "name": "AI Hub",         "path": "/path/to/ai-hub", "port": 18765 },
  { "name": "Tipmaster2",     "path": "/path/to/tm",     "port": 18766 }
]
```

- [ ] **Step 2: Update the migration sentence**

In `README.md` line 49, change:

```
On first launch, if `~/.local-file-viewer/bookmarks.json` is missing, the launcher migrates from the viewer repo (`<viewer>/bookmarks.json`) and auto-assigns ports starting at 8765.
```

to:

```
On first launch, if `~/.local-file-viewer/bookmarks.json` is missing, the launcher migrates from the viewer repo (`<viewer>/bookmarks.json`) and auto-assigns ports starting at 18765. Existing user-local bookmarks are never rewritten — edit the file by hand if you want to move ports.
```

- [ ] **Step 3: Update the menu example port numbers**

In `README.md` lines 67-68, change:

```
  ├─ AI Hub          :8765  ●     ← click: open in browser (or start + open)
  ...
  ├─ Tipmaster2      :8766  ○
```

to:

```
  ├─ AI Hub          :18765 ●     ← click: open in browser (or start + open)
  ...
  ├─ Tipmaster2      :18766 ○
```

- [ ] **Step 4: Replace the "Pre-flight" section with an `lfv-reset` section**

In `README.md`, find the section starting `## Pre-flight: stop manually-started servers` (around line 81) and replace the whole section (heading + paragraph + code block) with:

```markdown
## Reset stuck ports — `lfv-reset`

If a bookmark shows ⚠ "Address already in use" because something else (or a previous run) is squatting on its port, run:

```bash
lfv-reset            # interactive: prompts before killing foreign processes
lfv-reset --yes      # skip prompts (kill everything on listed ports)
lfv-reset --dry-run  # print what would be killed; kill nothing
```

The script reads `~/.local-file-viewer/bookmarks.json`, then for each listed port:

- Kills any `local-file-viewer/server.py` process silently (those are ours).
- Prompts `Kill? [y/N]` before touching anything else (foreign process).

### Install the alias

Add this line to `~/.zshrc` (alongside the existing `lfv` / `lfv-stop` aliases):

```bash
alias lfv-reset='/Users/karelsimek/Documents/_app-projects/local-file-viewer-mac/bin/lfv-reset'
```

Then `exec zsh` (or open a new terminal) to pick it up.
```

- [ ] **Step 5: Add `bin/lfv-reset` to the Files table**

In `README.md`, find the `## Files` table near the bottom and add a row right after the `build.sh` row:

```
| `bin/lfv-reset` | Standalone CLI to free ports listed in `bookmarks.json` |
```

- [ ] **Step 6: Smoke-test the README renders sanely**

```bash
grep -n "8765\|8766\|8767" README.md
```

Expected: the only matches should be inside the new `18765`/`18766` lines (no leftover bare `8765`). If you see leftovers, fix them.

- [ ] **Step 7: Commit**

```bash
git add README.md
git commit -m "$(cat <<'EOF'
docs: document lfv-reset and the 18765 default port range

- Replaces the manual pkill pre-flight section with lfv-reset usage
  and zsh alias install instructions.
- Updates bookmarks.json examples and menu mockup to 18765+.
- Notes that existing user-local bookmarks aren't auto-migrated.
EOF
)"
```

---

## Task 7: Install the alias on Karel's machine

**Files:**
- Modify: `~/.zshrc` (one new line)

This task is the user-facing rollout. The implementing engineer should walk Karel through it (or do it directly if running with permission).

- [ ] **Step 1: Confirm the script is in place**

```bash
ls -l /Users/karelsimek/Documents/_app-projects/local-file-viewer-mac/bin/lfv-reset
```

Expected: shows the executable bit (`-rwxr-xr-x`).

- [ ] **Step 2: Append the alias**

```bash
printf "alias lfv-reset='/Users/karelsimek/Documents/_app-projects/local-file-viewer-mac/bin/lfv-reset'\n" >> ~/.zshrc
```

- [ ] **Step 3: Verify it's there**

```bash
grep "^alias lfv" ~/.zshrc
```

Expected: four lines now — `lfv`, `lfv-stop`, `lfv-restart`, `lfv-reset`.

- [ ] **Step 4: Reload the shell and test the alias**

In a new terminal (or after `exec zsh`):

```bash
which lfv-reset
lfv-reset --help
```

Expected: `which lfv-reset` shows the alias expansion to the absolute path; `--help` prints the argparse usage.

- [ ] **Step 5: Update Karel's existing bookmarks (manual)**

Open `~/.local-file-viewer/bookmarks.json` and rewrite each port from `87xx` to `187xx` (e.g. `8765 → 18765`, `8766 → 18766`, `8767 → 18767`). Save. Restart the launcher (`lfv-restart`).

Verify the menu now shows the new ports and bookmarks start without ⚠.

- [ ] **Step 6: Final end-to-end check**

```bash
lfv                   # opens launcher
# Click each bookmark in the menu to start it
lfv-reset --dry-run   # should list our server.py processes on the new ports
lfv-reset             # should kill them silently and report Killed N processes
```

(No commit for this task — `~/.zshrc` and `bookmarks.json` aren't in the repo.)

---

## Self-Review

**Spec coverage:**
- Default port 8765→18765 → Task 1 ✓
- `bin/lfv-reset` script with classify+prompt+kill → Tasks 2–5 ✓
- `--yes`, `--dry-run`, `--help` flags → Task 5 ✓
- SIGTERM with 2s grace + SIGKILL fallback → Task 5 step 1 ✓
- Standalone (no import from `config.py`) → Task 2 docstring + skeleton ✓
- README updates (port examples, lfv-reset section, install) → Task 6 ✓
- Manual `~/.zshrc` alias install → Task 7 ✓
- All test plan items from spec → covered as smoke tests in Tasks 3–5 and 7 ✓

**Placeholder scan:** no TBDs, no "implement later", no "similar to Task N", every code step contains complete code. ✓

**Type/name consistency:** `OUR_SERVER_MARKER`, `BOOKMARKS_PATH`, `SIGTERM_GRACE_SECONDS`, `load_ports()`, `find_pids_on_port()`, `describe_pid()`, `kill_pid()` — all defined in Task 2/3/4/5 and used consistently downstream. ✓

**Scope:** three small changes, one repo, one engineer-day at most. No decomposition needed.
