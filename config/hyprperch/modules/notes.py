"""Módulo Notas rápidas con autoguardado en Markdown."""

from __future__ import annotations

from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk

from services.i18n import tr

NOTES_FILE = Path.home() / ".local" / "share" / "hyprperch" / "notes.md"


class NotesModule(Gtk.Box):
    """Bloc de notas ligero con autoguardado cada 400 ms tras editar."""

    def __init__(self) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self._save_timer_id = 0
        self._build_ui()
        self._load_notes()

    def _build_ui(self) -> None:
        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        title = Gtk.Label(label=tr("notes_title"))
        title.set_xalign(0.0)
        title.set_hexpand(True)
        title.add_css_class("music-artist")

        self._lbl_status = Gtk.Label(label=tr("notes_autosave"))
        self._lbl_status.add_css_class("section-muted")

        hdr.append(title)
        hdr.append(self._lbl_status)
        self.append(hdr)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_min_content_height(155)
        scrolled.set_max_content_height(215)

        self._view = Gtk.TextView()
        self._view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self._view.add_css_class("notes-view")
        self._buffer = self._view.get_buffer()
        self._buffer.connect("changed", lambda *_: self._schedule_save())

        scrolled.set_child(self._view)
        self.append(scrolled)

    def _load_notes(self) -> None:
        try:
            if NOTES_FILE.is_file():
                self._buffer.set_text(NOTES_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass

    def _schedule_save(self) -> None:
        self._lbl_status.set_text(tr("notes_editing"))
        if self._save_timer_id:
            GLib.source_remove(self._save_timer_id)
        self._save_timer_id = GLib.timeout_add(400, self._flush_save)

    def _flush_save(self) -> bool:
        self._save_timer_id = 0
        start, end = self._buffer.get_bounds()
        text = self._buffer.get_text(start, end, True)
        try:
            NOTES_FILE.parent.mkdir(parents=True, exist_ok=True)
            NOTES_FILE.write_text(text, encoding="utf-8")
            self._lbl_status.set_text(tr("notes_saved"))
        except Exception:
            self._lbl_status.set_text(tr("notes_error"))
        return False
