# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## General Coding Principles

> **Zdroj:** [forrestchang/andrej-karpathy-skills](https://github.com/forrestchang/andrej-karpathy-skills) — `CLAUDE.md`
> Obecný behaviorální základ. Working Rules níže doplňují tyto principy o projekt-specifická pravidla.

Behavioral guidelines to reduce common LLM coding mistakes.

**Tradeoff:** These guidelines bias toward caution over speed. For trivial tasks, use judgment.

### 1. Think Before Coding

**Don't assume. Don't hide confusion. Surface tradeoffs.**

Before implementing:
- State your assumptions explicitly. If uncertain, ask.
- If multiple interpretations exist, present them - don't pick silently.
- If a simpler approach exists, say so. Push back when warranted.
- If something is unclear, stop. Name what's confusing. Ask.

### 2. Simplicity First

**Minimum code that solves the problem. Nothing speculative.**

- No features beyond what was asked.
- No abstractions for single-use code.
- No "flexibility" or "configurability" that wasn't requested.
- No error handling for impossible scenarios.
- If you write 200 lines and it could be 50, rewrite it.

Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.

### 3. Surgical Changes

**Touch only what you must. Clean up only your own mess.**

When editing existing code:
- Don't "improve" adjacent code, comments, or formatting.
- Don't refactor things that aren't broken.
- Match existing style, even if you'd do it differently.
- If you notice unrelated dead code, mention it - don't delete it.

When your changes create orphans:
- Remove imports/variables/functions that YOUR changes made unused.
- Don't remove pre-existing dead code unless asked.

The test: Every changed line should trace directly to the user's request.

### 4. Goal-Driven Execution

**Define success criteria. Loop until verified.**

Transform tasks into verifiable goals:
- "Add validation" → "Write tests for invalid inputs, then make them pass"
- "Fix the bug" → "Write a test that reproduces it, then make it pass"
- "Refactor X" → "Ensure tests pass before and after"

For multi-step tasks, state a brief plan:
```
1. [Step] → verify: [check]
2. [Step] → verify: [check]
3. [Step] → verify: [check]
```

Strong success criteria let you loop independently. Weak criteria ("make it work") require constant clarification.

**These guidelines are working if:** fewer unnecessary changes in diffs, fewer rewrites due to overcomplication, and clarifying questions come before implementation rather than after mistakes.

## Working Rules

1. **Před většími změnami se zastav a nech mě plán schválit.**
   Týká se to nového souboru, změny veřejného API (`ServerHandle`, `config.py`), úpravy menu chování v `launcher.py`, změny schématu `bookmarks.json` / `config.json`, nebo úpravy build pipeline (`setup.py`, `build.sh`). Drobné fixy a interní refaktor uvnitř funkce nepotřebují schválení.

2. **Po každém kroku stručně řekni co jsi změnil — high-level, ne diff.**
   Stačí jedna věta. Diff si umím přečíst, zajímá mě záměr.

3. **Když se mění architektura nebo veřejné chování, aktualizuj `README.md`.**
   Konkrétně: tabulku `Files`, sekci `Configuration` (pokud se mění schéma JSON souborů), `Menu` (pokud se mění položky menu), nebo sekci pro `lfv-reset`. Nepiš samostatné architektonické dokumenty — README je single source of truth.

4. **Před úpravou `bookmarks.json` / `config.json` schématu ověř aktuální tvar.**
   Schéma žije ve dvou místech zároveň: v `config.py` (loader + validace) a v `README.md` (uživatelská dokumentace). Když měníš pole, sjednoť obě strany ve stejné commitu.

5. **Žádné `print()` v produkčním kódu launcheru.**
   `launcher.py` běží jako `LSUIElement` macOS app — stdout/stderr nikdo nevidí. Pro hlášení uživateli použij `rumps.notification(...)` nebo glyph v menu (`●`/`○`/`⚠` s tooltipem). Pro debug výjimečně `rumps.alert(...)`, ale odstraň před commitem. Jediná výjimka: `bin/lfv-reset` je CLI nástroj, tam `print()` patří.

## Project Overview

**local-file-viewer-mac** — macOS menu-bar launcher pro [local-file-viewer](https://github.com/karyzard/local-file-viewer). Pro každý záložkový projekt spouští dedikovanou `server.py` instanci na vlastním portu a otevírá viewer v prohlížeči. Cílem je nulový friction přístup k více lokálním projektům najednou.

Klíčové konvence:
- Bookmark porty začínají na `18765` a inkrementují se nahoru.
- Stav serveru drží `ServerHandle` v paměti (žádná perzistence běhových PID). Při crashi rumps healthcheck timer detekuje a zobrazí `⚠`.
- User data v `~/.local-file-viewer/{bookmarks.json,config.json}`. Repo data nepřepisujeme — migrace z viewer repa proběhne jen jednou (když user-local soubor chybí).

## Commands

```bash
# Run from source
pip install -r requirements.txt
python3 launcher.py

# Build .app bundle
./build.sh
cp -r dist/lfv.app /Applications/

# Reset stuck ports
bin/lfv-reset           # interactive
bin/lfv-reset --yes     # skip prompts
bin/lfv-reset --dry-run # report only
```

## Architecture

### Stack
- **Python 3.9+**
- **rumps** — macOS menu-bar framework (`launcher.py`)
- **py2app** — bundle do `.app` (`setup.py`, `build.sh`)
- **stdlib only** pro běhové dependency (žádné requests/httpx — health check si dělá `socket.connect_ex` na port)

### Files

| File | Purpose |
|---|---|
| `launcher.py` | Hlavní app: rumps menu, server lifecycle, health timer |
| `config.py` | Load/write `~/.local-file-viewer/{bookmarks,config}.json`, migrace, validace |
| `server_handle.py` | `ServerHandle`: spawn `server.py`, port-ready check, stop |
| `setup.py` | py2app build config |
| `build.sh` | One-shot build script |
| `bin/lfv-reset` | Standalone CLI: zabije procesy squat-ující na portech z `bookmarks.json` |
| `requirements.txt` | `rumps`, `py2app` |
| `docs/superpowers/specs/` | Design specs (historicky) |

### Data flow

```
bookmarks.json ──► config.load_bookmarks() ──► launcher build_menu()
                                                       │
                                       click bookmark ─┘
                                                       │
                                                       ▼
                              ServerHandle.start(bookmark) ──► subprocess spawn server.py
                                                       │
                              health timer (rumps) ────┤
                                                       │
                                                       ▼
                                              menu refresh (●/○/⚠)
```

### Port range

`18765`+ je vyhrazený range pro lfv bookmarks. Když přidáváš nový bookmark programově, najdi další volný port od `18765` nahoru, nikdy nesahej pod tuto hodnotu (kolize s běžnými dev porty 8000–8999, 3000–3999).

## Testing

Žádný formální test framework — projekt je dost malý. Manuální verifikace:

1. `python3 launcher.py` — menu se zobrazí v menu baru s `lfv 0/N`.
2. Klik na bookmark → server naběhne, `●` se objeví, browser se otevře na `http://localhost:<port>`.
3. *Stop all* zastaví všechny běžící.
4. *Reload bookmarks* po editaci `~/.local-file-viewer/bookmarks.json` zobrazí změny bez restartu.
5. Pro port conflict scénáře viz `bin/lfv-reset` (a historické experimenty v `tmp/lfv_*.py`).

Když přidáváš netriviální logiku do `config.py` nebo `server_handle.py` (čistá data/process layer bez rumps), zvaž minimální `unittest` modul. `launcher.py` se kvůli rumps event loopu testuje ručně.

## Build & Distribution

- `./build.sh` volá `python3 setup.py py2app` a produkuje `dist/lfv.app`.
- Bundle má `LSUIElement = True` — žádná Dock ikona, jen menu bar.
- Login item se nastavuje ručně: System Settings → General → Login Items → přidat `.app`.
- Po build vždy zkontroluj `dist/lfv.app/Contents/Resources/` že obsahuje `bookmarks.json` template a `config.py` modul (py2app občas zapomene non-imported soubory — pak je třeba je přidat do `setup.py` `DATA_FILES`).

## Shell integration

Aliasy v `~/.zshrc` (uživatel je má lokálně, nejsou v repo):

```bash
alias lfv='open /Applications/lfv.app'
alias lfv-stop='pkill -f "local-file-viewer/server.py" || true'
alias lfv-reset='/Users/karelsimek/Documents/_app-projects/local-file-viewer-mac/bin/lfv-reset'
```

Když přidáš nový CLI nástroj do `bin/`, dokumentuj alias v README.md sekci `Reset stuck ports` (nebo vytvoř novou sekci).
