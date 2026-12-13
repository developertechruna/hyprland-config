"""Servicio de capturas de pantalla, grabación de pantalla y miniaturas recientes."""

from __future__ import annotations

import datetime as dt
import os
import shutil
import signal
import subprocess
import threading
import time
from pathlib import Path
from typing import Callable

import gi

gi.require_version("GLib", "2.0")
from gi.repository import GLib

SCREENSHOTS_DIR = Path.home() / "Pictures" / "Screenshots"
RECORDINGS_DIR = Path.home() / "Videos" / "Recordings"
THUMB_CACHE_DIR = Path.home() / ".cache" / "hyprperch" / "thumbs"

SLURP_ARGS = ["-d", "-c", "89b4faff", "-b", "1e1e2e99", "-s", "89b4fa33", "-w", "2"]
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
VIDEO_EXTS = {".mp4", ".mkv", ".webm"}


def _ensure_dirs() -> None:
    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)
    THUMB_CACHE_DIR.mkdir(parents=True, exist_ok=True)


def _has_vaapi_driver() -> bool:
    if not Path("/dev/dri/renderD128").exists():
        return False
    return (
        Path("/usr/lib/dri/iHD_drv_video.so").exists()
        or Path("/usr/lib/dri/i965_drv_video.so").exists()
    )


def _get_system_audio_monitor() -> str | None:
    if not shutil.which("pactl"):
        return None
    try:
        res = subprocess.run(
            ["pactl", "get-default-sink"],
            capture_output=True,
            text=True,
            timeout=2,
        )
        sink = res.stdout.strip()
        if res.returncode == 0 and sink:
            return f"{sink}.monitor"
    except Exception:
        pass
    return None


def _generate_video_thumb(video_path: Path) -> str | None:
    if not shutil.which("ffmpeg") or not video_path.is_file():
        return None
    THUMB_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    try:
        mtime = int(video_path.stat().st_mtime)
    except OSError:
        mtime = 0
    thumb_path = THUMB_CACHE_DIR / f"{video_path.stem}_{mtime}.png"
    if thumb_path.is_file() and thumb_path.stat().st_size > 0:
        return str(thumb_path)

    for ss in ("00:00:00.2", "0"):
        try:
            res = subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-loglevel",
                    "error",
                    "-ss",
                    ss,
                    "-i",
                    str(video_path),
                    "-frames:v",
                    "1",
                    "-vf",
                    "scale=240:-1",
                    str(thumb_path),
                ],
                capture_output=True,
                timeout=8,
            )
            if res.returncode == 0 and thumb_path.is_file() and thumb_path.stat().st_size > 0:
                return str(thumb_path)
        except Exception:
            pass
    return None


