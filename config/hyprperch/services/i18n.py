"""Localización automática según el idioma del entorno de escritorio (en / es)."""

from __future__ import annotations

import locale
import os

_CURRENT_LANG = "en"

STRINGS: dict[str, dict[str, str]] = {
    "en": {
        "layer_shell_error": "ERROR: gtk4-layer-shell is not active (run via bin/hyprperch with LD_PRELOAD).",
        "tab_music": "󰝚  Music",
        "tab_shelf": "󰆓  Shelf",
        "tab_calendar": "󰃭  Calendar",
        "tab_tools": "󰖷  Tools",
        "tab_clipboard": "󰅌  Clip",
        "tab_notes": "󰎞  Notes",
        "pin_tooltip": "Pin island open (SUPER+I)",
        "close_tooltip": "Close",
        "rec_pill_tooltip": "Click to stop recording",
        "music_idle_title": "No active playback",
        "music_idle_sub": "Open a media player or Cantata",
        "music_player_fallback": "Player",
        "music_unknown_artist": "Unknown artist",
        "music_searching_lyrics": "Searching lyrics...",
        "music_switch_player_tip": "Active player (click to switch)",
        "shelf_count": "{n} in shelf",
        "shelf_copy": "Copy",
        "shelf_move": "Move",
        "shelf_clear": "Clear",
        "shelf_empty_hint": "Drop files here to keep and drag them later",
        "cal_placeholder": "call mum 6pm",
        "cal_today": "Today",
        "cal_tomorrow": "Tomorrow",
        "cal_yesterday": "Yesterday",
        "cal_week_fmt": "{rel} · W{week:02d}",
        "cal_empty_day": "No reminders for this day",
        "cal_dow": "Mon,Tue,Wed,Thu,Fri,Sat,Sun",
        "cal_reminder_title": "Reminder",
        "cal_reminder_notif": "⏰ Reminder",
        "tools_screenshot": "Screenshot",
        "tools_open_shots": "Open screenshots folder",
        "tools_area": "󰆞  Area",
        "tools_area_tip": "Click: capture area | Right-click: edit with Swappy",
        "tools_screen": "󰍹  Screen",
        "tools_screen_tip": "Capture full screen",
        "tools_record_hdr": "Screen record",
        "tools_audio_tip": "Include system audio",
        "tools_open_recs": "Open recordings folder",
        "tools_rec_area": "●  Area",
        "tools_rec_area_tip": "Record screen region",
        "tools_rec_screen": "●  Screen",
        "tools_rec_screen_tip": "Record full screen",
        "tools_rec_stop": "■  Stop  {mm:02d}:{ss:02d}",
        "tools_osd_shot": "📸 Screenshot saved",
        "tools_osd_rec": "🎬 Recording saved",
        "tools_thumb_tip": "{name}\nClick: open | Drag to share",
        "tools_convert": "Convert files",
        "tools_clear_file": "Remove file",
        "tools_drop_hint": "Drop a file here",
        "tools_pick_btn": "Choose file…",
        "tools_pick_title": "Choose file to convert",
        "tools_make_it": "Make it...",
        "tools_no_formats": "No compatible target formats",
        "tools_converting": "Converting to {fmt}...",
        "tools_open_output_tip": "Click to open {path}",
        "tools_convert_err": "Conversion failed",
        "clip_search_placeholder": "Search clipboard...",
        "clip_refresh_tip": "Refresh history",
        "clip_clear_tip": "Clear history (keeps pinned)",
        "clip_empty": "Clipboard history is empty",
        "clip_binary": "[Binary content]",
        "clip_copied_osd": "📋 Copied to clipboard",
        "notes_title": "Quick notes",
        "notes_autosave": "Autosave",
        "notes_editing": "Editing...",
        "notes_saved": "Autosaved ✓",
        "notes_error": "Save error",
        "rec_err_title": "Capture error",
        "rec_missing_slurp": "slurp is not installed",
        "rec_missing_grim": "grim is not installed",
        "rec_shot_title": "Screenshot saved",
        "rec_shot_body": "{name} (copied to clipboard)",
        "rec_kooha_title": "Opening Kooha",
        "rec_kooha_body": "Install wf-recorder for built-in recording",
        "rec_unavailable_title": "Recorder unavailable",
        "rec_unavailable_body": "Could not launch Kooha or wf-recorder",
        "rec_required_title": "wf-recorder required",
        "rec_required_body": "Install wf-recorder or kooha to record your screen",
        "rec_start_err_title": "Recording error",
        "rec_wf_failed": "wf-recorder exited unexpectedly",
        "rec_saved_title": "Recording saved",
        "conv_no_lo": "libreoffice is not installed",
        "conv_lo_err": "LibreOffice conversion error",
        "conv_lo_empty": "LibreOffice produced no output file",
        "conv_no_pdftoppm": "pdftoppm is not installed",
        "conv_pdftoppm_err": "pdftoppm error",
        "conv_pdftoppm_empty": "pdftoppm produced no output image",
        "conv_missing_src": "Source file does not exist",
        "conv_unsupported_fmt": "Unsupported format: {fmt}",
        "conv_unsupported_conv": "Unsupported conversion: {fmt}",
        "conv_no_pdftotext": "pdftotext is not installed",
        "conv_pdftotext_err": "pdftotext error",
        "conv_no_magick": "ImageMagick (magick) is not installed",
        "conv_img_err": "Image conversion failed",
        "conv_no_ffmpeg": "ffmpeg is not installed",
        "conv_media_err": "Media conversion failed",
        "conv_incompatible": "Unsupported file type",
    },
    "es": {
        "layer_shell_error": "ERROR: gtk4-layer-shell no está activo (ejecuta vía bin/hyprperch con LD_PRELOAD).",
        "tab_music": "󰝚  Música",
        "tab_shelf": "󰆓  Archivos",
        "tab_calendar": "󰃭  Agenda",
        "tab_tools": "󰖷  Útiles",
        "tab_clipboard": "󰅌  Clips",
        "tab_notes": "󰎞  Notas",
        "pin_tooltip": "Fijar isla abierta (SUPER+I)",
        "close_tooltip": "Cerrar",
        "rec_pill_tooltip": "Clic para detener grabación",
        "music_idle_title": "Sin reproducción activa",
        "music_idle_sub": "Abre un reproductor multimedia o Cantata",
        "music_player_fallback": "Reproductor",
        "music_unknown_artist": "Artista desconocido",
        "music_searching_lyrics": "Buscando letra...",
        "music_switch_player_tip": "Reproductor activo (clic para cambiar)",
        "shelf_count": "{n} en el estante",
        "shelf_copy": "Copiar",
        "shelf_move": "Mover",
        "shelf_clear": "Limpiar",
        "shelf_empty_hint": "Suelta archivos aquí para guardarlos y arrastrarlos luego",
        "cal_placeholder": "llamar a mamá 6pm",
        "cal_today": "Hoy",
        "cal_tomorrow": "Mañana",
        "cal_yesterday": "Ayer",
        "cal_week_fmt": "{rel} · S{week:02d}",
        "cal_empty_day": "Sin recordatorios para este día",
        "cal_dow": "Lun,Mar,Mié,Jue,Vie,Sáb,Dom",
        "cal_reminder_title": "Recordatorio",
        "cal_reminder_notif": "⏰ Recordatorio",
        "tools_screenshot": "Captura",
        "tools_open_shots": "Abrir carpeta de capturas",
        "tools_area": "󰆞  Área",
        "tools_area_tip": "Clic: capturar área | Clic derecho: editar con Swappy",
        "tools_screen": "󰍹  Pantalla",
        "tools_screen_tip": "Capturar pantalla completa",
        "tools_record_hdr": "Grabar pantalla",
        "tools_audio_tip": "Incluir audio del sistema",
        "tools_open_recs": "Abrir carpeta de grabaciones",
        "tools_rec_area": "●  Área",
        "tools_rec_area_tip": "Grabar región de pantalla",
        "tools_rec_screen": "●  Pantalla",
        "tools_rec_screen_tip": "Grabar pantalla completa",
        "tools_rec_stop": "■  Detener  {mm:02d}:{ss:02d}",
        "tools_osd_shot": "📸 Captura lista",
        "tools_osd_rec": "🎬 Grabación guardada",
        "tools_thumb_tip": "{name}\nClic: abrir | Arrastra para compartir",
        "tools_convert": "Convertir archivos",
        "tools_clear_file": "Quitar archivo",
        "tools_drop_hint": "Arrastra un archivo aquí",
        "tools_pick_btn": "Elegir archivo…",
        "tools_pick_title": "Elegir archivo para convertir",
        "tools_make_it": "Convertir a...",
        "tools_no_formats": "Formato sin destinos compatibles",
        "tools_converting": "Convirtiendo a {fmt}...",
        "tools_open_output_tip": "Clic para abrir {path}",
        "tools_convert_err": "Error al convertir",
        "clip_search_placeholder": "Buscar en portapapeles...",
        "clip_refresh_tip": "Actualizar historial",
        "clip_clear_tip": "Limpiar historial (conserva fijados)",
        "clip_empty": "No hay elementos en el portapapeles",
        "clip_binary": "[Contenido binario]",
        "clip_copied_osd": "📋 Copiado al portapapeles",
        "notes_title": "Notas rápidas",
        "notes_autosave": "Guardado automático",
        "notes_editing": "Editando...",
        "notes_saved": "Guardado automático ✓",
        "notes_error": "Error al guardar",
        "rec_err_title": "Error de captura",
        "rec_missing_slurp": "slurp no está instalado",
        "rec_missing_grim": "grim no está instalado",
        "rec_shot_title": "Captura guardada",
        "rec_shot_body": "{name} (copiada al portapapeles)",
        "rec_kooha_title": "Abriendo Kooha",
        "rec_kooha_body": "Instala wf-recorder para grabación integrada",
        "rec_unavailable_title": "Grabador no disponible",
        "rec_unavailable_body": "No se pudo abrir Kooha ni wf-recorder",
        "rec_required_title": "wf-recorder requerido",
        "rec_required_body": "Instala wf-recorder o kooha para grabar pantalla",
        "rec_start_err_title": "Error al grabar",
        "rec_wf_failed": "wf-recorder finalizó inesperadamente",
        "rec_saved_title": "Grabación guardada",
        "conv_no_lo": "libreoffice no está instalado",
        "conv_lo_err": "Error en LibreOffice",
        "conv_lo_empty": "LibreOffice no generó archivo de salida",
        "conv_no_pdftoppm": "pdftoppm no está instalado",
        "conv_pdftoppm_err": "Error en pdftoppm",
        "conv_pdftoppm_empty": "pdftoppm no generó imagen de salida",
        "conv_missing_src": "El archivo origen no existe",
        "conv_unsupported_fmt": "Formato no soportado: {fmt}",
        "conv_unsupported_conv": "Conversión no soportada: {fmt}",
        "conv_no_pdftotext": "pdftotext no está instalado",
        "conv_pdftotext_err": "Error en pdftotext",
        "conv_no_magick": "ImageMagick (magick) no está instalado",
        "conv_img_err": "Error convirtiendo imagen",
        "conv_no_ffmpeg": "ffmpeg no está instalado",
        "conv_media_err": "Error convirtiendo multimedia",
        "conv_incompatible": "Tipo de archivo no compatible",
    },
}


def init_locale() -> str:
    """Configura el locale del sistema y determina el idioma activo ('en' o 'es')."""
    global _CURRENT_LANG
    try:
        locale.setlocale(locale.LC_ALL, "")
    except locale.Error:
        pass

    raw = (
        os.environ.get("LC_ALL")
        or os.environ.get("LC_MESSAGES")
        or os.environ.get("LANG")
        or ""
    ).strip()
    if not raw:
        try:
            raw = (locale.getlocale()[0] or "").strip()
        except Exception:
            raw = ""

    _CURRENT_LANG = "es" if raw.lower().startswith("es") else "en"
    return _CURRENT_LANG


def get_lang() -> str:
    """Devuelve el código de idioma activo ('en' o 'es')."""
    return _CURRENT_LANG


def tr(key: str, **kwargs) -> str:
    """Traduce `key` según el idioma activo del escritorio."""
    table = STRINGS.get(_CURRENT_LANG, STRINGS["en"])
    template = table.get(key) or STRINGS["en"].get(key, key)
    if kwargs:
        return template.format(**kwargs)
    return template


init_locale()
