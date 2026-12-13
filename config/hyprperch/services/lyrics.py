"""Cliente asíncrono LRCLIB y parser LRC con caché local."""

from __future__ import annotations

import bisect
import hashlib
import json
import re
import threading
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable

from gi.repository import GLib

CACHE_DIR = Path.home() / ".cache" / "hyprperch" / "lyrics"
_LRC_TAG_RE = re.compile(r"\[(\d{1,3}):(\d{2})(?:[.:](\d{1,3}))?\]")
_TOPIC_RE = re.compile(r"\s*-\s*topic$", re.IGNORECASE)
_HEADERS = {"User-Agent": "HyprPerch/1.0 (https://github.com/desktop-for-developer)"}


def parse_lrc(lrc_text: str) -> list[tuple[float, str]]:
    """Convierte texto LRC con marcas [mm:ss.xx] en una lista ordenada (segundos, texto)."""
    if not lrc_text:
        return []
    entries: list[tuple[float, str]] = []
    for raw_line in lrc_text.splitlines():
        tags = list(_LRC_TAG_RE.finditer(raw_line))
        if not tags:
            continue
        lyric = _LRC_TAG_RE.sub("", raw_line).strip()
        if not lyric:
            continue
        for match in tags:
            mins = int(match.group(1))
            secs = int(match.group(2))
            frac_str = match.group(3) or "0"
            frac = int(frac_str) / (10 ** len(frac_str))
            entries.append((mins * 60.0 + secs + frac, lyric))
    entries.sort(key=lambda item: item[0])
    return entries


def get_active_lines(lines: list[tuple[float, str]], pos_sec: float) -> tuple[str, str]:
    """Devuelve (línea_actual, línea_siguiente) según la posición en segundos."""
    if not lines:
        return ("", "")
    timestamps = [t for t, _ in lines]
    idx = bisect.bisect_right(timestamps, pos_sec) - 1
    if idx < 0:
        return ("♪ ...", lines[0][1])
    current = lines[idx][1]
    nxt = lines[idx + 1][1] if idx + 1 < len(lines) else ""
    return (current, nxt)


def _cache_path(artist: str, title: str) -> Path:
    key = f"{artist.strip().lower()}::{title.strip().lower()}"
    digest = hashlib.sha1(key.encode("utf-8")).hexdigest()
    return CACHE_DIR / f"{digest}.json"


def _clean_artist(artist: str) -> str:
    return _TOPIC_RE.sub("", (artist or "").strip()).strip()


def fetch_lyrics_async(
    artist: str,
    title: str,
    callback: Callable[[str, list[tuple[float, str]]], None],
) -> None:
    """Obtiene letras sincronizadas desde caché local o lrclib.net sin bloquear GTK."""
    clean_title = (title or "").strip()
    clean_artist = _clean_artist(artist)
    track_key = f"{(artist or '').strip()}::{clean_title}"
    if not clean_title:
        GLib.idle_add(callback, track_key, [])
        return

    cpath = _cache_path(clean_artist, clean_title)
    if cpath.exists():
        try:
            cached = json.loads(cpath.read_text(encoding="utf-8"))
            parsed = parse_lrc(cached.get("syncedLyrics", ""))
            GLib.idle_add(callback, track_key, parsed)
            return
        except Exception:
            pass

    def _worker() -> None:
        synced = ""
        try:
            params = urllib.parse.urlencode(
                {"artist_name": clean_artist, "track_name": clean_title}
            )
            url = f"https://lrclib.net/api/get?{params}"
            req = urllib.request.Request(url, headers=_HEADERS)
            with urllib.request.urlopen(req, timeout=4.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                synced = data.get("syncedLyrics") or ""
        except Exception:
            synced = ""

        if not synced:
            try:
                q = f"{clean_artist} {clean_title}".strip()
                params = urllib.parse.urlencode({"q": q})
                url = f"https://lrclib.net/api/search?{params}"
                req = urllib.request.Request(url, headers=_HEADERS)
                with urllib.request.urlopen(req, timeout=4.0) as resp:
                    results = json.loads(resp.read().decode("utf-8"))
                if isinstance(results, list):
                    for item in results:
                        cand = (item.get("syncedLyrics") or "") if isinstance(item, dict) else ""
                        if cand:
                            synced = cand
                            break
            except Exception:
                pass

        try:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            cpath.write_text(
                json.dumps({"artist": clean_artist, "title": clean_title, "syncedLyrics": synced}),
                encoding="utf-8",
            )
        except Exception:
            pass

        GLib.idle_add(callback, track_key, parse_lrc(synced))

    threading.Thread(target=_worker, name="HyprPerchLyrics", daemon=True).start()
