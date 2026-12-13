"""Ventana principal Layer-Shell de HyprPerch (superficie fija centrada + revealer vertical)."""

from __future__ import annotations

import ctypes
import datetime as dt
import gc
import os
import signal
import time
from pathlib import Path

import cairo
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")
from gi.repository import Gdk, GLib, Gtk, Gtk4LayerShell, Pango

from hypr_ipc import HyprlandWatcher
from modules.calendar_view import CalendarModule
from modules.clipboard import ClipboardModule
from modules.music import MusicModule
from modules.notes import NotesModule
from modules.shelf import ShelfModule, make_file_drop_target
from modules.tools import ToolsModule
from services.i18n import tr

CSS_PATH = Path(__file__).resolve().parent / "style.css"
ISLAND_WIDTH = 556
CMD_FILE = Path(f"/tmp/hyprperch_{os.environ.get('USER', 'user')}.cmd")


class IslandWindow(Gtk.ApplicationWindow):
    """Dynamic Island superior con ancho fijo centrado, hover, DnD y detección fullscreen."""

    TABS = (
        ("music", "tab_music"),
        ("shelf", "tab_shelf"),
        ("calendar", "tab_calendar"),
        ("tools", "tab_tools"),
        ("clipboard", "tab_clipboard"),
        ("notes", "tab_notes"),
    )

    def __init__(self, app: Gtk.Application) -> None:
        super().__init__(application=app)
        self.add_css_class("hyprperch-window")
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_size_request(ISLAND_WIDTH, -1)
        self.set_default_size(ISLAND_WIDTH, 1)

        # Configuración Layer-Shell
        Gtk4LayerShell.init_for_window(self)
        Gtk4LayerShell.set_layer(self, Gtk4LayerShell.Layer.OVERLAY)
        Gtk4LayerShell.set_namespace(self, "hyprperch")
        Gtk4LayerShell.set_anchor(self, Gtk4LayerShell.Edge.TOP, True)
        Gtk4LayerShell.set_margin(self, Gtk4LayerShell.Edge.TOP, 2)
        Gtk4LayerShell.set_exclusive_zone(self, -1)
        Gtk4LayerShell.set_keyboard_mode(self, Gtk4LayerShell.KeyboardMode.NONE)
        Gtk4LayerShell.set_respect_close(self, True)

        self._expanded = False
        self._pinned = False
        self._dragging_out = False
        self._incoming_drag = False
        self._active_tab = "music"
        self._expand_guard_until = 0.0
        self._just_stopped_rec = 0.0
        self._leave_timer = 0
        self._drag_hover_timer = 0
        self._osd_timer = 0
        self._region_timer = 0
        self._last_time_str = ""
        self._last_date_str = ""
        self._tab_buttons: dict[str, Gtk.Button] = {}

        self._load_css()
        self._build_ui()
        self._connect_controllers()
        self._start_clock()

        self._watcher = HyprlandWatcher(self._on_fullscreen_changed)
        self._watcher.start()

        # Señal SIGUSR1 desde `hyprperch toggle`
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, self._on_sigusr1)

        self.connect("map", self._on_window_mapped)
        self._collapse_immediate()

    def _load_css(self) -> None:
        provider = Gtk.CssProvider()
        provider.load_from_path(str(CSS_PATH))
        display = Gdk.Display.get_default()
        if display:
            Gtk.StyleContext.add_provider_for_display(
                display, provider, Gtk.STYLE_PROVIDER_PRIORITY_USER + 10
            )

    def _build_ui(self) -> None:
        self._shell = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._shell.add_css_class("island-shell")
        self._shell.set_halign(Gtk.Align.CENTER)
        self._shell.set_valign(Gtk.Align.START)
        self.set_child(self._shell)

        # --- Vista Colapsada (Píldora centrada de 32px) ---
        self._pill_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._pill_box.add_css_class("pill-box")
        self._pill_box.set_halign(Gtk.Align.CENTER)
        self._pill_box.set_valign(Gtk.Align.CENTER)

        self._btn_rec_badge = Gtk.Button(label="● 00:00")
        self._btn_rec_badge.add_css_class("pill-rec-badge")
        self._btn_rec_badge.set_tooltip_text(tr("rec_pill_tooltip"))
        self._btn_rec_badge.set_visible(False)
        self._btn_rec_badge.connect("clicked", lambda *_: self._stop_rec_from_pill())

        self._lbl_media_dot = Gtk.Label(label="󰝚")
        self._lbl_media_dot.add_css_class("pill-media-dot")
        self._lbl_media_dot.set_visible(False)

        self._lbl_time = Gtk.Label(label="")
        self._lbl_time.add_css_class("pill-time")

        self._lbl_date = Gtk.Label(label="")
        self._lbl_date.add_css_class("pill-date")

        self._lbl_osd = Gtk.Label(label="")
        self._lbl_osd.add_css_class("pill-osd")
        self._lbl_osd.set_ellipsize(Pango.EllipsizeMode.END)
        self._lbl_osd.set_max_width_chars(24)
        self._lbl_osd.set_visible(False)

        self._lbl_shelf_badge = Gtk.Label(label="")
        self._lbl_shelf_badge.add_css_class("pill-shelf-badge")
        self._lbl_shelf_badge.set_visible(False)

        self._pill_box.append(self._btn_rec_badge)
        self._pill_box.append(self._lbl_media_dot)
        self._pill_box.append(self._lbl_time)
        self._pill_box.append(self._lbl_date)
        self._pill_box.append(self._lbl_osd)
        self._pill_box.append(self._lbl_shelf_badge)
        self._shell.append(self._pill_box)

        # --- Vista Expandida (Revealer vertical hacia abajo, sin desplazamiento horizontal) ---
        self._revealer = Gtk.Revealer()
        self._revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self._revealer.set_transition_duration(140)
        self._revealer.set_reveal_child(False)
        self._revealer.connect("notify::child-revealed", lambda *_: self._on_revealer_settled())

        self._expanded_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)

        tabs_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=3)
        tabs_row.add_css_class("tabs-bar")

        for tab_id, label_key in self.TABS:
            btn = Gtk.Button(label=tr(label_key))
            btn.add_css_class("tab-btn")
            btn.connect("clicked", lambda *_, tid=tab_id: self.switch_tab(tid))
            tabs_row.append(btn)
            self._tab_buttons[tab_id] = btn

        spacer = Gtk.Box()
        spacer.set_hexpand(True)
        tabs_row.append(spacer)

        self._btn_pin = Gtk.Button(label="󰐃")
        self._btn_pin.add_css_class("icon-btn")
        self._btn_pin.add_css_class("pin-btn")
        self._btn_pin.set_tooltip_text(tr("pin_tooltip"))
        self._btn_pin.connect("clicked", lambda *_: self._set_pinned(not self._pinned))

        btn_close = Gtk.Button(label="✕")
        btn_close.add_css_class("icon-btn")
        btn_close.set_tooltip_text(tr("close_tooltip"))
        btn_close.connect("clicked", lambda *_: self._collapse_and_unpin())

        tabs_row.append(self._btn_pin)
        tabs_row.append(btn_close)
        self._expanded_box.append(tabs_row)

        self._stack = Gtk.Stack()
        self._stack.set_vhomogeneous(False)
        self._stack.set_hhomogeneous(False)
        self._stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self._stack.set_transition_duration(120)

        self._music = MusicModule(self._on_music_pill_update)
        self._shelf = ShelfModule(self._on_shelf_count, self._on_shelf_drag_state)
        self._calendar = CalendarModule(self.show_osd)
        self._tools = ToolsModule(
            self._collapse_and_unpin,
            self.show_osd,
            self._on_shelf_drag_state,
            self._on_recording_state,
        )
        self._clipboard = ClipboardModule(self.show_osd)
        self._notes = NotesModule()

        self._stack.add_named(self._music, "music")
        self._stack.add_named(self._shelf, "shelf")
        self._stack.add_named(self._calendar, "calendar")
        self._stack.add_named(self._tools, "tools")
        self._stack.add_named(self._clipboard, "clipboard")
        self._stack.add_named(self._notes, "notes")

        self._expanded_box.append(self._stack)
        self._revealer.set_child(self._expanded_box)
        self._shell.append(self._revealer)

        self.switch_tab("music")

    def _connect_controllers(self) -> None:
        # Hover sobre la isla (sólo área visible de _shell)
        motion = Gtk.EventControllerMotion.new()
        motion.connect("enter", self._on_pointer_enter)
        motion.connect("leave", self._on_pointer_leave)
        self._shell.add_controller(motion)

        # Escape cierra y desfija
        key_ctrl = Gtk.EventControllerKey.new()
        key_ctrl.connect("key-pressed", self._on_key_pressed)
        self.add_controller(key_ctrl)

        # DropControllerMotion en _shell (permite auto-abrir aunque cambie la vista interna)
        shell_drop_motion = Gtk.DropControllerMotion.new()
        shell_drop_motion.connect("enter", self._on_shell_drag_enter)
        shell_drop_motion.connect("leave", self._on_shell_drag_leave)
        self._shell.add_controller(shell_drop_motion)

        # DropTarget directo en la píldora colapsada para soltar sin esperar expansión
        self._pill_box.add_controller(make_file_drop_target(self._on_pill_paths_dropped))

        # Clic en la píldora colapsada: izquierdo abre, derecho abre fijada, medio pausa/reproduce
        pill_click = Gtk.GestureClick.new()
        pill_click.set_button(0)
        pill_click.connect("pressed", self._on_pill_clicked)
        self._pill_box.add_controller(pill_click)

    def _schedule_input_region(self, delay_ms: int = 30) -> None:
        if self._region_timer:
            GLib.source_remove(self._region_timer)
        self._region_timer = GLib.timeout_add(delay_ms, self._apply_input_region)

    def _apply_input_region(self) -> bool:
        self._region_timer = 0
        surface = self.get_surface()
        if surface is None:
            return False
        if self._expanded:
            surface.set_input_region(None)
            return False
        ok, rect = self._shell.compute_bounds(self)
        if not ok:
            return False
        x = max(0, int(rect.get_x()))
        y = max(0, int(rect.get_y()))
        w = max(1, int(rect.get_width() + 0.9))
        h = max(1, int(rect.get_height() + 0.9))
        region = cairo.Region(cairo.RectangleInt(x, y, w, h))
        surface.set_input_region(region)
        return False

    def _on_window_mapped(self, *_args) -> None:
        self._schedule_input_region(30)
        GLib.timeout_add(600, self._trim_memory)

    def _trim_memory(self) -> bool:
        try:
            gc.collect()
            ctypes.CDLL("libc.so.6").malloc_trim(0)
        except Exception:
            pass
        return False

    def _start_clock(self) -> None:
        self._update_clock()
        GLib.timeout_add_seconds(5, self._update_clock)

    def _update_clock(self) -> bool:
        now = dt.datetime.now()
        t_str = now.strftime("%I:%M %p").lstrip("0")
        d_str = now.strftime("%a %d %b")
        changed = False
        if t_str != self._last_time_str:
            self._last_time_str = t_str
            self._lbl_time.set_text(t_str)
            changed = True
        if d_str != self._last_date_str:
            self._last_date_str = d_str
            self._lbl_date.set_text(d_str)
            changed = True
        if changed and not self._expanded:
            self._schedule_input_region(25)
        return True

    def _on_pointer_enter(self, *_args) -> None:
        self._cancel_leave_timer()

    def _on_pill_clicked(self, gesture: Gtk.GestureClick, _n_press: int, x: float, y: float) -> None:
        if time.monotonic() < self._just_stopped_rec:
            return
        picked = self._pill_box.pick(x, y, Gtk.PickFlags.DEFAULT)
        if picked is not None and (picked is self._btn_rec_badge or picked.is_ancestor(self._btn_rec_badge)):
            return
        btn = gesture.get_current_button()
        if btn == 1:
            self._expand_guard_until = time.monotonic() + 0.35
            self._expand()
        elif btn == 2:
            self._music._cmd_play_pause()
        elif btn == 3:
            self._expand_guard_until = time.monotonic() + 0.35
            self._set_pinned(True)
            self._expand()

    def _on_pointer_leave(self, *_args) -> None:
        if (
            not self._expanded
            or self._pinned
            or self._dragging_out
            or self._incoming_drag
            or self._leave_timer
        ):
            return
        if time.monotonic() < self._expand_guard_until:
            return
        self._leave_timer = GLib.timeout_add(380, self._trigger_leave_collapse)

    def _trigger_leave_collapse(self) -> bool:
        self._leave_timer = 0
        if not self._pinned and not self._dragging_out and not self._incoming_drag:
            self._collapse_animated()
        return False

    def _cancel_leave_timer(self) -> None:
        if self._leave_timer:
            GLib.source_remove(self._leave_timer)
            self._leave_timer = 0

    def _on_shell_drag_enter(self, *_args) -> None:
        self._incoming_drag = True
        self._cancel_leave_timer()
        self._shell.add_css_class("drag-hover")
        if not self._expanded and not self._drag_hover_timer:
            self._drag_hover_timer = GLib.timeout_add(120, self._open_on_drag)

    def _open_on_drag(self) -> bool:
        self._drag_hover_timer = 0
        self._shell.remove_css_class("drag-hover")
        if self._active_tab != "tools":
            self.switch_tab("shelf")
        self._expand()
        return False

    def _on_shell_drag_leave(self, *_args) -> None:
        self._incoming_drag = False
        self._shell.remove_css_class("drag-hover")
        if self._drag_hover_timer:
            GLib.source_remove(self._drag_hover_timer)
            self._drag_hover_timer = 0
        if self._expanded and not self._pinned and not self._dragging_out and not self._leave_timer:
            self._leave_timer = GLib.timeout_add(450, self._trigger_leave_collapse)

    def _on_pill_paths_dropped(self, paths: list[str]) -> bool:
        self._incoming_drag = False
        self._shell.remove_css_class("drag-hover")
        if self._drag_hover_timer:
            GLib.source_remove(self._drag_hover_timer)
            self._drag_hover_timer = 0
        if self._active_tab == "tools":
            first_file = next((p for p in paths if os.path.isfile(p)), None)
            if first_file:
                self._tools.load_file(first_file)
                self._expand()
                return True
        self._shelf.add_files(paths)
        self.switch_tab("shelf")
        self._expand()
        return True

    def _on_key_pressed(self, _ctrl, keyval: int, _keycode: int, _state: Gdk.ModifierType) -> bool:
        if keyval == Gdk.KEY_Escape:
            self._collapse_and_unpin()
            return True
        return False

    def _on_sigusr1(self) -> bool:
        if CMD_FILE.is_file():
            try:
                tab = CMD_FILE.read_text(encoding="utf-8").strip()
                CMD_FILE.unlink(missing_ok=True)
                if tab in self._tab_buttons:
                    self.switch_tab(tab)
                    self._set_pinned(True)
                    self._expand()
                    return True
            except Exception:
                pass
        if self._expanded and self._pinned:
            self._collapse_and_unpin()
        else:
            self._set_pinned(True)
            self._expand()
        return True

    def _set_pinned(self, pinned: bool) -> None:
        self._pinned = pinned
        if pinned:
            self._btn_pin.add_css_class("pinned")
        else:
            self._btn_pin.remove_css_class("pinned")

    def _expand(self) -> None:
        self._cancel_leave_timer()
        if self._expanded:
            return
        self._expanded = True
        self._pill_box.set_visible(False)
        self._shell.set_halign(Gtk.Align.FILL)
        self._shell.add_css_class("expanded")
        self._revealer.set_visible(True)
        self._revealer.set_reveal_child(True)
        Gtk4LayerShell.set_keyboard_mode(self, Gtk4LayerShell.KeyboardMode.ON_DEMAND)
        if self._active_tab == "clipboard":
            self._clipboard.refresh()
        elif self._active_tab == "calendar":
            self._calendar.refresh_clock()
        elif self._active_tab == "tools":
            self._tools.refresh_thumbnails()
        self._music.set_expanded_visible(self._active_tab == "music")
        if self._region_timer:
            GLib.source_remove(self._region_timer)
            self._region_timer = 0
        surface = self.get_surface()
        if surface is not None:
            surface.set_input_region(None)

    def _collapse_and_unpin(self) -> None:
        self._set_pinned(False)
        self._collapse_animated()

    def _collapse_animated(self) -> None:
        self._cancel_leave_timer()
        self._expanded = False
        self._music.set_expanded_visible(False)
        Gtk4LayerShell.set_keyboard_mode(self, Gtk4LayerShell.KeyboardMode.NONE)
        self._revealer.set_reveal_child(False)

    def _on_revealer_settled(self) -> None:
        if not self._expanded and not self._revealer.get_child_revealed():
            self._collapse_immediate()

    def _collapse_immediate(self) -> None:
        self._cancel_leave_timer()
        self._expanded = False
        self._music.set_expanded_visible(False)
        self._revealer.set_reveal_child(False)
        self._revealer.set_visible(False)
        self._shell.remove_css_class("expanded")
        self._shell.set_halign(Gtk.Align.CENTER)
        self._pill_box.set_visible(True)
        Gtk4LayerShell.set_keyboard_mode(self, Gtk4LayerShell.KeyboardMode.NONE)
        self.set_default_size(ISLAND_WIDTH, 1)
        self._schedule_input_region(25)
        GLib.idle_add(self._trim_memory)

    def switch_tab(self, tab_id: str) -> None:
        self._active_tab = tab_id
        self._stack.set_visible_child_name(tab_id)
        for tid, btn in self._tab_buttons.items():
            if tid == tab_id:
                btn.add_css_class("active")
            else:
                btn.remove_css_class("active")
        self._music.set_expanded_visible(self._expanded and tab_id == "music")
        if tab_id == "clipboard":
            self._clipboard.refresh()
        elif tab_id == "calendar":
            self._calendar.refresh_clock()
        elif tab_id == "tools":
            self._tools.refresh_thumbnails()
        if self._expanded:
            self._schedule_input_region(140)

    def show_osd(self, text: str, seconds: float = 2.8) -> None:
        """Muestra un aviso temporal compacto en la píldora colapsada."""
        if not text:
            return
        self._lbl_osd.set_text(text)
        self._lbl_osd.set_visible(True)
        self._lbl_date.set_visible(False)
        if not self._expanded:
            self._schedule_input_region(25)
        if self._osd_timer:
            GLib.source_remove(self._osd_timer)
        self._osd_timer = GLib.timeout_add(int(seconds * 1000), self._hide_osd)

    def _hide_osd(self) -> bool:
        self._osd_timer = 0
        self._lbl_osd.set_visible(False)
        self._lbl_date.set_visible(True)
        if not self._expanded:
            self._schedule_input_region(25)
        return False

    def _on_music_pill_update(self, playing: bool, track_label: str, changed_track: bool) -> None:
        self._lbl_media_dot.set_visible(playing)
        if changed_track and track_label and not self._expanded:
            self.show_osd(f"♪ {track_label}", 2.6)

    def _on_shelf_count(self, count: int) -> None:
        if count > 0:
            self._lbl_shelf_badge.set_text(f"󰉋 {count}")
            self._lbl_shelf_badge.set_visible(True)
        else:
            self._lbl_shelf_badge.set_visible(False)
        if not self._expanded:
            self._schedule_input_region(25)

    def _on_shelf_drag_state(self, active: bool) -> None:
        self._dragging_out = active

    def _on_recording_state(self, active: bool, elapsed: int) -> None:
        if active:
            mm, ss = elapsed // 60, elapsed % 60
            self._btn_rec_badge.set_label(f"● {mm:02d}:{ss:02d}")
            self._btn_rec_badge.set_visible(True)
        else:
            self._btn_rec_badge.set_visible(False)
        if not self._expanded:
            self._schedule_input_region(25)

    def _stop_rec_from_pill(self) -> None:
        self._just_stopped_rec = time.monotonic() + 0.35
        self._tools.stop_recording()

    def _on_fullscreen_changed(self, is_fullscreen: bool) -> None:
        if is_fullscreen:
            if self._expanded:
                self._collapse_and_unpin()
            self.set_visible(False)
        else:
            self.set_visible(True)
            self._schedule_input_region(30)
