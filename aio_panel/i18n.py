"""Sunucu tarafı metinleri (durum/hata mesajları, LCD uyarı karesi, tepsi menüsü) — Türkçe / İngilizce.

Dil seçimi (config ui.lang): "tr" | "en" | "auto".
"auto": kurulum programının yazdığı HKLM\\SOFTWARE\\OpenAIO Panel\\Language, yoksa Windows arayüz dili.
"""
from __future__ import annotations

import ctypes

_lang = "en"

MSG: dict[str, tuple[str, str]] = {
    # LCD
    "lcd_not_found": ("Desteklenen bir LCD bulunamadı", "No supported LCD found"),
    # güncelleme
    "upd_title": ("{app} {ver} çıktı", "{app} {ver} is available"),
    "upd_body": ("Güncellemek için paneli aç.", "Open the panel to update."),
    "upd_no_asset": ("sürümde kurulum dosyası yok", "the release has no installer"),
    "upd_no_hash": ("sürümde SHA-256 dosyası yok; güvenlik için kurulmadı", "the release has no SHA-256 file; not installed for safety"),
    "upd_bad_hash": ("indirilen dosyanın SHA-256 değeri tutmuyor", "SHA-256 of the download does not match"),
    "upd_bad_url": ("beklenmeyen indirme adresi", "unexpected download address"),
    "upd_dev": ("geliştirme kopyasında otomatik kurulum yok; sürüm sayfasından indir", "no auto-install in a development copy; download from the release page"),
    "tray_update": ("{ver} sürümüne güncelle", "Update to {ver}"),
    "lcd_open_failed": ("LCD açılamadı (hata {err})", "Could not open the LCD (error {err})"),
    "lcd_write": ("LCD yazma hatası {err}", "LCD write error {err}"),
    "lcd_timeout": ("LCD yazma zaman aşımı", "LCD write timed out"),
    "lcd_feature": ("LCD komutu başarısız", "LCD command failed"),
    "lcd_unsupported": ("Ekran tanındı ama bu sürümü desteklenmiyor (cevap {info}). Hakkında sekmesinden tanılama dosyası oluşturup paylaşırsan eklenebilir.",
                        "Screen found but this revision is not supported (reply {info}). Create a diagnostics file in the About tab and share it so it can be added."),
    "tt_running": ("TT RGB Plus açık: ekranı o kullanıyor", "TT RGB Plus is running and is using the screen"),
    "file_missing": ("dosya yok: {name}", "file not found: {name}"),
    "media_failed": ("medya açılamadı: {e}", "could not open media: {e}"),
    "error": ("hata: {e}", "error: {e}"),
    # yansıtma
    "mirror": ("yansıtma: {e}", "mirroring: {e}"),
    "mirror_frame": ("Yansıtma yapılamadı\n{e}", "Mirroring unavailable\n{e}"),
    "win_closed": ("pencere kapandı", "window closed"),
    "win_minimized": ("pencere simge durumunda", "window is minimized"),
    "win_not_found": ("pencere bulunamadı", "window not found"),
    "win_zero": ("pencere boyutu sıfır", "window has zero size"),
    "capture_failed": ("yakalama başarısız", "capture failed"),
    "no_monitor": ("monitör bulunamadı", "no monitor found"),
    "monitor_label": ("Monitör {n}", "Monitor {n}"),
    # donanım
    "starting": ("başlatılıyor", "starting"),
    "sensors_failed": ("sensörler açılamadı: {e}", "could not open sensors: {e}"),
    "critical": ("KRİTİK SICAKLIK: fanlar %100", "CRITICAL TEMPERATURE: fans at 100%"),
    "no_pawnio": ("PawnIO sürücüsü kurulu değil: işlemci sıcaklığı ve fanlar okunamaz",
                  "PawnIO driver is not installed: CPU temperature and fans cannot be read"),
    # fan durumları
    "r_bios": ("BIOS", "BIOS"),
    "r_critical": ("KRİTİK SICAKLIK", "CRITICAL TEMP"),
    "r_no_sensor": ("sensör yok", "no sensor"),
    "r_fixed": ("sabit", "fixed"),
    "r_unknown": ("bilinmeyen mod", "unknown mode"),
    "r_write": ("yazılamadı: {e}", "write failed: {e}"),
    # web
    "bad_type": ("desteklenmeyen dosya türü", "unsupported file type"),
    "too_big": ("istek çok büyük", "request too large"),
    # tepsi
    "tray_open": ("Paneli aç", "Open panel"),
    "tray_browser": ("Tarayıcıda aç", "Open in browser"),
    "tray_lcd": ("LCD açık", "LCD on"),
    "tray_quit": ("Çık (fanlar BIOS'a döner)", "Quit (fans return to BIOS)"),
}

DAYS = {
    "tr": ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"],
    "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
}


def installer_lang() -> str | None:
    import winreg
    for key in (r"SOFTWARE\OpenAIO Panel", r"SOFTWARE\AIO Panel"):   # yeni ad, sonra eski (0.1.x)
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as k:
                v = str(winreg.QueryValueEx(k, "Language")[0]).lower()
                if v in ("tr", "en"):
                    return v
        except OSError:
            continue
    return None


def windows_lang() -> str:
    try:
        lid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        return "tr" if (lid & 0x3FF) == 0x1F else "en"
    except (AttributeError, OSError):
        return "en"


def resolve(pref: str | None) -> str:
    if pref in ("tr", "en"):
        return pref
    return installer_lang() or windows_lang()


def set_lang(pref: str | None) -> str:
    global _lang
    _lang = resolve(pref)
    return _lang


def lang() -> str:
    return _lang


def t(key: str, **kw) -> str:
    pair = MSG.get(key)
    if pair is None:
        return key
    s = pair[0] if _lang == "tr" else pair[1]
    return s.format(**kw) if kw else s
