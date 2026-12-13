"""Módulo File Shelf: estante temporal Drag & Drop (Copy / Move / Clear)."""

from __future__ import annotations

import json
import os
import threading
import urllib.parse
from pathlib import Path
from typing import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, GObject, Gtk, Pango

from services.i18n import tr

SHELF_STORE = Path.home() / ".local" / "share" / "hyprperch" / "shelf.json"
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".svg", ".ico"}
ALL_DROP_ACTIONS = Gdk.DragAction.COPY | Gdk.DragAction.MOVE | Gdk.DragAction.LINK


def _icon_for_path(path: str) -> str:
    p = Path(path)
    if p.is_dir():
        return "󰉋"
    ext = p.suffix.lower()
    if ext in IMAGE_EXTS:
        return "󰋩"
    if ext == ".pdf":
        return "󰈦"
    if ext in {".zip", ".tar", ".gz", ".xz", ".7z", ".rar"}:
        return "󰗄"
    if ext in {".mp3", ".flac", ".wav", ".ogg", ".m4a"}:
        return "󰎈"
    if ext in {".mp4", ".mkv", ".webm", ".avi"}:
        return "󰕧"
    if ext in {".py", ".js", ".ts", ".java", ".lua", ".sh", ".json", ".md"}:
        return "󰈮"
    return "󰈔"


def extract_paths_from_drop(value) -> list[str]:
    """Extrae rutas locales válidas desde Gdk.FileList, Gio.File o text/uri-list."""
    paths: list[str] = []
    if value is None:
        return paths

    def _add_path(p: str | None) -> None:
        if p and os.path.exists(p) and p not in paths:
            paths.append(p)

    if isinstance(value, Gio.File):
        _add_path(value.get_path())
    elif hasattr(value, "get_files"):
        for gf in value.get_files():
            _add_path(gf.get_path())
    elif isinstance(value, (list, tuple)):
        for item in value:
            if isinstance(item, Gio.File):
                _add_path(item.get_path())
            elif isinstance(item, str):
                _add_path(item)
    elif isinstance(value, str):
        for raw_line in value.splitlines():
            line = raw_line.strip().rstrip("\x00")
            if not line or line.startswith("#"):
                continue
            if line.startswith("file://"):
                try:
                    _add_path(Gio.File.new_for_uri(line).get_path())
                except Exception:
                    parsed = urllib.parse.urlparse(line)
                    _add_path(urllib.parse.unquote(parsed.path))
            else:
                _add_path(line)

    return paths


def make_file_drop_target(on_paths: Callable[[list[str]], bool]) -> Gtk.DropTarget:
    """Crea un Gtk.DropTarget compatible con Thunar/GTK3 y GTK4 (FileList + GFile + URI string)."""
    drop = Gtk.DropTarget(actions=ALL_DROP_ACTIONS)
    drop.set_preload(True)
    drop.set_gtypes([Gdk.FileList, Gio.File, GObject.TYPE_STRING])

    def _handle_drop(_target, value, _x: float, _y: float) -> bool:
        paths = extract_paths_from_drop(value)
        if not paths:
            return False
        return bool(on_paths(paths))

    drop.connect("drop", _handle_drop)
    return drop


