"""Módulo Calendario + Recordatorios en lenguaje natural con alertas."""

from __future__ import annotations

import calendar
import json
import subprocess
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Callable

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk, Pango

from services.i18n import tr
from services.reminder_parser import parse_reminder

REMINDERS_STORE = Path.home() / ".local" / "share" / "hyprperch" / "reminders.json"


class CalendarModule(Gtk.Box):
    """Calendario mensual, agenda diaria y entrada de recordatorios NLP."""

    def __init__(self, on_osd_alert: Callable[[str], None]) -> None:
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        self._on_osd_alert = on_osd_alert
        today = date.today()
        self._last_today = today
        self._view_year = today.year
        self._view_month = today.month
        self._selected_date = today
        self._last_clock_str = ""
        self._reminders: list[dict] = []

        self._load_reminders()
        self._build_ui()
        self._refresh_all()
        self.refresh_clock()
        GLib.timeout_add_seconds(10, self._check_due_reminders)

    def _build_ui(self) -> None:
        # Columna izquierda: detalle del día + lista + entrada NLP
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        left.set_hexpand(True)

        # Cabecera estilo PixelPerch: número grande + Weekday / Today · Wnn / Hora en vivo
        date_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        date_hdr.set_margin_bottom(2)
        self._lbl_big_day = Gtk.Label(label="")
        self._lbl_big_day.add_css_class("cal-big-day")
        self._lbl_big_day.set_valign(Gtk.Align.CENTER)

        day_meta = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        day_meta.set_valign(Gtk.Align.CENTER)
        self._lbl_weekday = Gtk.Label(label="")
        self._lbl_weekday.set_xalign(0.0)
        self._lbl_weekday.add_css_class("cal-weekday")

        self._lbl_week_info = Gtk.Label(label="")
        self._lbl_week_info.set_xalign(0.0)
        self._lbl_week_info.add_css_class("cal-meta")

        self._lbl_live_clock = Gtk.Label(label="")
        self._lbl_live_clock.set_xalign(0.0)
        self._lbl_live_clock.add_css_class("cal-clock")

        day_meta.append(self._lbl_weekday)
        day_meta.append(self._lbl_week_info)
        day_meta.append(self._lbl_live_clock)

        date_hdr.append(self._lbl_big_day)
        date_hdr.append(day_meta)
        left.append(date_hdr)

        # Lista de recordatorios del día
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_min_content_height(88)
        scrolled.set_max_content_height(124)
        scrolled.set_vexpand(True)
        self._rem_list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        scrolled.set_child(self._rem_list_box)
        left.append(scrolled)

        # Vista previa interpretada (oculta cuando está vacía)
        self._lbl_preview = Gtk.Label(label="")
        self._lbl_preview.set_xalign(0.0)
        self._lbl_preview.set_ellipsize(Pango.EllipsizeMode.END)
        self._lbl_preview.add_css_class("rem-preview")
        self._lbl_preview.set_visible(False)
        left.append(self._lbl_preview)

        # Entrada tipo píldora (+ call mum 6pm)
        pill_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        pill_box.add_css_class("cal-input-pill")

        lbl_plus = Gtk.Label(label="+")
        lbl_plus.add_css_class("cal-input-plus")

        self._entry = Gtk.Entry()
        self._entry.set_placeholder_text(tr("cal_placeholder"))
        self._entry.set_hexpand(True)
        self._entry.add_css_class("cal-pill-entry")
        self._entry.connect("changed", lambda *_: self._update_preview())
        self._entry.connect("activate", lambda *_: self._add_from_entry())

        pill_box.append(lbl_plus)
        pill_box.append(self._entry)
        left.append(pill_box)

        self.append(left)

        # Columna derecha: calendario mensual
        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        right.set_valign(Gtk.Align.START)

        nav = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self._lbl_month = Gtk.Label(label="")
        self._lbl_month.set_xalign(0.0)
        self._lbl_month.set_hexpand(True)
        self._lbl_month.add_css_class("cal-month-title")

        self._btn_today = Gtk.Button(label=tr("cal_today"))
        self._btn_today.add_css_class("cal-today-btn")
        self._btn_today.connect("clicked", lambda *_: self._go_today())

        btn_prev = Gtk.Button(label="‹")
        btn_prev.add_css_class("cal-nav-btn")
        btn_prev.connect("clicked", lambda *_: self._shift_month(-1))

        btn_next = Gtk.Button(label="›")
        btn_next.add_css_class("cal-nav-btn")
        btn_next.connect("clicked", lambda *_: self._shift_month(1))

        nav.append(self._lbl_month)
        nav.append(self._btn_today)
        nav.append(btn_prev)
        nav.append(btn_next)
        right.append(nav)

        self._grid = Gtk.Grid()
        self._grid.set_column_spacing(3)
        self._grid.set_row_spacing(2)
        right.append(self._grid)

        self.append(right)

    def refresh_clock(self) -> bool:
        now = datetime.now()
        c_str = now.strftime("%I:%M %p").lstrip("0")
        if c_str != self._last_clock_str:
            self._last_clock_str = c_str
            self._lbl_live_clock.set_text(c_str)
        if now.date() != self._last_today:
            self._last_today = now.date()
            self._refresh_all()
        return True

    def _go_today(self) -> None:
        today = date.today()
        self._view_year = today.year
        self._view_month = today.month
        self._selected_date = today
        self._refresh_all()

    def _shift_month(self, delta: int) -> None:
        m = self._view_month + delta
        y = self._view_year
        if m < 1:
            m = 12
            y -= 1
        elif m > 12:
            m = 1
            y += 1
        self._view_year = y
        self._view_month = m
        self._refresh_calendar_grid()

    def _select_day(self, d: date) -> None:
        self._selected_date = d
        self._view_year = d.year
        self._view_month = d.month
        self._refresh_all()

    def _update_preview(self) -> None:
        txt = self._entry.get_text().strip()
        if not txt:
            self._lbl_preview.set_text("")
            self._lbl_preview.set_visible(False)
            return
        parsed = parse_reminder(txt)
        if parsed:
            title, dt = parsed
            self._lbl_preview.set_text(f"📅 {dt.strftime('%d/%m %H:%M')} — {title}")
            self._lbl_preview.set_visible(True)
        else:
            self._lbl_preview.set_text("")
            self._lbl_preview.set_visible(False)

    def _add_from_entry(self) -> None:
        txt = self._entry.get_text().strip()
        if not txt:
            return
        parsed = parse_reminder(txt)
        if not parsed:
            return
        title, dt = parsed
        self._reminders.append({
            "id": uuid.uuid4().hex[:8],
            "title": title,
            "due": dt.isoformat(timespec="minutes"),
            "notified": False,
        })
        self._reminders.sort(key=lambda r: r.get("due", ""))
        self._save_reminders()
        self._entry.set_text("")
        self._lbl_preview.set_text("")
        self._lbl_preview.set_visible(False)
        self._selected_date = dt.date()
        self._view_year = dt.year
        self._view_month = dt.month
        self._refresh_all()

    def _delete_reminder(self, rem_id: str) -> None:
        self._reminders = [r for r in self._reminders if r.get("id") != rem_id]
        self._save_reminders()
        self._refresh_all()

    def _refresh_all(self) -> None:
        self._refresh_day_panel()
        self._refresh_calendar_grid()

    def _relative_day_label(self, d: date, today: date) -> str:
        if d == today:
            return tr("cal_today")
        if d == today + timedelta(days=1):
            return tr("cal_tomorrow")
        if d == today - timedelta(days=1):
            return tr("cal_yesterday")
        return d.strftime("%d %b")

    def _refresh_day_panel(self) -> None:
        d = self._selected_date
        today = date.today()
        iso_week = d.isocalendar()[1]
        self._lbl_big_day.set_text(str(d.day))
        self._lbl_weekday.set_text(d.strftime("%A").capitalize())
        rel = self._relative_day_label(d, today)
        self._lbl_week_info.set_text(tr("cal_week_fmt", rel=rel, week=iso_week))

        while child := self._rem_list_box.get_first_child():
            self._rem_list_box.remove(child)

        day_prefix = d.isoformat()
        day_items = [r for r in self._reminders if r.get("due", "").startswith(day_prefix)]

        if not day_items:
            empty = Gtk.Label(label=tr("cal_empty_day"))
            empty.set_xalign(0.0)
            empty.add_css_class("section-muted")
            self._rem_list_box.append(empty)
            return

        for rem in day_items:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            row.add_css_class("rem-row")

            lbl_bell = Gtk.Label(label="󰂚")
            lbl_bell.add_css_class("rem-bell")

            try:
                due_dt = datetime.fromisoformat(rem["due"])
                due_time = due_dt.strftime("%I:%M %p").lstrip("0")
            except Exception:
                due_time = rem.get("due", "")[11:16] or "--:--"

            lbl_t = Gtk.Label(label=due_time)
            lbl_t.add_css_class("rem-time")

            lbl_title = Gtk.Label(label=rem.get("title", ""))
            lbl_title.set_xalign(0.0)
            lbl_title.set_hexpand(True)
            lbl_title.set_ellipsize(Pango.EllipsizeMode.END)
            lbl_title.set_max_width_chars(18)
            lbl_title.add_css_class("rem-title")

            btn_del = Gtk.Button(label="×")
            btn_del.add_css_class("shelf-remove")
            btn_del.connect("clicked", lambda *_, rid=rem["id"]: self._delete_reminder(rid))

            row.append(lbl_bell)
            row.append(lbl_t)
            row.append(lbl_title)
            row.append(btn_del)
            self._rem_list_box.append(row)

    def _refresh_calendar_grid(self) -> None:
        while child := self._grid.get_first_child():
            self._grid.remove(child)

        today = date.today()
        self._lbl_month.set_text(
            datetime(self._view_year, self._view_month, 1).strftime("%B %Y").capitalize()
        )
        self._btn_today.set_visible(
            self._selected_date != today
            or self._view_month != today.month
            or self._view_year != today.year
        )

        for col, hdr in enumerate(tr("cal_dow").split(",")):
            lbl = Gtk.Label(label=hdr)
            lbl.add_css_class("cal-dow")
            self._grid.attach(lbl, col, 0, 1, 1)

        rem_dates = {r.get("due", "")[:10] for r in self._reminders if r.get("due")}
        cal = calendar.Calendar(firstweekday=0)
        for row_idx, week in enumerate(cal.monthdatescalendar(self._view_year, self._view_month), start=1):
            for col_idx, day_date in enumerate(week):
                btn = Gtk.Button()
                btn.add_css_class("cal-day")
                btn.set_halign(Gtk.Align.CENTER)
                btn.set_valign(Gtk.Align.CENTER)
                btn.set_size_request(28, 28)
                if day_date.month != self._view_month:
                    btn.add_css_class("muted")
                if day_date == self._selected_date and day_date != today:
                    btn.add_css_class("selected")
                if day_date == today:
                    btn.add_css_class("today")

                overlay = Gtk.Overlay()
                lbl_num = Gtk.Label(label=str(day_date.day))
                lbl_num.set_halign(Gtk.Align.CENTER)
                lbl_num.set_valign(Gtk.Align.CENTER)
                overlay.set_child(lbl_num)

                if day_date.isoformat() in rem_dates:
                    dot = Gtk.Label(label="•")
                    dot.set_halign(Gtk.Align.CENTER)
                    dot.set_valign(Gtk.Align.END)
                    dot.add_css_class("cal-dot-dark" if day_date == today else "cal-dot")
                    overlay.add_overlay(dot)

                btn.set_child(overlay)
                btn.connect("clicked", lambda *_, dd=day_date: self._select_day(dd))
                self._grid.attach(btn, col_idx, row_idx, 1, 1)

    def _check_due_reminders(self) -> bool:
        self.refresh_clock()
        now = datetime.now()
        updated = False
        for rem in self._reminders:
            if rem.get("notified"):
                continue
            try:
                due = datetime.fromisoformat(rem["due"])
            except Exception:
                continue
            if due <= now:
                rem["notified"] = True
                updated = True
                title = rem.get("title", tr("cal_reminder_title"))
                subprocess.Popen(
                    ["notify-send", "-u", "critical", "-a", "HyprPerch", tr("cal_reminder_notif"), title],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                self._on_osd_alert(f"⏰ {title}")
        if updated:
            self._save_reminders()
        return True

    def _load_reminders(self) -> None:
        try:
            if REMINDERS_STORE.is_file():
                data = json.loads(REMINDERS_STORE.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    self._reminders = data
        except Exception:
            self._reminders = []

    def _save_reminders(self) -> None:
        try:
            REMINDERS_STORE.parent.mkdir(parents=True, exist_ok=True)
            REMINDERS_STORE.write_text(
                json.dumps(self._reminders, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except Exception:
            pass
