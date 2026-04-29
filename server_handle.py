"""Wrapper around a single viewer subprocess.

Spawns `python3 server.py --root <path> --port <port>` for one bookmark.
Polls the port until it accepts connections (or times out). Provides clean stop.
"""

from __future__ import annotations

import os
import socket
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


PORT_WAIT_SECONDS = 2.0
PORT_POLL_INTERVAL = 0.05
STOP_GRACE_SECONDS = 3.0
STDERR_TAIL_BYTES = 800   # tooltip excerpt size


@dataclass
class StartResult:
    ok: bool
    error: Optional[str] = None


class ServerHandle:
    def __init__(self, name: str, path: str, port: int, viewer_path: str, python_path: str):
        self.name = name
        self.path = path
        self.port = port
        self.viewer_path = viewer_path
        self.python_path = python_path
        self.process: Optional[subprocess.Popen] = None
        self.started_at: float = 0.0
        self.last_error: Optional[str] = None
        self._stderr_path: Optional[str] = None

    def is_running(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def start(self) -> StartResult:
        if self.is_running():
            return StartResult(ok=True)

        if not Path(self.viewer_path).is_file():
            self.last_error = f"Viewer path missing: {self.viewer_path}"
            return StartResult(ok=False, error=self.last_error)
        if not Path(self.path).is_dir():
            self.last_error = f"Folder missing: {self.path}"
            return StartResult(ok=False, error=self.last_error)

        cmd = [
            self.python_path,
            self.viewer_path,
            "--root",
            self.path,
            "--port",
            str(self.port),
        ]

        # Capture stderr to a temp file so we can show it in the tooltip on
        # crash, without risking a buffer-full hang on a long-running server.
        stderr_fd, self._stderr_path = tempfile.mkstemp(prefix="lfv-stderr-", suffix=".log")

        # When the launcher runs inside a py2app bundle, PYTHONHOME and
        # PYTHONPATH point at the bundle's embedded Python — which would
        # break a system python3 child (it'd look for `encodings` in the
        # bundle's site-packages and fatal-error). Strip them.
        env = {k: v for k, v in os.environ.items()
               if k not in ("PYTHONHOME", "PYTHONPATH", "PYTHONEXECUTABLE")}

        try:
            self.process = subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=stderr_fd,
                start_new_session=True,
                env=env,
            )
        except (OSError, ValueError) as e:
            self.last_error = f"Spawn failed: {e}"
            try:
                Path(self._stderr_path).unlink(missing_ok=True)
            except OSError:
                pass
            self._stderr_path = None
            return StartResult(ok=False, error=self.last_error)
        finally:
            try:
                os.close(stderr_fd)
            except OSError:
                pass
        self.started_at = time.time()

        # Small initial wait so a fast-failing spawn (e.g. "address in use")
        # can be detected via process.poll() before we accidentally connect to
        # whoever already owns that port.
        time.sleep(PORT_POLL_INTERVAL)

        deadline = time.time() + PORT_WAIT_SECONDS
        while time.time() < deadline:
            if self.process.poll() is not None:
                self._record_crash()
                return StartResult(ok=False, error=self.last_error)
            if self._port_open():
                # Confirm the spawned process is still the one listening:
                # poll once more to catch a near-simultaneous crash.
                time.sleep(PORT_POLL_INTERVAL)
                if self.process.poll() is not None:
                    self._record_crash()
                    return StartResult(ok=False, error=self.last_error)
                self.last_error = None
                return StartResult(ok=True)
            time.sleep(PORT_POLL_INTERVAL)

        self.last_error = "Port did not become ready within 2s"
        self._terminate_quietly()
        return StartResult(ok=False, error=self.last_error)

    def _record_crash(self) -> None:
        rc = self.process.returncode if self.process else "?"
        tail = self._read_stderr_tail()
        if tail:
            self.last_error = f"server.py exited (code {rc}): {tail}"
        else:
            self.last_error = f"server.py exited (code {rc})"
        self.process = None

    def _read_stderr_tail(self) -> str:
        if not self._stderr_path:
            return ""
        try:
            data = Path(self._stderr_path).read_bytes()
        except OSError:
            return ""
        if not data:
            return ""
        if len(data) > STDERR_TAIL_BYTES:
            data = data[-STDERR_TAIL_BYTES:]
        return data.decode("utf-8", errors="replace").strip()

    def _port_open(self) -> bool:
        try:
            with socket.create_connection(("127.0.0.1", self.port), timeout=0.2):
                return True
        except (OSError, socket.timeout):
            return False

    def stop(self) -> None:
        if self.process is None:
            self._cleanup_stderr()
            return
        if self.process.poll() is not None:
            self.process = None
            self._cleanup_stderr()
            return
        self.process.terminate()
        try:
            self.process.wait(timeout=STOP_GRACE_SECONDS)
        except subprocess.TimeoutExpired:
            self.process.kill()
            try:
                self.process.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                pass
        self.process = None
        self._cleanup_stderr()

    def _cleanup_stderr(self) -> None:
        if self._stderr_path:
            try:
                Path(self._stderr_path).unlink(missing_ok=True)
            except OSError:
                pass
            self._stderr_path = None

    def _terminate_quietly(self) -> None:
        if self.process is None:
            return
        try:
            self.process.terminate()
            self.process.wait(timeout=1.0)
        except (OSError, subprocess.TimeoutExpired):
            try:
                self.process.kill()
            except OSError:
                pass
        self.process = None

    def url(self) -> str:
        return f"http://localhost:{self.port}/_browser.html"
