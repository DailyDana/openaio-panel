"""Tanılama raporu: desteklenmeyen bir ekran/sorun için GitHub'a eklenecek JSON.

Yalnızca okunur bilgi toplar; cihazlara komut göndermez. Seri numarası, kullanıcı adı, bilgisayar adı,
dosya yolları gibi kişisel bilgi İÇERMEZ.
"""
from __future__ import annotations

import platform
import time

from .lcd import scan_vendor
from .version import APP_NAME, GITHUB_REPO, __version__


def _tt_rgb_plus_version() -> str | None:
    import winreg
    for root in (r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
                 r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, root) as k:
                for i in range(winreg.QueryInfoKey(k)[0]):
                    try:
                        with winreg.OpenKey(k, winreg.EnumKey(k, i)) as sk:
                            name = str(winreg.QueryValueEx(sk, "DisplayName")[0])
                            if "TT RGB PLUS" in name.upper():
                                return str(winreg.QueryValueEx(sk, "DisplayVersion")[0])
                    except OSError:
                        continue
        except OSError:
            continue
    return None


def collect(state: dict | None = None) -> dict:
    state = state or {}
    lcd = dict(state.get("lcd") or {})
    lcd.pop("devices", None)
    return {
        "app": APP_NAME,
        "version": __version__,
        "repo": GITHUB_REPO,
        "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "windows": platform.version(),
        "tt_rgb_plus": _tt_rgb_plus_version(),
        "thermaltake_hid_devices": scan_vendor(),
        "lcd_status": {k: lcd.get(k) for k in ("connected", "unsupported", "error", "firmware", "width", "height")},
        "hardware_status": (state.get("hw") or {}).get("error", ""),
        "fan_channels": [{"name": c.get("name"), "hw": c.get("hw"), "has_rpm": c.get("rpm") is not None}
                         for c in state.get("controls") or []],
        "how_to": "Attach this file to a new issue. If your screen is not supported, a USB capture of TT RGB Plus "
                  "sending an image helps most (see README).",
    }
