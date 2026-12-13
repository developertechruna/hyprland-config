"""Punto de entrada de HyprPerch."""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Garantizar imports relativos al directorio config/hyprperch
sys.path.insert(0, str(Path(__file__).resolve().parent))

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")
from gi.repository import Gio, Gtk, Gtk4LayerShell

from island_window import IslandWindow

PID_FILE = Path(f"/tmp/hyprperch_{os.environ.get('USER', 'user')}.pid")


class HyprPerchApp(Gtk.Application):
    """Aplicación GTK4 principal de HyprPerch."""

    def __init__(self) -> None:
        super().__init__(
            application_id="dev.desktop.HyprPerch",
            flags=Gio.ApplicationFlags.NON_UNIQUE,
        )
        self._win: IslandWindow | None = None

    def do_activate(self) -> None:
        if self._win is None:
            if not Gtk4LayerShell.is_supported():
                print(
                    "ERROR: gtk4-layer-shell no está activo (ejecuta vía bin/hyprperch con LD_PRELOAD).",
                    file=sys.stderr,
                )
                self.quit()
                return
            self._win = IslandWindow(self)
        self._win.present()


def main() -> int:
    PID_FILE.write_text(str(os.getpid()), encoding="utf-8")
    app = HyprPerchApp()
    try:
        return app.run(sys.argv)
    finally:
        try:
            if PID_FILE.is_file() and PID_FILE.read_text(encoding="utf-8").strip() == str(os.getpid()):
                PID_FILE.unlink()
        except Exception:
            pass


if __name__ == "__main__":
    raise SystemExit(main())
