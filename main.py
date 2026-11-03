"""AIO Panel giriş noktası.

  pythonw main.py            -> gözcü: işçiyi başlatır; işçi çökerse fanları BIOS'a verip yeniden başlatır
  pythonw main.py --worker   -> asıl uygulama (LCD + sensör/fan + web paneli + tepsi simgesi)
  python  main.py --restore  -> tüm fan kanallarını BIOS'a geri verir ve çıkar
Yönetici yetkisi gerekir (fan/sıcaklık için PawnIO). Otomatik başlatma: install-autostart.ps1
"""
from __future__ import annotations

import ctypes
import logging
import os
import subprocess
import sys
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

FROZEN = getattr(sys, "frozen", False)
ROOT = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parent
if not FROZEN:
    sys.path.insert(0, str(ROOT))
__version__ = "0.1.0"


def self_cmd(*args: str) -> list[str]:
    """Bu programı farklı bir kipte yeniden çalıştırma komutu (paketli exe ya da python main.py)."""
    if FROZEN:
        return [sys.executable, *args]
    return [sys.executable, str(ROOT / "main.py"), *args]

from aio_panel.config import LOG_DIR  # noqa: E402

CREATE_NO_WINDOW = 0x08000000


def setup_logging(name: str) -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    h = RotatingFileHandler(LOG_DIR / f"{name}.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(h)
    if sys.stderr is not None and sys.stdout is not None:
        root.addHandler(logging.StreamHandler())


def single_instance(name: str):
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = ctypes.c_void_p
    h = k32.CreateMutexW(None, False, name)
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        return None
    return h


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except OSError:
        return False


def open_url(url: str) -> None:
    # Yükseltilmiş süreçten tarayıcıyı yönetici olarak açmamak için explorer'a devret
    subprocess.Popen(["explorer.exe", url], creationflags=CREATE_NO_WINDOW)


# ---------------- gözcü ----------------
def supervise() -> int:
    setup_logging("gozcu")
    log = logging.getLogger("aio.gozcu")
    if not single_instance("Global\\AIOPanelGozcu"):
        log.info("zaten çalışıyor; panel açılıyor")
        open_url("http://127.0.0.1:8787")
        return 0
    restarts: list[float] = []
    while True:
        log.info("işçi başlatılıyor")
        p = subprocess.Popen(self_cmd("--worker"), cwd=str(ROOT), creationflags=CREATE_NO_WINDOW)
        rc = p.wait()
        if rc == 0:
            log.info("işçi normal kapandı")
            return 0
        log.error("işçi beklenmedik şekilde kapandı (kod %s); fanlar BIOS'a veriliyor", rc)
        subprocess.run(self_cmd("--restore"), cwd=str(ROOT), creationflags=CREATE_NO_WINDOW, timeout=120)
        now = time.time()
        restarts = [t for t in restarts if now - t < 600] + [now]
        if len(restarts) > 5:
            log.error("10 dakikada 5'ten fazla çöküş: vazgeçiliyor (fanlar BIOS'ta)")
            return 1
        time.sleep(3 * len(restarts))


def restore() -> int:
    setup_logging("gozcu")
    from aio_panel.sensors import restore_all_defaults
    restore_all_defaults()
    logging.getLogger("aio.gozcu").info("fan kanalları BIOS'a geri verildi")
    return 0


# ---------------- işçi ----------------
def worker() -> int:
    setup_logging("aio-panel")
    log = logging.getLogger("aio.main")
    if not single_instance("Global\\AIOPanelIsci"):
        log.error("işçi zaten çalışıyor")
        return 0
    if not is_admin():
        log.warning("yönetici değil: sıcaklık/fan okunamayabilir")

    from aio_panel import capture
    capture.ensure_dpi_aware()  # herhangi bir pencere (tepsi) oluşmadan önce
    from aio_panel.app import App
    from aio_panel.web import WebServer

    app = App()
    port = int(app.config()["web"]["port"])
    web = WebServer(app, port)
    web.start()
    app.start()
    url = f"http://127.0.0.1:{port}"
    log.info("hazır: %s", url)

    exit_code = {"v": 0}

    def quit_all(icon=None, _item=None):
        app.shutdown()
        web.stop()
        if icon is not None:
            icon.stop()

    try:
        import pystray
        from PIL import Image, ImageDraw

        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.ellipse((4, 4, 60, 60), fill=(20, 26, 40, 255), outline=(0, 210, 160, 255), width=6)
        d.ellipse((24, 24, 40, 40), fill=(0, 210, 160, 255))

        def toggle_lcd(icon, _item):
            cfg = app.config()
            cfg = dict(cfg, lcd=dict(cfg["lcd"], enabled=not cfg["lcd"]["enabled"]))
            app.apply_config(cfg)

        menu = pystray.Menu(
            pystray.MenuItem("Paneli aç", lambda i, it: open_url(url), default=True),
            pystray.MenuItem("LCD açık", toggle_lcd, checked=lambda it: app.config()["lcd"]["enabled"]),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Çık (fanlar BIOS'a döner)", quit_all),
        )
        icon = pystray.Icon("aio-panel", img, "AIO Panel", menu)
        icon.run()
    except Exception:  # noqa: BLE001
        log.exception("tepsi simgesi açılamadı; simgesiz çalışılıyor")
        try:
            while not app.stop.is_set():
                time.sleep(1)
        except KeyboardInterrupt:
            pass
    finally:
        if not app.stop.is_set():
            quit_all()
    log.info("kapandı")
    return exit_code["v"]


def open_panel() -> int:
    """Kısayol için: çalışıyorsa paneli aç; değilse zamanlanmış görevi tetikle, hazır olunca aç."""
    import urllib.request
    url = "http://127.0.0.1:8787"

    def up() -> bool:
        try:
            urllib.request.urlopen(url + "/api/state", timeout=1)
            return True
        except OSError:
            return False

    if not up():
        subprocess.run(["schtasks", "/run", "/tn", "AIO Panel"], creationflags=CREATE_NO_WINDOW)
        for _ in range(40):
            time.sleep(0.5)
            if up():
                break
    open_url(url)
    return 0


if __name__ == "__main__":
    if "--open" in sys.argv:
        sys.exit(open_panel())
    if "--worker" in sys.argv:
        sys.exit(worker())
    if "--restore" in sys.argv:
        sys.exit(restore())
    sys.exit(supervise())
