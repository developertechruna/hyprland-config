"""Observador de eventos de Hyprland (socket2) para fullscreen y foco."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import threading
import time
from typing import Callable

from gi.repository import GLib


def detect_instance_signature() -> str:
    """Devuelve HYPRLAND_INSTANCE_SIGNATURE activo o lo detecta en XDG_RUNTIME_DIR."""
    sig = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE", "").strip()
    if sig:
        return sig
    runtime_dir = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    hypr_dir = os.path.join(runtime_dir, "hypr")
    if os.path.isdir(hypr_dir):
        entries = sorted(os.listdir(hypr_dir))
        if entries:
            return entries[0]
    return ""


def query_active_fullscreen(sig: str | None = None) -> bool:
    """Consulta a hyprctl si la ventana activa se encuentra en pantalla completa."""
    env = os.environ.copy()
    if sig:
        env["HYPRLAND_INSTANCE_SIGNATURE"] = sig
    try:
        out = subprocess.check_output(
            ["hyprctl", "activewindow", "-j"],
            env=env,
            stderr=subprocess.DEVNULL,
            timeout=1.5,
        ).decode("utf-8")
        data = json.loads(out) if out.strip() else {}
        return bool(data.get("fullscreen", 0))
    except Exception:
        return False


class HyprlandWatcher:
    """Escucha socket2 de Hyprland en segundo plano y notifica cambios de fullscreen."""

    _RELEVANT_EVENTS = (
        "fullscreen>>",
        "activewindowv2>>",
        "workspace>>",
        "focusedmon>>",
    )

    def __init__(self, on_fullscreen_changed: Callable[[bool], None]) -> None:
        self._on_fullscreen_changed = on_fullscreen_changed
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_fullscreen: bool | None = None
        self._pending_check = False
        self._lock = threading.Lock()
        self._sig = detect_instance_signature()

    def start(self) -> None:
        """Inicia la consulta inicial y el hilo de escucha de socket2."""
        if not self._sig:
            return
        self._schedule_check()
        self._thread = threading.Thread(
            target=self._listen_loop,
            name="HyprlandSocket2Watcher",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        """Detiene el hilo de escucha."""
        self._stop_event.set()

    def _schedule_check(self) -> None:
        with self._lock:
            if self._pending_check:
                return
            self._pending_check = True
        GLib.timeout_add(60, self._run_check)

    def _run_check(self) -> bool:
        with self._lock:
            self._pending_check = False
        is_fs = query_active_fullscreen(self._sig)
        if is_fs != self._last_fullscreen:
            self._last_fullscreen = is_fs
            self._on_fullscreen_changed(is_fs)
        return False

    def _listen_loop(self) -> None:
        runtime_dir = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
        sock_path = os.path.join(runtime_dir, "hypr", self._sig, ".socket2.sock")

        while not self._stop_event.is_set():
            if not os.path.exists(sock_path):
                time.sleep(2.0)
                continue
            try:
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
                    sock.settimeout(5.0)
                    sock.connect(sock_path)
                    buf = ""
                    while not self._stop_event.is_set():
                        try:
                            chunk = sock.recv(4096)
                            if not chunk:
                                break
                            buf += chunk.decode("utf-8", errors="ignore")
                            while "\n" in buf:
                                line, buf = buf.split("\n", 1)
                                if line.startswith(self._RELEVANT_EVENTS):
                                    self._schedule_check()
                        except socket.timeout:
                            continue
            except Exception:
                time.sleep(2.0)
