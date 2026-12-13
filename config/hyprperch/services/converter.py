"""Servicio de conversión de archivos mediante CLI nativas (LibreOffice, ImageMagick, Poppler, FFmpeg)."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Callable

import gi

gi.require_version("GLib", "2.0")
from gi.repository import GLib

DOC_EXTS = {".docx", ".doc", ".odt", ".rtf", ".txt", ".md", ".html"}
SHEET_EXTS = {".xlsx", ".xls", ".ods", ".csv"}
SLIDE_EXTS = {".pptx", ".ppt", ".odp"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tiff", ".ico", ".svg"}
VIDEO_EXTS = {".mp4", ".mkv", ".webm", ".mov", ".avi"}
AUDIO_EXTS = {".mp3", ".wav", ".flac", ".ogg", ".m4a"}

EXT_MAP = {
    "PDF": ".pdf",
    "Text": ".txt",
    "RTF": ".rtf",
    "JPG": ".jpg",
    "PNG": ".png",
    "DOCX": ".docx",
    "ODT": ".odt",
    "CSV": ".csv",
    "WEBP": ".webp",
    "ICO": ".ico",
    "MP4": ".mp4",
    "WEBM": ".webm",
    "GIF": ".gif",
    "MP3": ".mp3",
    "WAV": ".wav",
    "FLAC": ".flac",
    "OGG": ".ogg",
}

CANONICAL_LABEL = {
    ".pdf": "PDF",
    ".txt": "Text",
    ".rtf": "RTF",
    ".jpg": "JPG",
    ".jpeg": "JPG",
    ".png": "PNG",
    ".docx": "DOCX",
    ".odt": "ODT",
    ".csv": "CSV",
    ".webp": "WEBP",
    ".ico": "ICO",
    ".mp4": "MP4",
    ".webm": "WEBM",
    ".gif": "GIF",
    ".mp3": "MP3",
    ".wav": "WAV",
    ".flac": "FLAC",
    ".ogg": "OGG",
}

OFFICE_FILTER = {
    "PDF": "pdf",
    "Text": "txt:Text (encoded):UTF8",
    "RTF": "rtf",
    "DOCX": "docx",
    "ODT": "odt",
    "CSV": "csv",
}


def get_target_formats(src_path: str) -> list[str]:
    """Devuelve la lista de formatos destino compatibles según la extensión del archivo."""
    ext = Path(src_path).suffix.lower()
    current = CANONICAL_LABEL.get(ext, "")

    if ext in DOC_EXTS:
        options = ["PDF", "Text", "RTF", "JPG", "PNG", "DOCX", "ODT"]
    elif ext in SHEET_EXTS:
        options = ["PDF", "CSV", "PNG", "JPG"]
    elif ext in SLIDE_EXTS:
        options = ["PDF", "PNG", "JPG"]
    elif ext == ".pdf":
        options = ["PNG", "JPG", "Text"]
    elif ext in IMAGE_EXTS:
        options = ["PNG", "JPG", "WEBP", "PDF", "ICO"]
    elif ext in VIDEO_EXTS:
        options = ["MP4", "WEBM", "GIF", "MP3", "WAV"]
    elif ext in AUDIO_EXTS:
        options = ["MP3", "WAV", "FLAC", "OGG"]
    else:
        return []

    return [fmt for fmt in options if fmt != current]


def _unique_dest_path(src: Path, target_label: str) -> Path:
    suffix = EXT_MAP[target_label]
    candidate = src.with_suffix(suffix)
    if not candidate.exists():
        return candidate
    idx = 1
    while True:
        alt = src.with_name(f"{src.stem}_{idx}{suffix}")
        if not alt.exists():
            return alt
        idx += 1


def _run_libreoffice(src: Path, fmt_filter: str, outdir: Path) -> Path:
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        raise RuntimeError("libreoffice no está instalado")
    cmd = [
        soffice,
        "--headless",
        "-env:UserInstallation=file:///tmp/hyprperch_lo_profile",
        "--convert-to",
        fmt_filter,
        "--outdir",
        str(outdir),
        str(src),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if res.returncode != 0:
        err = res.stderr.strip() or res.stdout.strip() or "Error en LibreOffice"
        raise RuntimeError(err)

    target_ext = "." + fmt_filter.split(":", 1)[0].lower()
    expected = outdir / f"{src.stem}{target_ext}"
    if expected.is_file() and expected.stat().st_size > 0:
        return expected

    for cand in outdir.iterdir():
        if cand.is_file() and cand.stat().st_size > 0:
            return cand
    raise RuntimeError("LibreOffice no generó archivo de salida")


def _pdf_to_raster(pdf_path: Path, target_label: str, outdir: Path) -> Path:
    pdftoppm = shutil.which("pdftoppm")
    if not pdftoppm:
        raise RuntimeError("pdftoppm no está instalado")
    flag = "-png" if target_label == "PNG" else "-jpeg"
    ext = ".png" if target_label == "PNG" else ".jpg"
    stem = outdir / "page_out"
    res = subprocess.run(
        [pdftoppm, flag, "-r", "150", "-singlefile", str(pdf_path), str(stem)],
        capture_output=True,
        text=True,
        timeout=45,
    )
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or "Error en pdftoppm")
    out = outdir / f"page_out{ext}"
    if not out.is_file() or out.stat().st_size == 0:
        raise RuntimeError("pdftoppm no generó imagen de salida")
    return out


def _convert_sync(src_path: str, target_label: str) -> str:
    src = Path(src_path)
    if not src.is_file():
        raise RuntimeError("El archivo origen no existe")
    if target_label not in EXT_MAP:
        raise RuntimeError(f"Formato no soportado: {target_label}")

    ext = src.suffix.lower()
    dst = _unique_dest_path(src, target_label)

    with tempfile.TemporaryDirectory(prefix="hyprperch_conv_") as tmp:
        tmpdir = Path(tmp)

        if ext in DOC_EXTS or ext in SHEET_EXTS or ext in SLIDE_EXTS:
            if target_label in {"PNG", "JPG"}:
                tmp_pdf = _run_libreoffice(src, "pdf", tmpdir)
                rendered = _pdf_to_raster(tmp_pdf, target_label, tmpdir)
                shutil.move(str(rendered), str(dst))
                return str(dst)

            fmt_filter = OFFICE_FILTER.get(target_label)
            if not fmt_filter:
                raise RuntimeError(f"Conversión no soportada: {target_label}")
            converted = _run_libreoffice(src, fmt_filter, tmpdir)
            shutil.move(str(converted), str(dst))
            return str(dst)

        if ext == ".pdf":
            if target_label == "Text":
                pdftotext = shutil.which("pdftotext")
                if not pdftotext:
                    raise RuntimeError("pdftotext no está instalado")
                res = subprocess.run(
                    [pdftotext, str(src), str(dst)],
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                if res.returncode != 0 or not dst.is_file():
                    raise RuntimeError(res.stderr.strip() or "Error en pdftotext")
                return str(dst)

            if target_label in {"PNG", "JPG"}:
                rendered = _pdf_to_raster(src, target_label, tmpdir)
                shutil.move(str(rendered), str(dst))
                return str(dst)

        if ext in IMAGE_EXTS:
            magick = shutil.which("magick") or shutil.which("convert")
            if not magick:
                raise RuntimeError("ImageMagick (magick) no está instalado")
            cmd = [magick, f"{src}[0]"]
            if target_label == "JPG":
                cmd.extend(["-background", "white", "-alpha", "remove", "-alpha", "off"])
            elif target_label == "ICO":
                cmd.extend(["-define", "icon:auto-resize=256,128,64,48,32,16"])
            cmd.append(str(dst))
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
            if res.returncode != 0 or not dst.is_file() or dst.stat().st_size == 0:
                if dst.exists():
                    dst.unlink(missing_ok=True)
                raise RuntimeError(res.stderr.strip() or "Error convirtiendo imagen")
            return str(dst)

        if ext in VIDEO_EXTS or ext in AUDIO_EXTS:
            ffmpeg = shutil.which("ffmpeg")
            if not ffmpeg:
                raise RuntimeError("ffmpeg no está instalado")
            cmd = [ffmpeg, "-y", "-loglevel", "error", "-i", str(src)]
            if target_label == "GIF":
                cmd.extend(["-vf", "fps=12,scale=640:-1:flags=lanczos", "-loop", "0"])
            elif target_label in {"MP3", "WAV", "FLAC", "OGG"}:
                cmd.append("-vn")
            cmd.append(str(dst))
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
            if res.returncode != 0 or not dst.is_file() or dst.stat().st_size == 0:
                if dst.exists():
                    dst.unlink(missing_ok=True)
                raise RuntimeError(res.stderr.strip() or "Error convirtiendo multimedia")
            return str(dst)

    raise RuntimeError("Tipo de archivo no compatible")


def convert_file_async(
    src_path: str,
    target_label: str,
    on_done: Callable[[bool, str], None],
) -> None:
    """Ejecuta la conversión en segundo plano e invoca `on_done(ok, ruta_o_error)` en GTK."""

    def _worker() -> None:
        try:
            out = _convert_sync(src_path, target_label)
            GLib.idle_add(on_done, True, out)
        except Exception as exc:
            GLib.idle_add(on_done, False, str(exc))

    threading.Thread(target=_worker, daemon=True).start()
