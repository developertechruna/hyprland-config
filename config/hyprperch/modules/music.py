"""Módulo Music Island: MPRIS (AstalMpris), fallback MPD/Cantata, volumen y letras."""

from __future__ import annotations

import subprocess
import urllib.parse
from pathlib import Path
from typing import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("AstalMpris", "0.1")
from gi.repository import AstalMpris, Gdk, GdkPixbuf, GLib, Gtk, Pango

try:
    gi.require_version("AstalWp", "0.1")
    from gi.repository import AstalWp
except Exception:
    AstalWp = None

from services.lyrics import fetch_lyrics_async, get_active_lines
from widgets.wavy_seekbar import WavySeekBar


def _fmt_time(seconds: float) -> str:
    sec = max(0, int(seconds))
    return f"{sec // 60}:{sec % 60:02d}"


def _extract_accent_rgb_from_pixbuf(pb: GdkPixbuf.Pixbuf) -> tuple[float, float, float] | None:
    """Extrae un color de acento saturado desde un GdkPixbuf ya decodificado."""
    try:
        small = pb.scale_simple(16, 16, GdkPixbuf.InterpType.BILINEAR)
        if small is None:
            return None
        pixels = small.get_pixels()
        n_ch = small.get_n_channels()
        if n_ch < 3 or not pixels:
            return None
        best = None
        best_score = -1.0
        for i in range(0, len(pixels) - (n_ch - 1), n_ch):
            r = pixels[i] / 255.0
            g = pixels[i + 1] / 255.0
            b = pixels[i + 2] / 255.0
            mx = max(r, g, b)
            mn = min(r, g, b)
            lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
            if lum < 0.22 or lum > 0.90:
                continue
            sat = (mx - mn) / mx if mx > 0 else 0.0
            score = sat * (1.0 - abs(lum - 0.60))
            if score > best_score:
                best_score = score
                best = (r, g, b)
        return best if best_score > 0.12 else None
    except Exception:
        return None


