"""Módulo Portapapeles visual integrado con cliphist y wl-copy."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, Pango

PINS_STORE = Path.home() / ".local" / "share" / "hyprperch" / "clipboard_pins.json"


class ClipboardModule(Gtk.Box):
    """Muestra historial de cliphist con búsqueda en vivo, fijado y copia rápida."""

    def __init__(self, on_copied: callable | None = None) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self._on_copied = on_copied
        self._pins: list[str] = []
        self._history: list[tuple[str, str]] = []  # (cliphist_id, preview)

        self._load_pins()
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._search = Gtk.SearchEntry()
        self._search.set_placeholder_text("Buscar en portapapeles...")
        self._search.set_hexpand(True)
        self._search.add_css_class("dark-entry")
        self._search.connect("search-changed", lambda *_: self._render_list())

        btn_ref = Gtk.Button(label="󰑐")
        btn_ref.add_css_class("icon-btn")
        btn_ref.set_tooltip_text("Actualizar historial")
        btn_ref.connect("clicked", lambda *_: self.refresh())

        btn_wipe = Gtk.Button(label="󰃢")
        btn_wipe.add_css_class("icon-btn")
        btn_wipe.add_css_class("danger")
        btn_wipe.set_tooltip_text("Limpiar historial (conserva fijados)")
        btn_wipe.connect("clicked", lambda *_: self._wipe_history())

        top.append(self._search)
        top.append(btn_ref)
        top.append(btn_wipe)
        self.append(top)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_min_content_height(155)
        scrolled.set_max_content_height(215)

        self._list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        scrolled.set_child(self._list_box)
        self.append(scrolled)

    def refresh(self) -> None:
        self._history.clear()
        try:
            out = subprocess.check_output(
                ["cliphist", "list"],
                stderr=subprocess.DEVNULL,
                timeout=1.5,
            ).decode("utf-8", errors="replace")
            for line in out.splitlines()[:45]:
                if "\t" in line:
                    cid, _, preview = line.partition("\t")
                    self._history.append((cid, preview.strip()))
        except Exception:
            pass
        self._render_list()

    def _render_list(self) -> None:
        while child := self._list_box.get_first_child():
            self._list_box.remove(child)

        query = self._search.get_text().strip().lower()
        shown = 0

        # Fijados primero
        for text in self._pins:
            if query and query not in text.lower():
                continue
            self._list_box.append(self._make_row(text.replace("\n", " "), text, None, pinned=True))
            shown += 1

        for cid, preview in self._history:
            if query and query not in preview.lower():
                continue
            self._list_box.append(self._make_row(preview, None, cid, pinned=False))
            shown += 1

        if shown == 0:
            lbl = Gtk.Label(label="No hay elementos en el portapapeles")
            lbl.add_css_class("section-muted")
            lbl.set_margin_top(18)
            self._list_box.append(lbl)

    def _make_row(self, preview: str, raw_text: str | None, cid: str | None, pinned: bool) -> Gtk.Box:
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        row.add_css_class("clip-row")

        btn_copy = Gtk.Button()
        btn_copy.add_css_class("shelf-remove")
        btn_copy.set_hexpand(True)
        lbl = Gtk.Label(label=preview or "[Contenido binario]")
        lbl.set_xalign(0.0)
        lbl.set_ellipsize(Pango.EllipsizeMode.END)
        lbl.set_max_width_chars(44)
        btn_copy.set_child(lbl)
        btn_copy.connect("clicked", lambda *_, rt=raw_text, c=cid: self._copy_item(rt, c))

        btn_pin = Gtk.Button(label="󰐃" if pinned else "󰤱")
        btn_pin.add_css_class("shelf-remove")
        if pinned:
            btn_pin.add_css_class("pin-btn")
            btn_pin.add_css_class("pinned")
        btn_pin.connect("clicked", lambda *_, rt=raw_text, c=cid, p=pinned: self._toggle_pin(rt, c, p))

        row.append(btn_copy)
        row.append(btn_pin)
        return row

    def _decode_cliphist(self, cid: str) -> bytes:
        return subprocess.check_output(
            ["cliphist", "decode", cid],
            stderr=subprocess.DEVNULL,
            timeout=1.5,
        )

    def _copy_item(self, raw_text: str | None, cid: str | None) -> None:
        try:
            payload = raw_text.encode("utf-8") if raw_text is not None else self._decode_cliphist(cid or "")
            proc = subprocess.Popen(
                ["wl-copy"],
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            proc.communicate(input=payload, timeout=1.5)
            if self._on_copied:
                self._on_copied("📋 Copiado al portapapeles")
        except Exception:
            pass

    def _toggle_pin(self, raw_text: str | None, cid: str | None, currently_pinned: bool) -> None:
        if currently_pinned and raw_text in self._pins:
            self._pins.remove(raw_text)
        elif not currently_pinned and cid is not None:
            try:
                text = self._decode_cliphist(cid).decode("utf-8", errors="replace")
                if text and text not in self._pins:
                    self._pins.insert(0, text)
            except Exception:
                return
        self._save_pins()
        self._render_list()

    def _wipe_history(self) -> None:
        try:
            subprocess.run(["cliphist", "wipe"], stderr=subprocess.DEVNULL, check=False, timeout=1.5)
        except Exception:
            pass
        self.refresh()

    def _load_pins(self) -> None:
        try:
            if PINS_STORE.is_file():
                data = json.loads(PINS_STORE.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    self._pins = [s for s in data if isinstance(s, str)]
        except Exception:
            self._pins = []

    def _save_pins(self) -> None:
        try:
            PINS_STORE.parent.mkdir(parents=True, exist_ok=True)
            PINS_STORE.write_text(
                json.dumps(self._pins, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except Exception:
            pass
