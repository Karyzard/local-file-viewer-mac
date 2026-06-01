"""macOS menu bar launcher for local-file-viewer.

Run directly: `python3 launcher.py`
Or build the .app bundle via `setup.py py2app`.
"""

from __future__ import annotations

import os
import subprocess
import webbrowser
from pathlib import Path
from typing import Optional

import rumps

import config
from config import Bookmark, LauncherConfig
from server_handle import ServerHandle


HEALTH_TICK_SECONDS = 5
RUNNING_GLYPH = "●"   # ●
STOPPED_GLYPH = "○"   # ○
WARN_GLYPH = "⚠"      # ⚠


def _set_tooltip(menu_item: rumps.MenuItem, text: Optional[str]) -> None:
    """rumps doesn't expose tooltips directly — reach into the underlying NSMenuItem."""
    try:
        ns_item = menu_item._menuitem  # noqa: SLF001
        ns_item.setToolTip_(text or "")
    except Exception:
        pass


class LauncherApp(rumps.App):
    def __init__(self):
        # Menu-bar icon (template-rendered so macOS tints it for dark/light mode).
        # rumps resolves the path against the bundle Resources at runtime; @2x
        # retina variant is picked up automatically when filename matches.
        icon_path = os.path.join(os.path.dirname(__file__), "assets", "menubar-icon.png")
        super().__init__("lfv", icon=icon_path if os.path.isfile(icon_path) else None,
                         template=True, quit_button=None)
        self.bookmarks: list[Bookmark] = []
        self.cfg: LauncherConfig = LauncherConfig()
        self.servers: dict[str, ServerHandle] = {}
        self.duplicate_ports: set[int] = set()
        self.bookmarks_error: Optional[str] = None

        self._load()
        self._render_menu()

    # ---------------------------------------------------------------- loading

    def _load(self) -> None:
        result = config.load()
        self.bookmarks = result.bookmarks
        self.cfg = result.config
        self.duplicate_ports = result.duplicate_ports
        self.bookmarks_error = result.bookmarks_error

        # Drop server handles whose bookmark vanished or whose port was changed
        # in bookmarks.json — keep state consistent with the new config.
        wanted: dict[str, int] = {b.name: b.port for b in self.bookmarks}
        for name in list(self.servers.keys()):
            handle = self.servers[name]
            if name not in wanted or wanted[name] != handle.port:
                if handle.is_running():
                    handle.stop()
                self.servers.pop(name, None)

    # ----------------------------------------------------------------- menu

    def _render_menu(self) -> None:
        """Rebuild menu from current in-memory state. Does NOT reload from disk."""
        self.menu.clear()

        if self.bookmarks_error:
            broken = rumps.MenuItem(
                f"{WARN_GLYPH} bookmarks.json broken — Edit",
                callback=lambda _: config.open_bookmarks_in_editor(),
            )
            _set_tooltip(broken, self.bookmarks_error)
            self.menu.add(broken)
            self.menu.add(rumps.separator)
            self.menu.add(rumps.MenuItem("Reload bookmarks", callback=self.on_reload))
            self.menu.add(rumps.MenuItem("Edit bookmarks…", callback=self.on_edit))
            self.menu.add(rumps.MenuItem("Quit", callback=self.on_quit))
            self._refresh_title()
            return

        viewer_missing = not Path(self.cfg.viewer_path).is_file()

        for bm in self.bookmarks:
            self.menu.add(self._bookmark_item(bm, viewer_missing))

        self.menu.add(rumps.separator)
        self.menu.add(rumps.MenuItem("Stop all", callback=self.on_stop_all))
        self.menu.add(rumps.separator)
        self.menu.add(rumps.MenuItem("Reload bookmarks", callback=self.on_reload))
        self.menu.add(rumps.MenuItem("Edit bookmarks…", callback=self.on_edit))
        self.menu.add(rumps.MenuItem("Quit", callback=self.on_quit))

        self._refresh_title()

    def _bookmark_item(self, bm: Bookmark, viewer_missing: bool) -> rumps.MenuItem:
        running = bm.name in self.servers and self.servers[bm.name].is_running()
        crashed = bm.name in self.servers and not self.servers[bm.name].is_running()

        if bm.port in self.duplicate_ports:
            glyph = WARN_GLYPH
        elif viewer_missing:
            glyph = WARN_GLYPH
        elif not Path(bm.path).is_dir():
            glyph = WARN_GLYPH
        elif running:
            glyph = RUNNING_GLYPH
        elif crashed:
            glyph = WARN_GLYPH
        else:
            glyph = STOPPED_GLYPH

        title = f"{bm.name}  :{bm.port}  {glyph}"
        item = rumps.MenuItem(title, callback=self._make_primary_handler(bm))

        # Tooltip surfaces the reason for any ⚠
        tooltip: Optional[str] = None
        if bm.port in self.duplicate_ports:
            tooltip = f"Port :{bm.port} duplicate"
        elif viewer_missing:
            tooltip = f"Viewer path missing: {self.cfg.viewer_path}"
        elif not Path(bm.path).is_dir():
            tooltip = f"Folder missing: {bm.path}"
        elif crashed:
            handle = self.servers.get(bm.name)
            tooltip = (handle.last_error if handle else None) or "Crashed"
        _set_tooltip(item, tooltip)

        # Submenu actions — kept simple. rumps adds these as children;
        # primary click on the parent still fires our callback.
        if running:
            item.add(rumps.MenuItem(
                "Open in browser",
                callback=self._make_open_handler(bm),
            ))
            item.add(rumps.MenuItem(
                "Stop",
                callback=self._make_stop_handler(bm),
            ))
        else:
            item.add(rumps.MenuItem(
                "Start & open",
                callback=self._make_primary_handler(bm),
            ))
        item.add(rumps.MenuItem(
            "Reveal folder in Finder",
            callback=self._make_reveal_handler(bm),
        ))

        return item

    def _refresh_title(self) -> None:
        running = sum(1 for h in self.servers.values() if h.is_running())
        total = len(self.bookmarks)
        # Icon carries the brand; title is just the running/total counter.
        self.title = f" {running}/{total}"

    # ------------------------------------------------------------- callbacks

    def _make_primary_handler(self, bm: Bookmark):
        def handler(_):
            self._activate(bm)
        return handler

    def _make_open_handler(self, bm: Bookmark):
        def handler(_):
            handle = self.servers.get(bm.name)
            if handle and handle.is_running():
                webbrowser.open(handle.url())
        return handler

    def _make_stop_handler(self, bm: Bookmark):
        def handler(_):
            self._stop(bm.name)
            self._render_menu()
        return handler

    def _make_reveal_handler(self, bm: Bookmark):
        def handler(_):
            subprocess.run(["open", bm.path], check=False)
        return handler

    def _activate(self, bm: Bookmark) -> None:
        """Primary action: ensure server is running, then open browser."""
        if bm.port in self.duplicate_ports:
            return
        if not Path(self.cfg.viewer_path).is_file():
            return
        if not Path(bm.path).is_dir():
            return

        handle = self.servers.get(bm.name)
        if handle and handle.is_running():
            webbrowser.open(handle.url())
            return

        if handle is None:
            handle = ServerHandle(
                name=bm.name,
                path=bm.path,
                port=bm.port,
                viewer_path=self.cfg.viewer_path,
                python_path=self.cfg.python_path,
            )
            self.servers[bm.name] = handle

        result = handle.start()
        if result.ok:
            webbrowser.open(handle.url())
        self._render_menu()

    def _stop(self, name: str) -> None:
        handle = self.servers.get(name)
        if handle is None:
            return
        handle.stop()
        self.servers.pop(name, None)

    # --------------------------------------------------------------- timers

    @rumps.timer(HEALTH_TICK_SECONDS)
    def _health_tick(self, _):
        if not self.servers:
            return
        dirty = False
        for handle in list(self.servers.values()):
            if handle.process is None:
                continue
            if handle.process.poll() is not None:
                # crashed — leave handle so menu can show ⚠ until user clicks
                handle._record_crash()  # noqa: SLF001
                dirty = True
        if dirty:
            self._render_menu()
        else:
            self._refresh_title()

    # -------------------------------------------------------- top-level menu

    def on_reload(self, _):
        self._load()
        self._render_menu()

    def on_edit(self, _):
        config.open_bookmarks_in_editor()

    def on_stop_all(self, _):
        for name in list(self.servers.keys()):
            self._stop(name)
        self._render_menu()

    def on_quit(self, _):
        for name in list(self.servers.keys()):
            self._stop(name)
        rumps.quit_application()


def main() -> None:
    LauncherApp().run()


if __name__ == "__main__":
    main()
