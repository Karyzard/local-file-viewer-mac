---
title: lfv-reset command and default port range change
date: 2026-05-10
status: draft
type: design
---

# lfv-reset command and default port range change

## Problem

Two related issues with the launcher:

1. **Port 8765 collisions.** Other tools on Karel's machine grab port 8765 before the launcher boots, so `Tipmaster2` (and anything else assigned to 8765 in `bookmarks.json`) fails to start with `OSError: [Errno 48] Address already in use`. The menu shows ⚠ but there's no built-in way to clear the port.

2. **Missing reset command.** The README documents `pkill -f "local-file-viewer/server.py"` as the manual fallback, but a previously discussed `lfv-reset` command was never implemented. Karel expected to type it in the terminal alongside the existing `lfv` and `lfv-stop` aliases.

## Goals

- Provide a one-shot `lfv-reset` command that frees the ports the launcher uses, with a safety prompt before killing non-launcher processes.
- Move the default auto-assigned port range above the well-trafficked 87xx range to reduce future collisions for newly-added bookmarks.
- Stay consistent with the existing install pattern (zsh aliases pointing to scripts/apps).

## Non-goals

- **Not** migrating ports in existing `bookmarks.json`. Karel has 3 entries and will edit them by hand.
- **Not** auto-killing colliding processes when the launcher detects ⚠ at startup. The reset is an explicit, user-initiated action.
- **Not** adding a "Reset all ports" item to the menu bar. Terminal-only for now.
- **Not** adopting external `server.py` processes. Out of scope (already documented as a non-goal in the launcher spec).

## Design

### Part 1 — Default port range: 8765 → 18765

Single-line change in `config.py`:

```python
DEFAULT_BASE_PORT = 18765   # was 8765
```

This affects exactly one code path: `_migrate_bookmarks()` when seeding ports for entries imported from the legacy viewer-repo `bookmarks.json` that lack a `port` field. Existing user-local `~/.local-file-viewer/bookmarks.json` is **not** rewritten — the migration only runs when the file doesn't exist.

**Rationale for 18765:**
- 5-digit, well above the busy 8000–9000 IANA "registered" band where dev tools cluster.
- Still memorable (just shift `8765` → `18765`).
- Not in the IANA dynamic range (49152–65535) which some corporate firewalls block.

**Documentation:**
- `README.md` examples updated to use `18765`/`18766`/`18767`.
- README note that existing `bookmarks.json` is not auto-migrated.

### Part 2 — `bin/lfv-reset` script

**Location:** `local-file-viewer-mac/bin/lfv-reset` (new `bin/` directory in the repo, executable, versioned in git).

**Language:** Python 3, shebang `#!/usr/bin/env python3`. Standard library only — no new dependencies. Uses system `lsof`, `ps`, `kill` via `subprocess`.

**Standalone:** does **not** import from `config.py`. It re-reads `~/.local-file-viewer/bookmarks.json` directly so it works even if the launcher install is broken.

**Behavior:**

1. Read `~/.local-file-viewer/bookmarks.json`. Extract unique ports.
   - If file missing or invalid: print error, exit 1.
   - If empty: print "No bookmarks configured." and exit 0.
2. For each port, run `lsof -ti :PORT` to get PIDs holding it.
3. For each PID, run `ps -p PID -o command=` to get the full command string.
4. Classify each PID:
   - **Ours:** command contains `local-file-viewer/server.py` → print `port PORT: killing our server.py (PID NNN)` and kill without prompting.
   - **Foreign:** anything else → print `port PORT held by PID NNN: <command>` and prompt `Kill? [y/N]`. Default on empty input is N (don't kill).
5. Send `SIGTERM`. Wait up to 2 seconds. If still alive, send `SIGKILL`.
6. Print summary: `Killed N processes on ports X, Y, Z.` (or `Nothing to kill.` if no processes were found).

**Flags:**

| Flag | Behavior |
|---|---|
| (none) | Interactive — prompts for foreign processes, kills "ours" silently. |
| `--yes` / `-y` | Non-interactive — kills everything on the listed ports without prompting. |
| `--dry-run` / `-n` | Prints the classification and what would be killed, but kills nothing. |
| `--help` / `-h` | argparse-generated usage. |

**Error handling at boundaries only:**
- Missing/invalid `bookmarks.json` → user-facing message + exit 1.
- `lsof` not on PATH → user-facing message + exit 1.
- `lsof` returning non-zero on a port with no listener → treat as "no PIDs", continue.
- Permission denied on kill → print warning, continue with other PIDs.

No internal validation, no fallbacks for impossible states.

### Part 3 — `~/.zshrc` alias

Add a fourth line after the existing three (`~/.zshrc:29-31`):

```bash
alias lfv-reset='/Users/karelsimek/Documents/_app-projects/local-file-viewer-mac/bin/lfv-reset'
```

Done as part of the install step in README, not by the script itself. (No script writes to `~/.zshrc`.)

## Files changed

| File | Change |
|---|---|
| `config.py` | `DEFAULT_BASE_PORT = 8765` → `18765`. Update module docstring. |
| `bin/lfv-reset` | NEW — Python script as specified above. `chmod +x`. |
| `README.md` | Update port examples (8765→18765). Add `lfv-reset` section with install instructions (alias). Note that existing bookmarks aren't migrated. |
| `~/.zshrc` | New alias line (manual install step, documented in README). |

## Test plan

Manual testing on Karel's machine:

1. **Port range change:**
   - Delete `~/.local-file-viewer/bookmarks.json` temporarily (back it up first).
   - Run launcher → confirm migration assigns ports starting at `18765`.
   - Restore backup.

2. **`lfv-reset` happy path:**
   - Start launcher with all bookmarks running.
   - Run `lfv-reset` → confirm "ours" processes killed silently, summary printed.
   - Verify `lsof -ti :PORT` returns empty for each bookmark port.

3. **`lfv-reset` foreign-process warning:**
   - Manually start a Python HTTP server on a bookmark port: `python3 -m http.server 18765 &`.
   - Run `lfv-reset` → confirm prompt appears, declining (`N`) leaves it alive, accepting (`y`) kills it.

4. **`lfv-reset --dry-run`:** confirm nothing is killed but classification is printed.

5. **`lfv-reset --yes`:** confirm no prompts, foreign processes killed without confirmation.

6. **Edge cases:**
   - Empty `bookmarks.json` (`[]`): prints "No bookmarks configured.", exit 0.
   - Missing `bookmarks.json`: error message, exit 1.
   - All ports already free: prints "Nothing to kill.", exit 0.

## Out of scope (deferred)

- `lfv-reset --migrate-ports` (rewrite existing bookmarks 87xx → 187xx). Karel will edit by hand.
- Menu bar "Reset all ports" item. Terminal-first; menu can be added later if useful.
- Auto-recovery: launcher detecting ⚠ on boot and offering to reset. Deferred until reset is proven useful manually.