class ShelfModule(Gtk.Box):
    """Estante temporal para arrastrar archivos dentro y fuera de la isla."""

    def __init__(
        self,
        on_count_changed: Callable[[int], None],
        on_drag_state: Callable[[bool], None],
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self._on_count_changed = on_count_changed
        self._on_drag_state = on_drag_state
        self._items: list[str] = []
        self._mode: str = "copy"  # "copy" | "move"

        self._build_ui()
        self._load_state()

    def _build_ui(self) -> None:
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._lbl_count = Gtk.Label(label=tr("shelf_count", n=0))
        self._lbl_count.set_xalign(0.0)
        self._lbl_count.set_hexpand(True)
        self._lbl_count.add_css_class("music-artist")
        header.append(self._lbl_count)

        self._btn_copy = Gtk.Button(label=tr("shelf_copy"))
        self._btn_copy.add_css_class("icon-btn")
        self._btn_copy.add_css_class("accent")
        self._btn_copy.connect("clicked", lambda *_: self._set_mode("copy"))

        self._btn_move = Gtk.Button(label=tr("shelf_move"))
        self._btn_move.add_css_class("icon-btn")
        self._btn_move.connect("clicked", lambda *_: self._set_mode("move"))

        self._btn_clear = Gtk.Button(label=tr("shelf_clear"))
        self._btn_clear.add_css_class("icon-btn")
        self._btn_clear.add_css_class("danger")
        self._btn_clear.connect("clicked", lambda *_: self.clear())

        header.append(self._btn_copy)
        header.append(self._btn_move)
        header.append(self._btn_clear)
        self.append(header)

        # Zona de contenido / drop
        self._stack = Gtk.Stack()
        self._stack.set_vhomogeneous(False)

        self._empty_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self._empty_box.add_css_class("shelf-dropzone")
        self._empty_box.set_valign(Gtk.Align.CENTER)
        lbl_icon = Gtk.Label(label="󰆓")
        lbl_icon.add_css_class("pill-media-dot")
        lbl_hint = Gtk.Label(label=tr("shelf_empty_hint"))
        lbl_hint.add_css_class("section-muted")
        self._empty_box.append(lbl_icon)
        self._empty_box.append(lbl_hint)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_min_content_height(130)
        scrolled.set_max_content_height(210)

        self._flow = Gtk.FlowBox()
        self._flow.set_selection_mode(Gtk.SelectionMode.NONE)
        self._flow.set_max_children_per_line(4)
        self._flow.set_min_children_per_line(2)
        self._flow.set_column_spacing(8)
        self._flow.set_row_spacing(8)
        scrolled.set_child(self._flow)

        self._stack.add_named(self._empty_box, "empty")
        self._stack.add_named(scrolled, "grid")
        self.append(self._stack)

        # DropTarget en todo el módulo
        self.add_controller(make_file_drop_target(self._on_paths_dropped))

    def _set_mode(self, mode: str) -> None:
        self._mode = mode
        if mode == "copy":
            self._btn_copy.add_css_class("accent")
            self._btn_move.remove_css_class("accent")
        else:
            self._btn_move.add_css_class("accent")
            self._btn_copy.remove_css_class("accent")
        self._save_state()
        self._rebuild_grid()

    def _on_paths_dropped(self, paths: list[str]) -> bool:
        self.add_files(paths)
        return True

    def add_files(self, paths: list[str]) -> None:
        changed = False
        for p in paths:
            if p and os.path.exists(p) and p not in self._items:
                self._items.append(p)
                changed = True
        if changed:
            self._save_state()
            self._rebuild_grid()

    def remove_file(self, path: str) -> None:
        if path in self._items:
            self._items.remove(path)
            self._save_state()
            self._rebuild_grid()

    def clear(self) -> None:
        self._items.clear()
        self._save_state()
        self._rebuild_grid()

    def _load_state(self) -> None:
        try:
            if SHELF_STORE.is_file():
                data = json.loads(SHELF_STORE.read_text(encoding="utf-8"))
                self._mode = data.get("mode", "copy") if data.get("mode") in ("copy", "move") else "copy"
                self._items = [p for p in data.get("items", []) if isinstance(p, str) and os.path.exists(p)]
        except Exception:
            self._items = []
        self._set_mode(self._mode)

    def _save_state(self) -> None:
        try:
            SHELF_STORE.parent.mkdir(parents=True, exist_ok=True)
            SHELF_STORE.write_text(
                json.dumps({"mode": self._mode, "items": self._items}, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

    def _rebuild_grid(self) -> None:
        # Limpiar hijos existentes
        while child := self._flow.get_first_child():
            self._flow.remove(child)

        # Filtrar inexistentes
        self._items = [p for p in self._items if os.path.exists(p)]
        count = len(self._items)
        self._lbl_count.set_text(tr("shelf_count", n=count))
        self._on_count_changed(count)

        if count == 0:
            self._stack.set_visible_child_name("empty")
            return

        self._stack.set_visible_child_name("grid")
        for path in self._items:
            self._flow.append(self._make_tile(path))

    def _make_tile(self, path: str) -> Gtk.Box:
        tile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        tile.add_css_class("shelf-tile")
        tile.set_tooltip_text(path)

        top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        spacer = Gtk.Box()
        spacer.set_hexpand(True)
        btn_rm = Gtk.Button(label="✕")
        btn_rm.add_css_class("shelf-remove")
        btn_rm.connect("clicked", lambda *_, p=path: self.remove_file(p))
        top_row.append(spacer)
        top_row.append(btn_rm)
        tile.append(top_row)

        preview_box = Gtk.Box()
        preview_box.set_halign(Gtk.Align.CENTER)
        preview_box.set_valign(Gtk.Align.CENTER)
        preview_box.set_size_request(52, 42)

        ext = Path(path).suffix.lower()
        if ext in IMAGE_EXTS and os.path.isfile(path):
            pic = Gtk.Picture()
            pic.set_size_request(52, 42)
            pic.set_content_fit(Gtk.ContentFit.COVER)
            preview_box.append(pic)
            self._load_thumb_async(path, pic)
        else:
            lbl = Gtk.Label(label=_icon_for_path(path))
            lbl.add_css_class("pill-media-dot")
            preview_box.append(lbl)

        tile.append(preview_box)

        name_lbl = Gtk.Label(label=Path(path).name)
        name_lbl.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        name_lbl.set_max_width_chars(14)
        name_lbl.add_css_class("shelf-name")
        tile.append(name_lbl)

        # DragSource de salida (Gdk.FileList + text/uri-list)
        drag = Gtk.DragSource.new()
        actions = (
            Gdk.DragAction.MOVE | Gdk.DragAction.COPY
            if self._mode == "move"
            else Gdk.DragAction.COPY
        )
        drag.set_actions(actions)
        drag.connect("prepare", lambda _src, _x, _y, p=path: self._on_drag_prepare(p))
        drag.connect("drag-begin", lambda *_: self._on_drag_state(True))
        drag.connect("drag-end", lambda _src, _d, delete_data, p=path: self._on_drag_end(p, delete_data))
        tile.add_controller(drag)

        return tile

    def _on_drag_prepare(self, path: str) -> Gdk.ContentProvider | None:
        if not os.path.exists(path):
            return None
        gfile = Gio.File.new_for_path(path)
        file_list = Gdk.FileList.new_from_list([gfile])
        uri_bytes = GLib.Bytes.new((gfile.get_uri() + "\r\n").encode("utf-8"))
        return Gdk.ContentProvider.new_union([
            Gdk.ContentProvider.new_for_value(file_list),
            Gdk.ContentProvider.new_for_bytes("text/uri-list", uri_bytes),
        ])

    def _on_drag_end(self, path: str, delete_data: bool) -> None:
        self._on_drag_state(False)
        if self._mode == "move" and (delete_data or not os.path.exists(path)):
            self.remove_file(path)
        elif not os.path.exists(path):
            self.remove_file(path)

    def _load_thumb_async(self, path: str, pic: Gtk.Picture) -> None:
        def _worker() -> None:
            try:
                pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, 96, 78, True)
                tex = Gdk.Texture.new_for_pixbuf(pb)
                GLib.idle_add(pic.set_paintable, tex)
            except Exception:
                pass

        threading.Thread(target=_worker, name="ShelfThumb", daemon=True).start()
