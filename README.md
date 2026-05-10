# local-file-viewer-mac

macOS menu bar launcher for [local-file-viewer](https://github.com/karyzard/local-file-viewer).

Lists bookmarked project folders, starts/stops a dedicated `server.py` instance per bookmark on its own port, opens the viewer in the browser — all from the menu bar.

## Requirements

- macOS
- Python 3.9+
- The viewer repo cloned somewhere on disk (default expected location: `/Users/karelsimek/Documents/_app-projects/local-file-viewer/server.py`).

## Run from source

```bash
pip install -r requirements.txt
python3 launcher.py
```

The menu bar shows `lfv 0/N` (N = bookmark count). Click a bookmark to start its server and open the viewer in the browser.

## Build the .app bundle

```bash
./build.sh
cp -r dist/lfv.app /Applications/
open /Applications/lfv.app
```

The bundle has `LSUIElement = True` — no Dock icon, only the menu bar.

To launch on login: System Settings → General → Login Items → add the `.app`.

## Configuration

Two files live in `~/.local-file-viewer/`:

### `bookmarks.json`

```json
[
  { "name": "AI Hub",         "path": "/path/to/ai-hub", "port": 18765 },
  { "name": "Tipmaster2",     "path": "/path/to/tm",     "port": 18766 }
]
```

Each entry needs `name`, `path`, and a unique `port`. Edit via *Edit bookmarks…* in the menu, or open the file directly.

On first launch, if `~/.local-file-viewer/bookmarks.json` is missing, the launcher migrates from the viewer repo (`<viewer>/bookmarks.json`) and auto-assigns ports starting at 18765. Existing user-local bookmarks are never rewritten — edit the file by hand if you want to move ports.

### `config.json`

```json
{
  "viewer_path": "/Users/karelsimek/Documents/_app-projects/local-file-viewer/server.py",
  "python_path": "python3"
}
```

Auto-created on first launch with defaults. Edit if `server.py` lives elsewhere.

## Menu

```
[lfv N/M]
  ├─ AI Hub          :18765 ●     ← click: open in browser (or start + open)
  │   ├─ Open in browser
  │   ├─ Stop
  │   └─ Reveal folder in Finder
  ├─ Tipmaster2      :18766 ○
  ├─ ──────
  ├─ Stop all
  ├─ ──────
  ├─ Reload bookmarks
  ├─ Edit bookmarks…
  └─ Quit
```

Status glyphs: `●` running, `○` stopped, `⚠` crashed / port duplicate / folder missing. Hover ⚠ for details.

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

## Files

| File | Purpose |
|---|---|
| `launcher.py` | Main app: rumps menu, server lifecycle, health timer |
| `config.py` | Load/write `~/.local-file-viewer/{bookmarks,config}.json` |
| `server_handle.py` | `ServerHandle`: spawn, port-ready check, stop |
| `setup.py` | py2app build config |
| `build.sh` | One-shot build script |
| `bin/lfv-reset` | Standalone CLI to free ports listed in `bookmarks.json` |
| `requirements.txt` | `rumps`, `py2app` |
| `assets/icon.icns` | Optional custom icon (drop in to override default) |
| `docs/superpowers/specs/2026-04-29-menu-bar-launcher-design.md` | Design spec |
