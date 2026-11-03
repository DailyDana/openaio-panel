"""Ayar dosyası: %APPDATA%\\OpenAIO-Panel\\config.json (atomik yazma, eksik alanlar varsayılanla tamamlanır)."""
from __future__ import annotations

import copy
import json
import os
import shutil
import threading
from pathlib import Path

_APPDATA = Path(os.environ.get("APPDATA", str(Path.home())))
APP_DIR = _APPDATA / "OpenAIO-Panel"
LEGACY_DIR = _APPDATA / "AIO-Panel"   # 0.1.x sürümlerinin klasörü


def _migrate_legacy() -> None:
    """Eski "AIO Panel" ayarlarını/medyasını ilk açılışta kopyalar (eski klasör yedek olarak kalır).
    Yalnızca program başlarken (main.py) çağrılır; içe aktarmada çalışmaz."""
    if APP_DIR.exists() or not LEGACY_DIR.is_dir():
        return
    try:
        shutil.copytree(LEGACY_DIR, APP_DIR, ignore=shutil.ignore_patterns("logs", "webview*", "diagnostics"))
    except OSError:
        pass
MEDIA_DIR = APP_DIR / "media"
LOG_DIR = APP_DIR / "logs"
CONFIG_PATH = APP_DIR / "config.json"

CPU_PKG = "auto:cpu"   # otomatik: Intel "CPU Package", AMD "Core (Tctl/Tdie)" ...

DEFAULTS: dict = {
    "lcd": {
        "enabled": True,
        "brightness": 66,
        "rotate": 0,            # 0/90/180/270: ekranın montaj yönü (yazılar dahil her şey döner)
        "angle": 0,             # 0..359: yalnızca medyayı (GIF/görsel) saat yönünde döndürür
        "media": [],            # dosya adları (MEDIA_DIR içinde) ya da tam yollar
        "active": 0,
        "slide_seconds": 0,     # 0 = slayt yok, yalnızca etkin medya
        "zoom": 100,
        "offset_x": 0,
        "offset_y": 0,
        "background": "#000000",
        "fps_cap": 25,
        "jpeg_quality": 85,
        "round_preview": True,
        "source": "media",      # media | monitor | window
        "mirror": {
            "monitor": 0,
            "window_title": "",
            "window_exe": "",
            "window_hwnd": 0,
            "client_only": True,    # pencerenin yalnız içerik alanı (çerçeve/başlık çubuğu olmadan)
            "fit": "contain",       # contain: tamamı sığar | cover: ekranı kaplar (kenarlar kırpılır)
            "fps": 15,
        },
    },
    "overlay": {
        "enabled": False,
        "dim": 0,               # medya üstüne koyu katman 0..80 (%)
        "widgets": [],
    },
    "fans": {
        "critical_sensor": CPU_PKG,
        "critical_temp": 90,
        "channels": {},         # control sensör kimliği -> kanal ayarı
        "names": {},            # control sensör kimliği -> kullanıcı adı (ör. "Pompa")
    },
    "web": {"port": 8787},
    "ui": {"lang": "auto"},   # auto | tr | en
    "update": {"auto_check": True, "skip_version": ""},
}

WIDGET_DEFAULTS = {
    "type": "sensor",          # sensor | clock | text
    "sensor": CPU_PKG,
    "label": "CPU",
    "text": "",
    "format": "%H:%M",
    "unit": "°C",
    "decimals": 0,
    "x": 240, "y": 240,
    "size": 64,
    "color": "#ffffff",
    "label_color": "#a0a8b8",
    "font": "bahnschrift",
    "layout": "stacked",       # stacked | inline | value
    "outline": True,
    "panel": False,
}

CHANNEL_DEFAULTS = {
    "mode": "bios",            # bios | fixed | curve
    "fixed": 60,
    "source": CPU_PKG,
    "points": [[30, 25], [50, 35], [65, 55], [75, 80], [85, 100]],
    "min": 20,
    "hysteresis": 3,
    "step_up": 10,             # % / sn
    "step_down": 3,            # % / sn
}


def deep_merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict) and k != "channels":
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def normalize(cfg: dict) -> dict:
    cfg = deep_merge(DEFAULTS, cfg)
    cfg["overlay"]["widgets"] = [deep_merge(WIDGET_DEFAULTS, w) for w in cfg["overlay"].get("widgets") or []]
    cfg["fans"]["channels"] = {k: deep_merge(CHANNEL_DEFAULTS, v)
                               for k, v in (cfg["fans"].get("channels") or {}).items()}
    lcd = cfg["lcd"]
    lcd["brightness"] = max(0, min(100, int(lcd["brightness"])))
    lcd["rotate"] = int(lcd["rotate"]) % 360 // 90 * 90
    lcd["fps_cap"] = max(1, min(30, int(lcd["fps_cap"])))
    lcd["jpeg_quality"] = max(40, min(95, int(lcd["jpeg_quality"])))
    lcd["zoom"] = max(10, min(400, int(lcd["zoom"])))
    lcd["angle"] = int(round(float(lcd["angle"]))) % 360
    if cfg["ui"]["lang"] not in ("auto", "tr", "en"):
        cfg["ui"]["lang"] = "auto"
    if lcd["source"] not in ("media", "monitor", "window"):
        lcd["source"] = "media"
    m = lcd["mirror"]
    m["fps"] = max(1, min(30, int(m["fps"])))
    m["fit"] = m["fit"] if m["fit"] in ("contain", "cover") else "contain"
    return cfg


class ConfigStore:
    def __init__(self, path: Path = CONFIG_PATH):
        self.path = Path(path)
        self.lock = threading.Lock()
        self.data = self._load()

    def _load(self) -> dict:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            raw = {}
        except (OSError, ValueError):
            # bozuk dosyayı kenara al, varsayılanla devam et
            try:
                self.path.replace(self.path.with_suffix(".bozuk.json"))
            except OSError:
                pass
            raw = {}
        return normalize(raw)

    def get(self) -> dict:
        with self.lock:
            return copy.deepcopy(self.data)

    def set(self, new: dict) -> dict:
        cfg = normalize(new)
        with self.lock:
            self.data = cfg
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, self.path)
        return copy.deepcopy(cfg)