class MusicModule(Gtk.Box):
    """Panel multimedia con carátula, controles, volumen, onda de progreso y letras."""

    def __init__(
        self,
        on_pill_update: Callable[[bool, str, bool], None],
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self._on_pill_update = on_pill_update
        self._mpris = AstalMpris.Mpris.get_default()
        self._active_player: AstalMpris.Player | None = None
        self._player_sigs: list[int] = []
        self._speaker = None
        self._updating_vol_ui = False
        self._expanded = False
        self._pos_timer_id = 0
        self._last_track_key = ""
        self._last_cover_path = ""
        self._lyrics_lines: list[tuple[float, str]] = []
        self._lyrics_track_key = ""
        self._use_mpd_fallback = False

        self._build_ui()
        self._setup_audio()
        self._mpris.connect("notify::players", lambda *_: self._refresh_players())
        self._refresh_players()

    def _build_ui(self) -> None:
        top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)

        # Carátula
        self._cover_frame = Gtk.Box()
        self._cover_frame.add_css_class("cover-frame")
        self._cover_frame.set_valign(Gtk.Align.CENTER)
        self._cover_frame.set_halign(Gtk.Align.CENTER)
        self._cover_frame.set_overflow(Gtk.Overflow.HIDDEN)
        self._cover_frame.set_size_request(58, 58)

        self._cover_picture = Gtk.Picture()
        self._cover_picture.set_content_fit(Gtk.ContentFit.COVER)
        self._cover_picture.set_size_request(58, 58)
        self._cover_picture.set_visible(False)

        self._cover_placeholder = Gtk.Label(label="󰝚")
        self._cover_placeholder.set_hexpand(True)
        self._cover_placeholder.set_vexpand(True)
        self._cover_placeholder.add_css_class("pill-media-dot")

        self._cover_frame.append(self._cover_picture)
        self._cover_frame.append(self._cover_placeholder)
        top_row.append(self._cover_frame)

        # Título + Artista
        meta_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        meta_box.set_hexpand(True)
        meta_box.set_valign(Gtk.Align.CENTER)

        self._title_label = Gtk.Label(label="Sin reproducción activa")
        self._title_label.set_xalign(0.0)
        self._title_label.set_ellipsize(Pango.EllipsizeMode.END)
        self._title_label.set_max_width_chars(20)
        self._title_label.add_css_class("music-title")

        self._artist_label = Gtk.Label(label="Abre un reproductor multimedia o Cantata")
        self._artist_label.set_xalign(0.0)
        self._artist_label.set_ellipsize(Pango.EllipsizeMode.END)
        self._artist_label.set_max_width_chars(22)
        self._artist_label.add_css_class("music-artist")

        meta_box.append(self._title_label)
        meta_box.append(self._artist_label)
        top_row.append(meta_box)

        # Controles + Volumen
        right_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        right_box.set_valign(Gtk.Align.CENTER)

        ctrl_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        ctrl_box.set_halign(Gtk.Align.END)

        self._btn_prev = Gtk.Button(label="󰒮")
        self._btn_prev.add_css_class("icon-btn")
        self._btn_prev.connect("clicked", lambda *_: self._cmd_prev())

        self._btn_play = Gtk.Button(label="󰐊")
        self._btn_play.add_css_class("icon-btn")
        self._btn_play.add_css_class("accent")
        self._btn_play.connect("clicked", lambda *_: self._cmd_play_pause())

        self._btn_next = Gtk.Button(label="󰒭")
        self._btn_next.add_css_class("icon-btn")
        self._btn_next.connect("clicked", lambda *_: self._cmd_next())

        ctrl_box.append(self._btn_prev)
        ctrl_box.append(self._btn_play)
        ctrl_box.append(self._btn_next)
        right_box.append(ctrl_box)

        vol_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._btn_mute = Gtk.Button(label="󰕾")
        self._btn_mute.add_css_class("shelf-remove")
        self._btn_mute.connect("clicked", lambda *_: self._toggle_mute())

        self._vol_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 2)
        self._vol_scale.set_draw_value(False)
        self._vol_scale.set_size_request(88, -1)
        self._vol_scale.connect("value-changed", self._on_volume_slider)

        vol_box.append(self._btn_mute)
        vol_box.append(self._vol_scale)
        right_box.append(vol_box)

        top_row.append(right_box)
        self.append(top_row)

        # Barra de progreso ondulada
        seek_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._lbl_elapsed = Gtk.Label(label="0:00")
        self._lbl_elapsed.add_css_class("music-time")
        self._seekbar = WavySeekBar(self._on_seek)
        self._lbl_remain = Gtk.Label(label="-0:00")
        self._lbl_remain.add_css_class("music-time")

        seek_row.append(self._lbl_elapsed)
        seek_row.append(self._seekbar)
        seek_row.append(self._lbl_remain)
        self.append(seek_row)

        # Letras sincronizadas (2 líneas)
        lyrics_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        lyrics_box.set_margin_top(2)
        self._lbl_lyric_curr = Gtk.Label(label="")
        self._lbl_lyric_curr.set_ellipsize(Pango.EllipsizeMode.END)
        self._lbl_lyric_curr.set_max_width_chars(40)
        self._lbl_lyric_curr.add_css_class("lyrics-current")

        self._lbl_lyric_next = Gtk.Label(label="")
        self._lbl_lyric_next.set_ellipsize(Pango.EllipsizeMode.END)
        self._lbl_lyric_next.set_max_width_chars(40)
        self._lbl_lyric_next.add_css_class("lyrics-next")

        lyrics_box.append(self._lbl_lyric_curr)
        lyrics_box.append(self._lbl_lyric_next)
        self.append(lyrics_box)

    def set_expanded_visible(self, visible: bool) -> None:
        self._expanded = visible
        self._seekbar.set_active_visible(visible)
        if visible:
            self._sync_volume_from_system()
            self._update_metadata_ui()
            self._update_position_ui()
            if self._pos_timer_id == 0:
                self._pos_timer_id = GLib.timeout_add(1000, self._on_tick)
        else:
            if self._pos_timer_id != 0:
                GLib.source_remove(self._pos_timer_id)
                self._pos_timer_id = 0

    def _setup_audio(self) -> None:
        if AstalWp is not None:
            try:
                wp = AstalWp.get_default()
                audio = wp.get_audio() if wp else None
                if audio:
                    self._speaker = audio.get_default_speaker()
                    if self._speaker:
                        self._speaker.connect("notify::volume", lambda *_: self._sync_volume_from_system())
                        self._speaker.connect("notify::mute", lambda *_: self._sync_volume_from_system())
            except Exception:
                self._speaker = None
        self._sync_volume_from_system()

    def _sync_volume_from_system(self) -> None:
        vol = None
        muted = False
        if self._speaker is not None:
            try:
                vol = float(self._speaker.get_volume()) * 100.0
                muted = bool(self._speaker.get_mute())
            except Exception:
                vol = None
        if vol is None:
            try:
                out = subprocess.check_output(
                    ["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"],
                    stderr=subprocess.DEVNULL,
                    timeout=1.0,
                ).decode("utf-8")
                muted = "[MUTED]" in out
                parts = out.strip().split()
                if len(parts) >= 2:
                    vol = float(parts[1]) * 100.0
            except Exception:
                vol = 50.0

        self._updating_vol_ui = True
        self._vol_scale.set_value(max(0.0, min(100.0, vol)))
        self._btn_mute.set_label("󰝟" if muted or vol < 1.0 else "󰕾")
        self._updating_vol_ui = False

    def _on_volume_slider(self, scale: Gtk.Scale) -> None:
        if self._updating_vol_ui:
            return
        val = max(0.0, min(100.0, scale.get_value()))
        if self._speaker is not None:
            try:
                self._speaker.set_volume(val / 100.0)
                return
            except Exception:
                pass
        subprocess.Popen(
            ["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{int(round(val))}%"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def _toggle_mute(self) -> None:
        if self._speaker is not None:
            try:
                self._speaker.set_mute(not bool(self._speaker.get_mute()))
                return
            except Exception:
                pass
        subprocess.Popen(
            ["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def _refresh_players(self) -> None:
        players = list(self._mpris.get_players() or [])
        chosen = None
        for p in players:
            if p.get_playback_status() == AstalMpris.PlaybackStatus.PLAYING:
                chosen = p
                break
        if chosen is None and players:
            chosen = players[0]

        if chosen is not self._active_player:
            if self._active_player is not None:
                for sid in self._player_sigs:
                    self._active_player.disconnect(sid)
                self._player_sigs.clear()
            self._active_player = chosen
            if chosen is not None:
                for prop in (
                    "notify::title",
                    "notify::artist",
                    "notify::cover-art",
                    "notify::art-url",
                    "notify::playback-status",
                    "notify::length",
                ):
                    self._player_sigs.append(
                        chosen.connect(prop, lambda *_: self._update_metadata_ui())
                    )
        self._update_metadata_ui()

    def _resolve_cover_path(self, player: AstalMpris.Player) -> str | None:
        for getter in (player.get_cover_art, player.get_art_url):
            try:
                val = getter()
            except Exception:
                val = None
            if not val:
                continue
            if val.startswith("file://"):
                parsed = urllib.parse.urlparse(val)
                path = urllib.parse.unquote(parsed.path)
            else:
                path = val
            if Path(path).is_file():
                return path
        return None

    def _update_metadata_ui(self) -> None:
        p = self._active_player
        if p is not None:
            self._use_mpd_fallback = False
            title = (p.get_title() or "").strip() or (p.get_identity() or "Reproductor")
            artist = (p.get_artist() or "").strip()
            playing = p.get_playback_status() == AstalMpris.PlaybackStatus.PLAYING
            cover = self._resolve_cover_path(p)
            self._apply_track_state(title, artist, playing, cover)
            return

        # Fallback MPD (Cantata / mpc)
        self._poll_mpd_fallback()

    def _poll_mpd_fallback(self) -> None:
        try:
            out = subprocess.check_output(
                ["mpc", "-f", "%title%\n%artist%", "status"],
                stderr=subprocess.DEVNULL,
                timeout=0.8,
            ).decode("utf-8")
            lines = out.splitlines()
            if len(lines) >= 2 and ("[playing]" in lines[1] or "[paused]" in lines[1]):
                self._use_mpd_fallback = True
                title = lines[0].strip() or "MPD"
                # mpc status formato: line0 title (con -f solo si hay fmt, así que usamos -f distinto)
                fmt = subprocess.check_output(
                    ["mpc", "-f", "%title%|||%artist%", "current"],
                    stderr=subprocess.DEVNULL,
                    timeout=0.6,
                ).decode("utf-8").strip()
                t_part, _, a_part = fmt.partition("|||")
                playing = "[playing]" in out
                self._apply_track_state(t_part or title, a_part, playing, None)
                return
        except Exception:
            pass

        self._use_mpd_fallback = False
        self._apply_track_state("", "", False, None)

    def _apply_track_state(
        self, title: str, artist: str, playing: bool, cover_path: str | None
    ) -> None:
        if not title:
            self._title_label.set_text("Sin reproducción activa")
            self._artist_label.set_text("Abre un reproductor multimedia o Cantata")
            self._btn_play.set_label("󰐊")
            self._last_cover_path = ""
            self._cover_picture.set_paintable(None)
            self._cover_picture.set_visible(False)
            self._cover_placeholder.set_visible(True)
            self._seekbar.set_playing(False)
            self._seekbar.set_progress(0.0)
            self._seekbar.set_accent_rgb(None)
            self._lbl_elapsed.set_text("0:00")
            self._lbl_remain.set_text("-0:00")
            self._lbl_lyric_curr.set_text("")
            self._lbl_lyric_next.set_text("")
            self._on_pill_update(False, "", False)
            return

        self._title_label.set_text(title)
        self._artist_label.set_text(artist or "Artista desconocido")
        self._btn_play.set_label("󰏤" if playing else "󰐊")
        self._seekbar.set_playing(playing)

        if cover_path:
            if cover_path != self._last_cover_path:
                self._last_cover_path = cover_path
                try:
                    pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(cover_path, 116, 116, True)
                    tex = Gdk.Texture.new_for_pixbuf(pb)
                    self._cover_picture.set_paintable(tex)
                    self._cover_picture.set_visible(True)
                    self._cover_placeholder.set_visible(False)
                    self._seekbar.set_accent_rgb(_extract_accent_rgb_from_pixbuf(pb))
                except Exception:
                    self._cover_picture.set_paintable(None)
                    self._cover_picture.set_visible(False)
                    self._cover_placeholder.set_visible(True)
                    self._seekbar.set_accent_rgb(None)
        else:
            self._last_cover_path = ""
            self._cover_picture.set_paintable(None)
            self._cover_picture.set_visible(False)
            self._cover_placeholder.set_visible(True)
            self._seekbar.set_accent_rgb(None)

        track_key = f"{artist}::{title}"
        changed = track_key != self._last_track_key
        if changed:
            self._last_track_key = track_key
            self._lyrics_lines = []
            self._lyrics_track_key = track_key
            self._lbl_lyric_curr.set_text("Buscando letra..." if artist else "")
            self._lbl_lyric_next.set_text("")
            if artist:
                fetch_lyrics_async(artist, title, self._on_lyrics_ready)

        short_label = f"{title}" if not artist else f"{title} — {artist}"
        self._on_pill_update(playing, short_label, changed and playing)

    def _on_lyrics_ready(self, track_key: str, lines: list[tuple[float, str]]) -> None:
        if track_key != self._lyrics_track_key:
            return
        self._lyrics_lines = lines
        if not lines:
            self._lbl_lyric_curr.set_text("")
            self._lbl_lyric_next.set_text("")
        else:
            self._update_position_ui()

    def _on_tick(self) -> bool:
        if self._active_player is not None:
            if self._active_player.get_playback_status() == AstalMpris.PlaybackStatus.PLAYING:
                self._update_position_ui()
        elif self._expanded or self._use_mpd_fallback:
            self._poll_mpd_fallback()
        return True

    def _update_position_ui(self) -> None:
        p = self._active_player
        if p is None:
            return
        try:
            pos = max(0.0, float(p.get_position()))
            length = max(0.0, float(p.get_length()))
        except Exception:
            pos, length = 0.0, 0.0

        self._lbl_elapsed.set_text(_fmt_time(pos))
        if length > 0.0:
            self._lbl_remain.set_text(f"-{_fmt_time(max(0.0, length - pos))}")
            self._seekbar.set_progress(pos / length)
        else:
            self._lbl_remain.set_text("-0:00")
            self._seekbar.set_progress(0.0)

        if self._lyrics_lines:
            curr, nxt = get_active_lines(self._lyrics_lines, pos)
            self._lbl_lyric_curr.set_text(curr)
            self._lbl_lyric_next.set_text(nxt)

    def _on_seek(self, fraction: float) -> None:
        p = self._active_player
        if p is None:
            return
        try:
            length = float(p.get_length())
            if length > 0.0 and p.get_can_seek():
                p.set_position(fraction * length)
                self._lbl_elapsed.set_text(_fmt_time(fraction * length))
        except Exception:
            pass

    def _cmd_prev(self) -> None:
        if self._active_player is not None:
            try:
                self._active_player.previous()
            except Exception:
                pass
        elif self._use_mpd_fallback:
            subprocess.Popen(["mpc", "prev"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _cmd_play_pause(self) -> None:
        if self._active_player is not None:
            try:
                self._active_player.play_pause()
            except Exception:
                pass
        elif self._use_mpd_fallback:
            subprocess.Popen(["mpc", "toggle"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _cmd_next(self) -> None:
        if self._active_player is not None:
            try:
                self._active_player.next()
            except Exception:
                pass
        elif self._use_mpd_fallback:
            subprocess.Popen(["mpc", "next"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
