"""Barra de progreso ondulada en Cairo con soporte de clic/arrastre (seek)."""

from __future__ import annotations

import math
from typing import Callable

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk


class WavySeekBar(Gtk.DrawingArea):
    """Dibuja una onda sinusoidal animada para la parte reproducida y barra recta restante."""

    DEFAULT_RGB = (0.455, 0.780, 0.925)  # Catppuccin Sapphire (#74c7ec)

    def __init__(self, on_seek: Callable[[float], None]) -> None:
        super().__init__()
        self._on_seek = on_seek
        self._progress: float = 0.0
        self._playing: bool = False
        self._active_visible: bool = False
        self._accent_rgb: tuple[float, float, float] = self.DEFAULT_RGB
        self._phase: float = 0.0
        self._anim_id: int = 0
        self._dragging: bool = False

        self.set_content_height(22)
        self.set_hexpand(True)
        self.set_draw_func(self._on_draw)

        click = Gtk.GestureClick.new()
        click.connect("pressed", self._on_pressed)
        self.add_controller(click)

        drag = Gtk.GestureDrag.new()
        drag.connect("drag-begin", self._on_drag_begin)
        drag.connect("drag-update", self._on_drag_update)
        drag.connect("drag-end", self._on_drag_end)
        self.add_controller(drag)

    def set_progress(self, fraction: float) -> None:
        if self._dragging:
            return
        clamped = max(0.0, min(1.0, float(fraction)))
        if abs(clamped - self._progress) > 0.001:
            self._progress = clamped
            self.queue_draw()

    def set_playing(self, playing: bool) -> None:
        if playing != self._playing:
            self._playing = playing
            self._sync_timer()
            self.queue_draw()

    def set_active_visible(self, visible: bool) -> None:
        if visible != self._active_visible:
            self._active_visible = visible
            self._sync_timer()
            if visible:
                self.queue_draw()

    def set_accent_rgb(self, rgb: tuple[float, float, float] | None) -> None:
        self._accent_rgb = rgb if rgb else self.DEFAULT_RGB
        self.queue_draw()

    def _sync_timer(self) -> None:
        should_run = self._playing and self._active_visible
        if should_run and self._anim_id == 0:
            self._anim_id = GLib.timeout_add(50, self._tick)
        elif not should_run and self._anim_id != 0:
            GLib.source_remove(self._anim_id)
            self._anim_id = 0

    def _tick(self) -> bool:
        if not (self._playing and self._active_visible):
            self._anim_id = 0
            return False
        self._phase = (self._phase + 0.16) % (2.0 * math.pi)
        self.queue_draw()
        return True

    def _emit_seek_at_x(self, x: float) -> None:
        w = max(1, self.get_width())
        frac = max(0.0, min(1.0, x / float(w)))
        self._progress = frac
        self.queue_draw()
        self._on_seek(frac)

    def _on_pressed(self, _gesture, _n_press: int, x: float, _y: float) -> None:
        self._emit_seek_at_x(x)

    def _on_drag_begin(self, _gesture, start_x: float, _start_y: float) -> None:
        self._dragging = True
        self._drag_start_x = start_x
        self._emit_seek_at_x(start_x)

    def _on_drag_update(self, _gesture, offset_x: float, _offset_y: float) -> None:
        self._emit_seek_at_x(self._drag_start_x + offset_x)

    def _on_drag_end(self, _gesture, offset_x: float, _offset_y: float) -> None:
        self._emit_seek_at_x(self._drag_start_x + offset_x)
        self._dragging = False

    def _on_draw(self, _area, cr, width: int, height: int) -> None:
        if width <= 4 or height <= 4:
            return
        pad_x = 4.0
        usable_w = max(1.0, width - 2.0 * pad_x)
        cy = height / 2.0
        split_x = pad_x + self._progress * usable_w
        r, g, b = self._accent_rgb

        # Pista restante (derecha)
        cr.set_line_width(2.5)
        cr.set_line_cap(1)  # CAIRO_LINE_CAP_ROUND
        cr.set_source_rgba(0.804, 0.839, 0.957, 0.20)
        cr.move_to(split_x, cy)
        cr.line_to(width - pad_x, cy)
        cr.stroke()

        # Onda reproducida (izquierda)
        if split_x > pad_x + 1.0:
            amp = 3.2 if self._playing else 0.0
            freq = (2.0 * math.pi) / 18.0
            cr.set_source_rgba(r, g, b, 0.95)
            cr.set_line_width(2.8)
            x = pad_x
            first = True
            while x <= split_x:
                # Suavizar extremos cerca del inicio y del thumb
                edge = min(1.0, (x - pad_x) / 8.0, max(0.0, (split_x - x) / 6.0))
                y = cy + math.sin(x * freq - self._phase) * amp * edge
                if first:
                    cr.move_to(x, y)
                    first = False
                else:
                    cr.line_to(x, y)
                x += 2.0
            cr.line_to(split_x, cy)
            cr.stroke()

        # Indicador vertical redondeado (thumb)
        cr.set_source_rgba(0.95, 0.96, 1.0, 0.98)
        cr.set_line_width(3.2)
        cr.move_to(split_x, cy - 6.0)
        cr.line_to(split_x, cy + 6.0)
        cr.stroke()
