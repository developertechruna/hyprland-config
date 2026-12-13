"""Módulo Tools: capturas, grabador de pantalla (wf-recorder/Kooha), recientes y conversor."""

from __future__ import annotations

import os
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango

from modules.shelf import make_file_drop_target
from services.converter import convert_file_async, get_target_formats
from services.i18n import tr
from services.recorder import RECORDINGS_DIR, SCREENSHOTS_DIR, CaptureService


def _open_path(path: str | Path) -> None:
    try:
        subprocess.Popen(
            ["xdg-open", str(path)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except Exception:
        pass


class ToolsModule(Gtk.Box):
    """Pestaña Tools con capturas, grabación de pantalla, miniaturas y conversor de archivos."""

    def __init__(
        self,
        collapse_island_cb: Callable[[], None],
        show_osd_cb: Callable[[str, float], None],
        on_drag_state_cb: Callable[[bool], None],
        on_rec_badge_cb: Callable[[bool, int], None],
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.set_homogeneous(True)
        self.set_hexpand(True)

        self._collapse_island = collapse_island_cb
        self._show_osd = show_osd_cb
        self._on_drag_state = on_drag_state_cb
        self._on_rec_badge = on_rec_badge_cb

        self._with_audio = True
        self._conv_src: str | None = None
        self._conv_busy = False
        self._conv_out: str | None = None
        self._capture = CaptureService(self._on_capture_state)

        self._build_left_card()
        self._build_right_card()
        self.refresh_thumbnails()

    # ------------------------------------------------------------------
    # Tarjeta izquierda: Screenshot + Grabación + Miniaturas recientes
    # ------------------------------------------------------------------
    def _build_left_card(self) -> None:
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        card.add_css_class("tool-card")
        card.set_hexpand(True)

        # Cabecera Screenshot
        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        lbl_title = Gtk.Label(label=tr("tools_screenshot"))
        lbl_title.add_css_class("tool-card-title")
        lbl_title.set_xalign(0)

        spacer = Gtk.Box()
        spacer.set_hexpand(True)

        lbl_sc = Gtk.Label(label="Super+S")
        lbl_sc.add_css_class("tool-shortcut")

        btn_dir = Gtk.Button(label="󰉋")
        btn_dir.add_css_class("tool-folder-btn")
        btn_dir.set_tooltip_text(tr("tools_open_shots"))
        btn_dir.connect(
            "clicked",
            lambda *_: (SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True), _open_path(SCREENSHOTS_DIR)),
        )

        hdr.append(lbl_title)
        hdr.append(spacer)
        hdr.append(lbl_sc)
        hdr.append(btn_dir)
        card.append(hdr)

        # Botones Area / Screen
        cap_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        cap_row.set_homogeneous(True)

        btn_area = Gtk.Button(label=tr("tools_area"))
        btn_area.add_css_class("tool-pill-btn")
        btn_area.set_tooltip_text(tr("tools_area_tip"))
        btn_area.connect("clicked", lambda *_: self._take_shot("area", edit=False))
        area_rc = Gtk.GestureClick.new()
        area_rc.set_button(3)
        area_rc.connect("pressed", lambda *_: self._take_shot("area", edit=True))
        btn_area.add_controller(area_rc)

        btn_screen = Gtk.Button(label=tr("tools_screen"))
        btn_screen.add_css_class("tool-pill-btn")
        btn_screen.set_tooltip_text(tr("tools_screen_tip"))
        btn_screen.connect("clicked", lambda *_: self._take_shot("screen", edit=False))

        cap_row.append(btn_area)
        cap_row.append(btn_screen)
        card.append(cap_row)

        # Sección Grabación de pantalla
        rec_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        lbl_rec = Gtk.Label(label=tr("tools_record_hdr"))
        lbl_rec.add_css_class("tool-sub-title")
        lbl_rec.set_xalign(0)

        rec_spacer = Gtk.Box()
        rec_spacer.set_hexpand(True)

        self._btn_audio = Gtk.ToggleButton(label="󰕾")
        self._btn_audio.add_css_class("tool-mini-toggle")
        self._btn_audio.set_active(True)
        self._btn_audio.set_tooltip_text(tr("tools_audio_tip"))
        self._btn_audio.connect("toggled", self._on_audio_toggled)

        btn_rec_dir = Gtk.Button(label="󰉋")
        btn_rec_dir.add_css_class("tool-folder-btn")
        btn_rec_dir.set_tooltip_text(tr("tools_open_recs"))
        btn_rec_dir.connect(
            "clicked",
            lambda *_: (RECORDINGS_DIR.mkdir(parents=True, exist_ok=True), _open_path(RECORDINGS_DIR)),
        )

        rec_hdr.append(lbl_rec)
        rec_hdr.append(rec_spacer)
        rec_hdr.append(self._btn_audio)
        rec_hdr.append(btn_rec_dir)
        card.append(rec_hdr)

        self._rec_stack = Gtk.Stack()
        self._rec_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self._rec_stack.set_transition_duration(100)

        rec_idle = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        rec_idle.set_homogeneous(True)

        btn_rec_area = Gtk.Button(label=tr("tools_rec_area"))
        btn_rec_area.add_css_class("tool-pill-btn")
        btn_rec_area.add_css_class("rec-btn")
        btn_rec_area.set_tooltip_text(tr("tools_rec_area_tip"))
        btn_rec_area.connect("clicked", lambda *_: self._start_rec("area"))

        btn_rec_screen = Gtk.Button(label=tr("tools_rec_screen"))
        btn_rec_screen.add_css_class("tool-pill-btn")
        btn_rec_screen.add_css_class("rec-btn")
        btn_rec_screen.set_tooltip_text(tr("tools_rec_screen_tip"))
        btn_rec_screen.connect("clicked", lambda *_: self._start_rec("screen"))

        rec_idle.append(btn_rec_area)
        rec_idle.append(btn_rec_screen)

        self._btn_rec_stop = Gtk.Button(label=tr("tools_rec_stop", mm=0, ss=0))
        self._btn_rec_stop.add_css_class("tool-pill-btn")
        self._btn_rec_stop.add_css_class("rec-active")
        self._btn_rec_stop.connect("clicked", lambda *_: self.stop_recording())

        self._rec_stack.add_named(rec_idle, "idle")
        self._rec_stack.add_named(self._btn_rec_stop, "recording")
        self._rec_stack.set_visible_child_name("idle")
        card.append(self._rec_stack)

        # Galería de 2 capturas/grabaciones recientes
        self._thumbs_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._thumbs_row.set_homogeneous(True)
        card.append(self._thumbs_row)

        self.append(card)

    def _on_audio_toggled(self, btn: Gtk.ToggleButton) -> None:
        self._with_audio = btn.get_active()
        btn.set_label("󰕾" if self._with_audio else "󰖁")

    def _take_shot(self, mode: str, edit: bool) -> None:
        self._capture.take_screenshot(mode, edit, self._collapse_island, self._on_shot_done)

    def _on_shot_done(self, out_path: str | None) -> None:
        if out_path:
            self.refresh_thumbnails()
            self._show_osd(tr("tools_osd_shot"), 2.4)

    def _start_rec(self, mode: str) -> None:
        self._capture.start_recording(mode, self._with_audio, self._collapse_island)

    def stop_recording(self) -> None:
        self._capture.stop_recording()

    def _on_capture_state(self, active: bool, elapsed: int, saved_path: str | None) -> None:
        if active:
            mm, ss = elapsed // 60, elapsed % 60
            self._btn_rec_stop.set_label(tr("tools_rec_stop", mm=mm, ss=ss))
            self._rec_stack.set_visible_child_name("recording")
        else:
            self._btn_rec_stop.set_label(tr("tools_rec_stop", mm=0, ss=0))
            self._rec_stack.set_visible_child_name("idle")
            if saved_path:
                self.refresh_thumbnails()
                self._show_osd(tr("tools_osd_rec"), 2.6)
        self._on_rec_badge(active, elapsed)

    def refresh_thumbnails(self) -> None:
        """Recarga en segundo plano las 2 miniaturas más recientes."""
        threading.Thread(target=self._load_thumbs_worker, daemon=True).start()

    def _load_thumbs_worker(self) -> None:
        items = self._capture.list_recent_captures(limit=2)
        GLib.idle_add(self._render_thumbnails, items)

    def _render_thumbnails(self, items: list[tuple[str, str, bool]]) -> bool:
        while child := self._thumbs_row.get_first_child():
            self._thumbs_row.remove(child)

        for idx in range(2):
            if idx < len(items):
                file_path, preview_path, is_video = items[idx]
                self._thumbs_row.append(self._make_thumb_slot(file_path, preview_path, is_video))
            else:
                empty = Gtk.Box()
                empty.add_css_class("thumb-slot")
                empty.add_css_class("thumb-empty")
                empty.set_size_request(110, 56)
                lbl = Gtk.Label(label="󰄀" if idx == 0 else "󰕧")
                lbl.add_css_class("tool-shortcut")
                lbl.set_hexpand(True)
                lbl.set_vexpand(True)
                empty.append(lbl)
                self._thumbs_row.append(empty)
        return False

    def _make_thumb_slot(self, file_path: str, preview_path: str, is_video: bool) -> Gtk.Widget:
        overlay = Gtk.Overlay()
        overlay.add_css_class("thumb-slot")
        overlay.set_overflow(Gtk.Overflow.HIDDEN)
        overlay.set_size_request(110, 56)
        overlay.set_tooltip_text(tr("tools_thumb_tip", name=Path(file_path).name))

        if preview_path and Path(preview_path).is_file():
            pic = Gtk.Picture()
            pic.set_content_fit(Gtk.ContentFit.COVER)
            pic.set_size_request(110, 56)
            try:
                pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(preview_path, 220, 112, False)
                pic.set_paintable(Gdk.Texture.new_for_pixbuf(pb))
            except Exception:
                pass
            overlay.set_child(pic)
        else:
            fallback = Gtk.Label(label="󰕧" if is_video else "󰋩")
            fallback.add_css_class("pill-media-dot")
            overlay.set_child(fallback)

        if is_video:
            badge = Gtk.Label(label="󰕧")
            badge.add_css_class("thumb-video-badge")
            badge.set_halign(Gtk.Align.END)
            badge.set_valign(Gtk.Align.END)
            badge.set_margin_end(4)
            badge.set_margin_bottom(4)
            overlay.add_overlay(badge)

        click = Gtk.GestureClick.new()
        click.set_button(1)
        click.connect("released", lambda *_, p=file_path: (self._collapse_island(), _open_path(p)))
        overlay.add_controller(click)

        drag = Gtk.DragSource.new()
        drag.set_actions(Gdk.DragAction.COPY)
        drag.connect("prepare", lambda _src, _x, _y, p=file_path: self._on_thumb_drag_prepare(p))
        drag.connect("drag-begin", lambda *_: self._on_drag_state(True))
        drag.connect("drag-end", lambda *_: self._on_drag_state(False))
        overlay.add_controller(drag)

        return overlay

    def _on_thumb_drag_prepare(self, path: str) -> Gdk.ContentProvider | None:
        if not os.path.exists(path):
            return None
        gfile = Gio.File.new_for_path(path)
        file_list = Gdk.FileList.new_from_list([gfile])
        uri_bytes = GLib.Bytes.new((gfile.get_uri() + "\r\n").encode("utf-8"))
        return Gdk.ContentProvider.new_union([
            Gdk.ContentProvider.new_for_value(file_list),
            Gdk.ContentProvider.new_for_bytes("text/uri-list", uri_bytes),
        ])

    # ------------------------------------------------------------------
    # Tarjeta derecha: Convert files
    # ------------------------------------------------------------------
    def _build_right_card(self) -> None:
        self._conv_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        self._conv_card.add_css_class("tool-card")
        self._conv_card.set_hexpand(True)

        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        lbl_title = Gtk.Label(label=tr("tools_convert"))
        lbl_title.add_css_class("tool-card-title")
        lbl_title.set_xalign(0)

        spacer = Gtk.Box()
        spacer.set_hexpand(True)

        self._btn_conv_clear = Gtk.Button(label="✕")
        self._btn_conv_clear.add_css_class("tool-folder-btn")
        self._btn_conv_clear.set_visible(False)
        self._btn_conv_clear.set_tooltip_text(tr("tools_clear_file"))
        self._btn_conv_clear.connect("clicked", lambda *_: self._clear_conv_file())

        hdr.append(lbl_title)
        hdr.append(spacer)
        hdr.append(self._btn_conv_clear)
        self._conv_card.append(hdr)

        # DropTarget directo en toda la tarjeta derecha + highlight con DropControllerMotion
        self._conv_card.add_controller(make_file_drop_target(self._on_conv_paths_dropped))
        conv_motion = Gtk.DropControllerMotion.new()
        conv_motion.connect("enter", lambda *_: self._conv_card.add_css_class("drop-hover"))
        conv_motion.connect("leave", lambda *_: self._conv_card.remove_css_class("drop-hover"))
        self._conv_card.add_controller(conv_motion)

        self._conv_stack = Gtk.Stack()
        self._conv_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self._conv_stack.set_transition_duration(100)
        self._conv_stack.set_vexpand(True)

        # Estado vacío
        empty_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        empty_box.add_css_class("convert-empty")
        empty_box.set_valign(Gtk.Align.CENTER)
        empty_box.set_vexpand(True)

        lbl_ico = Gtk.Label(label="󰈔")
        lbl_ico.add_css_class("pill-media-dot")
        lbl_hint = Gtk.Label(label=tr("tools_drop_hint"))
        lbl_hint.add_css_class("section-muted")

        btn_pick = Gtk.Button(label=tr("tools_pick_btn"))
        btn_pick.add_css_class("format-pill")
        btn_pick.set_halign(Gtk.Align.CENTER)
        btn_pick.connect("clicked", lambda *_: self._pick_conv_file())

        empty_box.append(lbl_ico)
        empty_box.append(lbl_hint)
        empty_box.append(btn_pick)

        # Estado archivo cargado
        loaded_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        loaded_box.set_vexpand(True)

        self._lbl_conv_name = Gtk.Label(label="")
        self._lbl_conv_name.add_css_class("convert-filename")
        self._lbl_conv_name.set_xalign(0)
        self._lbl_conv_name.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        self._lbl_conv_name.set_max_width_chars(24)

        self._btn_conv_status = Gtk.Button(label=tr("tools_make_it"))
        self._btn_conv_status.add_css_class("convert-sub")
        self._btn_conv_status.set_halign(Gtk.Align.START)
        self._btn_conv_status.connect("clicked", self._on_status_clicked)

        self._fmt_flow = Gtk.FlowBox()
        self._fmt_flow.set_selection_mode(Gtk.SelectionMode.NONE)
        self._fmt_flow.set_row_spacing(6)
        self._fmt_flow.set_column_spacing(6)
        self._fmt_flow.set_min_children_per_line(2)
        self._fmt_flow.set_max_children_per_line(4)
        self._fmt_flow.set_valign(Gtk.Align.START)

        loaded_box.append(self._lbl_conv_name)
        loaded_box.append(self._btn_conv_status)
        loaded_box.append(self._fmt_flow)

        self._conv_stack.add_named(empty_box, "empty")
        self._conv_stack.add_named(loaded_box, "loaded")
        self._conv_stack.set_visible_child_name("empty")
        self._conv_card.append(self._conv_stack)

        self.append(self._conv_card)

    def _on_conv_paths_dropped(self, paths: list[str]) -> bool:
        self._conv_card.remove_css_class("drop-hover")
        for p in paths:
            if os.path.isfile(p):
                self.load_file(p)
                return True
        return False

    def _pick_conv_file(self) -> None:
        dialog = Gtk.FileDialog()
        dialog.set_title(tr("tools_pick_title"))
        self._on_drag_state(True)
        # No pasar la ventana layer-shell como parent (zxdg_exporter_v2 desconecta Wayland)
        dialog.open(None, None, self._on_file_picked)

    def _on_file_picked(self, dialog: Gtk.FileDialog, result) -> None:
        self._on_drag_state(False)
        try:
            gfile = dialog.open_finish(result)
            if gfile:
                path = gfile.get_path()
                if path and os.path.isfile(path):
                    self.load_file(path)
        except Exception:
            pass

    def load_file(self, path: str) -> None:
        self._conv_src = path
        self._conv_out = None
        self._conv_busy = False

        p = Path(path)
        self._lbl_conv_name.set_text(p.name)
        self._lbl_conv_name.set_tooltip_text(path)
        self._btn_conv_clear.set_visible(True)

        while child := self._fmt_flow.get_first_child():
            self._fmt_flow.remove(child)

        formats = get_target_formats(path)
        if not formats:
            self._btn_conv_status.set_label(tr("tools_no_formats"))
        else:
            self._btn_conv_status.set_label(tr("tools_make_it"))
            for fmt in formats:
                btn = Gtk.Button(label=fmt)
                btn.add_css_class("format-pill")
                btn.connect("clicked", lambda *_, f=fmt: self._run_convert(f))
                self._fmt_flow.append(btn)

        self._conv_stack.set_visible_child_name("loaded")

    def _clear_conv_file(self) -> None:
        if self._conv_busy:
            return
        self._conv_src = None
        self._conv_out = None
        self._btn_conv_clear.set_visible(False)
        self._conv_stack.set_visible_child_name("empty")

    def _run_convert(self, target_fmt: str) -> None:
        if self._conv_busy or not self._conv_src:
            return
        self._conv_busy = True
        self._conv_out = None
        self._btn_conv_status.set_label(tr("tools_converting", fmt=target_fmt))
        self._set_format_buttons_sensitive(False)
        convert_file_async(self._conv_src, target_fmt, self._on_convert_done)

    def _on_convert_done(self, ok: bool, payload: str) -> None:
        self._conv_busy = False
        self._set_format_buttons_sensitive(True)
        if ok:
            self._conv_out = payload
            out_name = Path(payload).name
            self._btn_conv_status.set_label(f"✓ {out_name}")
            self._btn_conv_status.set_tooltip_text(tr("tools_open_output_tip", path=payload))
            self._show_osd(f"✓ {out_name}", 2.6)
        else:
            self._conv_out = None
            short_err = payload.splitlines()[0][:38] if payload else tr("tools_convert_err")
            self._btn_conv_status.set_label(f"✕ {short_err}")

    def _set_format_buttons_sensitive(self, sensitive: bool) -> None:
        child = self._fmt_flow.get_first_child()
        while child is not None:
            btn = child.get_child() if isinstance(child, Gtk.FlowBoxChild) else child
            if btn is not None:
                btn.set_sensitive(sensitive)
            child = child.get_next_sibling()

    def _on_status_clicked(self, *_args) -> None:
        if self._conv_out and os.path.exists(self._conv_out):
            _open_path(self._conv_out)
