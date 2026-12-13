"""Parser de recordatorios en lenguaje natural (español e inglés)."""

from __future__ import annotations

import re
from datetime import datetime, timedelta

_WEEKDAYS = {
    "lunes": 0, "lun": 0, "monday": 0, "mon": 0,
    "martes": 1, "mar": 1, "tuesday": 1, "tue": 1,
    "miercoles": 2, "miércoles": 2, "mie": 2, "wednesday": 2, "wed": 2,
    "jueves": 3, "jue": 3, "thursday": 3, "thu": 3,
    "viernes": 4, "vie": 4, "friday": 4, "fri": 4,
    "sabado": 5, "sábado": 5, "sab": 5, "saturday": 5, "sat": 5,
    "domingo": 6, "dom": 6, "sunday": 6, "sun": 6,
}

_REL_RE = re.compile(
    r"\b(?:en|in)\s+(\d+)\s*(m|min|mins|minuto|minutos|minute|minutes|h|hr|hrs|hora|horas|hour|hours)\b",
    re.IGNORECASE,
)
_ISO_DATE_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_DM_DATE_RE = re.compile(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b")
_DAY_WORD_RE = re.compile(
    r"\b(pasado\s+ma[ñn]ana|ma[ñn]ana|manana|tomorrow|hoy|today|"
    r"lunes|lun|martes|mar|mi[eé]rcoles|mie|jueves|jue|viernes|vie|s[aá]bado|sab|domingo|dom|"
    r"monday|mon|tuesday|tue|wednesday|wed|thursday|thu|friday|fri|saturday|sat|sunday|sun)\b",
    re.IGNORECASE,
)
_TIME_RE = re.compile(
    r"(?:\b(?:a\s+las|at)\s+)?\b(\d{1,2})(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)?\b",
    re.IGNORECASE,
)


def parse_reminder(raw: str, now: datetime | None = None) -> tuple[str, datetime] | None:
    """Interpreta texto libre como (título, fecha_hora) o None si está vacío."""
    text = (raw or "").strip()
    if not text:
        return None

    ref = (now or datetime.now()).replace(second=0, microsecond=0)
    working = text

    # 1. Tiempo relativo: "en 30m", "in 2 hours"
    m_rel = _REL_RE.search(working)
    if m_rel:
        amount = int(m_rel.group(1))
        unit = m_rel.group(2).lower()
        delta = timedelta(hours=amount) if unit.startswith("h") else timedelta(minutes=amount)
        target = ref + delta
        cleaned = (working[: m_rel.start()] + " " + working[m_rel.end() :]).strip()
        return (_clean_title(cleaned), target)

    # 2. Fecha explícita o palabra de día
    target_date = ref.date()
    has_explicit_date = False

    m_iso = _ISO_DATE_RE.search(working)
    if m_iso:
        try:
            target_date = datetime(int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))).date()
            has_explicit_date = True
            working = working[: m_iso.start()] + " " + working[m_iso.end() :]
        except ValueError:
            pass

    if not has_explicit_date:
        m_dm = _DM_DATE_RE.search(working)
        if m_dm:
            day = int(m_dm.group(1))
            month = int(m_dm.group(2))
            yr_str = m_dm.group(3)
            year = int(yr_str) + (2000 if yr_str and len(yr_str) == 2 else 0) if yr_str else ref.year
            try:
                candidate = datetime(year, month, day).date()
                if not yr_str and candidate < ref.date():
                    candidate = datetime(year + 1, month, day).date()
                target_date = candidate
                has_explicit_date = True
                working = working[: m_dm.start()] + " " + working[m_dm.end() :]
            except ValueError:
                pass

    if not has_explicit_date:
        m_day = _DAY_WORD_RE.search(working)
        if m_day:
            token = m_day.group(1).lower()
            has_explicit_date = True
            if "pasado" in token:
                target_date = ref.date() + timedelta(days=2)
            elif token in ("mañana", "manana", "tomorrow"):
                target_date = ref.date() + timedelta(days=1)
            elif token in ("hoy", "today"):
                target_date = ref.date()
            elif token in _WEEKDAYS:
                wanted = _WEEKDAYS[token]
                ahead = (wanted - ref.weekday()) % 7
                if ahead == 0:
                    ahead = 7
                target_date = ref.date() + timedelta(days=ahead)
            working = working[: m_day.start()] + " " + working[m_day.end() :]

    # 3. Hora explícita ("6pm", "18:30", "a las 9", "at 14:00")
    hour, minute = 9, 0
    has_time = False
    for m_time in _TIME_RE.finditer(working):
        h = int(m_time.group(1))
        mins = int(m_time.group(2) or 0)
        ampm = (m_time.group(3) or "").lower().replace(".", "")
        matched_str = m_time.group(0).lower()
        # Evitar tomar números sueltos de texto (ej. "comprar 2 panes") salvo que tenga ':', 'am/pm' o 'a las/at'
        if not m_time.group(2) and not ampm and not ("a las" in matched_str or "at " in matched_str):
            continue
        if mins > 59 or h > 23:
            continue
        if ampm == "pm" and h < 12:
            h += 12
        elif ampm == "am" and h == 12:
            h = 0
        hour, minute = h, mins
        has_time = True
        working = working[: m_time.start()] + " " + working[m_time.end() :]
        break

    if not has_explicit_date and not has_time:
        # Si no indicó fecha ni hora, asumir hoy en 1 hora (o mañana 09:00 si pasa medianoche)
        target = ref + timedelta(hours=1)
        return (_clean_title(text), target)

    if not has_time:
        # Solo indicó día: si es hoy y ya pasaron las 09:00, poner +1 hora; si futuro, 09:00
        if target_date == ref.date():
            target = ref + timedelta(hours=1)
        else:
            target = datetime.combine(target_date, datetime.min.time()).replace(hour=9, minute=0)
        return (_clean_title(working), target)

    target = datetime.combine(target_date, datetime.min.time()).replace(hour=hour, minute=minute)
    if not has_explicit_date and target <= ref:
        target += timedelta(days=1)

    return (_clean_title(working), target)


def _clean_title(raw: str) -> str:
    cleaned = re.sub(r"\s+", " ", raw).strip(" ,.-")
    cleaned = re.sub(r"^(?:a\s+las|para\s+el|el|para|at|on)\s+", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+(?:a\s+las|para\s+el|el|para|at|on)$", "", cleaned, flags=re.IGNORECASE)
    return cleaned.strip(" ,.-") or "Recordatorio"