def _notify(title: str, body: str, icon: str = "camera-photo") -> None:
    if not shutil.which("notify-send"):
        return
    try:
        subprocess.Popen(
            ["notify-send", "-a", "HyprPerch", "-i", icon, title, body],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        pass


class CaptureService:
    """Gestiona capturas con grim/slurp/swappy y grabaciones con wf-recorder o Kooha."""

    def __init__(self, on_state_changed: Callable[[bool, int, str | None], None]) -> None:
        self._on_state_changed = on_state_changed
        self.is_recording = False
        self._proc: subprocess.Popen | None = None
        self._rec_path: Path | None = None
        self._elapsed = 0
        self._timer_id = 0
        self._lock = threading.Lock()

    def take_screenshot(
        self,
        mode: str,
        edit: bool,
        collapse_cb: Callable[[], None],
        done_cb: Callable[[str | None], None],
    ) -> None:
        """Colapsa la isla y captura área o pantalla completa guardando en ~/Pictures/Screenshots."""
        collapse_cb()

        def _after_collapse() -> bool:
            threading.Thread(
                target=self._run_screenshot,
                args=(mode, edit, done_cb),
                daemon=True,
            ).start()
            return False

        GLib.timeout_add(180, _after_collapse)

    def _run_screenshot(
        self,
        mode: str,
        edit: bool,
        done_cb: Callable[[str | None], None],
    ) -> None:
        _ensure_dirs()
        geom: str | None = None
        if mode == "area":
            if not shutil.which("slurp"):
                _notify("Error de captura", "slurp no está instalado")
                GLib.idle_add(done_cb, None)
                return
            try:
                res = subprocess.run(
                    ["slurp", *SLURP_ARGS],
                    capture_output=True,
                    text=True,
                    timeout=120,
                )
                geom = res.stdout.strip()
                if res.returncode != 0 or not geom:
                    GLib.idle_add(done_cb, None)
                    return
            except Exception:
                GLib.idle_add(done_cb, None)
                return

        if not shutil.which("grim"):
            _notify("Error de captura", "grim no está instalado")
            GLib.idle_add(done_cb, None)
            return

        stamp = dt.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        out_path = SCREENSHOTS_DIR / f"Screenshot_{stamp}.png"
        cmd = ["grim"]
        if geom:
            cmd.extend(["-g", geom])
        cmd.append(str(out_path))

        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
            if res.returncode != 0 or not out_path.is_file():
                GLib.idle_add(done_cb, None)
                return
        except Exception:
            GLib.idle_add(done_cb, None)
            return

        if shutil.which("wl-copy"):
            try:
                with out_path.open("rb") as fh:
                    subprocess.run(
                        ["wl-copy", "-t", "image/png"],
                        stdin=fh,
                        timeout=4,
                    )
            except Exception:
                pass

        if edit and shutil.which("swappy"):
            try:
                subprocess.Popen(
                    ["swappy", "-f", str(out_path), "-o", str(out_path)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
            except Exception:
                pass
        else:
            _notify(
                "Captura guardada",
                f"{out_path.name} (copiada al portapapeles)",
                icon=str(out_path),
            )

        GLib.idle_add(done_cb, str(out_path))

    def start_recording(
        self,
        mode: str,
        with_audio: bool,
        collapse_cb: Callable[[], None],
    ) -> None:
        """Inicia grabación con wf-recorder (o abre Kooha si no está instalado)."""
        with self._lock:
            if self.is_recording:
                return

        collapse_cb()

        if not shutil.which("wf-recorder"):
            def _launch_kooha() -> bool:
                if shutil.which("kooha"):
                    try:
                        subprocess.Popen(
                            ["kooha"],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            start_new_session=True,
                        )
                        _notify(
                            "Abriendo Kooha",
                            "Instala wf-recorder para grabación integrada",
                            icon="camera-video",
                        )
                    except Exception:
                        _notify("Grabador no disponible", "No se pudo abrir Kooha ni wf-recorder")
                else:
                    _notify(
                        "wf-recorder requerido",
                        "Instala wf-recorder o kooha para grabar pantalla",
                        icon="camera-video",
                    )
                return False

            GLib.timeout_add(180, _launch_kooha)
            return

        def _after_collapse() -> bool:
            threading.Thread(
                target=self._run_recording_start,
                args=(mode, with_audio),
                daemon=True,
            ).start()
            return False

        GLib.timeout_add(180, _after_collapse)

    def _spawn_wf(
        self,
        out_path: Path,
        geom: str | None,
        with_audio: bool,
        use_vaapi: bool,
    ) -> subprocess.Popen:
        cmd = ["wf-recorder", "-f", str(out_path)]
        if geom:
            cmd.extend(["-g", geom])
        if with_audio:
            monitor = _get_system_audio_monitor()
            cmd.append(f"--audio={monitor}" if monitor else "-a")
        if use_vaapi:
            cmd.extend(["-c", "h264_vaapi", "-d", "/dev/dri/renderD128"])
        else:
            cmd.extend(["-c", "libx264", "-p", "preset=ultrafast", "-p", "crf=20", "-x", "yuv420p"])
        return subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )

    def _run_recording_start(self, mode: str, with_audio: bool) -> None:
        _ensure_dirs()
        geom: str | None = None
        if mode == "area":
            if not shutil.which("slurp"):
                _notify("Error al grabar", "slurp no está instalado", icon="camera-video")
                return
            try:
                res = subprocess.run(
                    ["slurp", *SLURP_ARGS],
                    capture_output=True,
                    text=True,
                    timeout=120,
                )
                geom = res.stdout.strip()
                if res.returncode != 0 or not geom:
                    return
            except Exception:
                return

        stamp = dt.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        out_path = RECORDINGS_DIR / f"Recording_{stamp}.mp4"
        use_vaapi = _has_vaapi_driver()

        try:
            proc = self._spawn_wf(out_path, geom, with_audio, use_vaapi=use_vaapi)
            if use_vaapi:
                time.sleep(0.45)
                if proc.poll() is not None:
                    if out_path.exists():
                        out_path.unlink(missing_ok=True)
                    proc = self._spawn_wf(out_path, geom, with_audio, use_vaapi=False)
                    time.sleep(0.25)

            if proc.poll() is not None:
                err = ""
                if proc.stderr:
                    try:
                        err = proc.stderr.read().decode("utf-8", errors="replace").strip()
                    except Exception:
                        pass
                if out_path.exists():
                    out_path.unlink(missing_ok=True)
                _notify("Error al grabar", err or "wf-recorder finalizó inesperadamente", icon="camera-video")
                return
        except Exception as exc:
            _notify("Error al grabar", str(exc), icon="camera-video")
            return

        with self._lock:
            self._proc = proc
            self._rec_path = out_path
            self._elapsed = 0
            self.is_recording = True

        GLib.idle_add(self._on_recording_started_main)

    def _on_recording_started_main(self) -> bool:
        if self._timer_id:
            GLib.source_remove(self._timer_id)
        self._timer_id = GLib.timeout_add_seconds(1, self._on_tick)
        self._on_state_changed(True, 0, None)
        return False

    def _on_tick(self) -> bool:
        with self._lock:
            if not self.is_recording or self._proc is None:
                self._timer_id = 0
                return False
            if self._proc.poll() is not None:
                # Proceso terminó externamente
                self._timer_id = 0
                threading.Thread(target=self._finalize_recording, daemon=True).start()
                return False
            self._elapsed += 1
            elapsed = self._elapsed
        self._on_state_changed(True, elapsed, None)
        return True

    def stop_recording(self) -> None:
        """Detiene la grabación activa enviando SIGINT para cerrar el MP4 correctamente."""
        with self._lock:
            if not self.is_recording or self._proc is None:
                return
            proc = self._proc
            if self._timer_id:
                GLib.source_remove(self._timer_id)
                self._timer_id = 0

        try:
            proc.send_signal(signal.SIGINT)
        except Exception:
            pass

        threading.Thread(target=self._finalize_recording, daemon=True).start()

    def _finalize_recording(self) -> None:
        with self._lock:
            proc = self._proc
            out_path = self._rec_path
            self.is_recording = False
            self._proc = None
            self._rec_path = None
            self._elapsed = 0

        if proc is not None:
            try:
                proc.wait(timeout=6)
            except subprocess.TimeoutExpired:
                try:
                    proc.terminate()
                    proc.wait(timeout=2)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass
            except Exception:
                pass

        saved_str: str | None = None
        if out_path is not None and out_path.is_file() and out_path.stat().st_size > 0:
            saved_str = str(out_path)
            _generate_video_thumb(out_path)
            _notify("Grabación guardada", out_path.name, icon="camera-video")

        GLib.idle_add(self._on_state_changed, False, 0, saved_str)

    def list_recent_captures(self, limit: int = 2) -> list[tuple[str, str, bool]]:
        """Devuelve hasta `limit` capturas/grabaciones recientes: [(ruta_archivo, ruta_preview, es_video)]."""
        candidates: list[tuple[float, Path, bool]] = []
        active_path = self._rec_path

        if SCREENSHOTS_DIR.is_dir():
            for p in SCREENSHOTS_DIR.iterdir():
                if p.is_file() and p.suffix.lower() in IMAGE_EXTS:
                    try:
                        st = p.stat()
                        if st.st_size > 0:
                            candidates.append((st.st_mtime, p, False))
                    except OSError:
                        pass

        if RECORDINGS_DIR.is_dir():
            for p in RECORDINGS_DIR.iterdir():
                if p.is_file() and p.suffix.lower() in VIDEO_EXTS:
                    if active_path is not None and p == active_path:
                        continue
                    try:
                        st = p.stat()
                        if st.st_size > 0:
                            candidates.append((st.st_mtime, p, True))
                    except OSError:
                        pass

        candidates.sort(key=lambda item: item[0], reverse=True)
        results: list[tuple[str, str, bool]] = []
        for _mtime, path, is_video in candidates[:limit]:
            if is_video:
                thumb = _generate_video_thumb(path)
                results.append((str(path), thumb or "", True))
            else:
                results.append((str(path), str(path), False))
        return results
