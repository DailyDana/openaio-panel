"""OpenAIO Panel giriş noktası.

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
from aio_panel.version import APP_NAME, __version__  # noqa: E402


def self_cmd(*args: str) -> list[str]:
    """Bu programı farklı bir kipte yeniden çalıştırma komutu (paketli exe ya da python main.py)."""
    if FROZEN:
        return [sys.executable, *args]
    return [sys.executable, str(ROOT / "main.py"), *args]

from aio_panel.config import LOG_DIR, _migrate_legacy  # noqa: E402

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
    if not single_instance("Global\\OpenAIOPanelGozcu"):
        log.info("zaten çalışıyor; panel açılıyor")
        show_panel()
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
    setup_logging("openaio-panel")
    log = logging.getLogger("aio.main")
    if not single_instance("Global\\OpenAIOPanelIsci"):
        log.error("işçi zaten çalışıyor")
        return 0
    if not is_admin():
        log.warning("yönetici değil: sıcaklık/fan okunamayabilir")

    from aio_panel import capture
    capture.ensure_dpi_aware()  # herhangi bir pencere (tepsi) oluşmadan önce
    from aio_panel.app import App
    from aio_panel.i18n import t
    from aio_panel.web import WebServer

    app = App()
    port = int(app.config()["web"]["port"])
    web = WebServer(app, port)
    port = web.port  # yedeğe düştüyse gerçek port
    _write_port(port)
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

        def install_update(icon, _item):
            app.updater.install()

        def update_label(_item):
            return t("tray_update", ver=app.updater.snapshot().get("latest") or "")

        menu = pystray.Menu(
            pystray.MenuItem(lambda it: t("tray_open"), lambda i, it: show_panel(), default=True),
            pystray.MenuItem(lambda it: t("tray_browser"), lambda i, it: open_url(url)),
            pystray.MenuItem(lambda it: t("tray_lcd"), toggle_lcd, checked=lambda it: app.config()["lcd"]["enabled"]),
            pystray.MenuItem(update_label, install_update,
                             visible=lambda it: bool(app.updater.snapshot().get("available"))),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(lambda it: t("tray_quit"), quit_all),
        )
        icon = pystray.Icon("openaio-panel", img, APP_NAME, menu)

        def notify_update(ver):
            try:
                icon.notify(t("upd_body"), t("upd_title", app=APP_NAME, ver=ver))
                icon.update_menu()
            except Exception:  # noqa: BLE001
                log.exception("bildirim gösterilemedi")

        app.updater.on_new = notify_update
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


WINDOW_TITLE = APP_NAME


def _port_file() -> Path:
    from aio_panel.config import APP_DIR
    return APP_DIR / "web-port"


def _write_port(port: int) -> None:
    """İşçinin gerçekten bağlandığı portu pencere/kısayol süreçleri için yazar."""
    try:
        _port_file().write_text(str(port), encoding="ascii")
    except OSError:
        logging.getLogger("aio.main").exception("port dosyası yazılamadı")


def panel_url() -> str:
    """Çalışan işçinin adresi: port dosyası, yoksa ayardaki port."""
    try:
        port = int(_port_file().read_text(encoding="ascii").strip())
    except (OSError, ValueError):
        try:
            import json
            from aio_panel.config import CONFIG_PATH
            port = int(json.loads(CONFIG_PATH.read_text(encoding="utf-8"))["web"]["port"])
        except Exception:  # noqa: BLE001
            port = 8787
    return f"http://127.0.0.1:{port}"


def show_panel() -> None:
    """Paneli ayrı bir süreçte kendi penceresinde açar (tepsi menüsü ve ikinci başlatma için)."""
    subprocess.Popen(self_cmd("--window"), cwd=str(ROOT), creationflags=CREATE_NO_WINDOW)


def _bring_existing_window() -> bool:
    user32 = ctypes.windll.user32
    user32.FindWindowExW.restype = ctypes.c_void_p
    user32.FindWindowExW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p]
    h = None
    while True:
        h = user32.FindWindowExW(None, h, None, WINDOW_TITLE)
        if not h:
            return False
        if user32.IsWindowVisible(ctypes.c_void_p(h)):
            user32.ShowWindow(ctypes.c_void_p(h), 9)  # SW_RESTORE
            user32.SetForegroundWindow(ctypes.c_void_p(h))
            return True


def panel_window(url: str | None = None) -> int:
    """Paneli WebView2 penceresinde gösterir; WebView2 yoksa tarayıcıda açar."""
    setup_logging("pencere")
    log = logging.getLogger("aio.pencere")
    url = url or panel_url()
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = ctypes.c_void_p
    mtx = k32.CreateMutexW(None, False, "Local\\OpenAIOPanelPencere")
    # 183: zaten var; 5: yükseltilmiş bir süreç oluşturmuş (erişim yok) -> pencere zaten açık
    if ctypes.get_last_error() in (183, 5) or not mtx:
        if _bring_existing_window():
            return 0
    try:
        import webview
        from aio_panel.config import APP_DIR
        store = APP_DIR / ("webview-admin" if is_admin() else "webview")
        pos = {"x": -3000, "y": -3000} if os.environ.get("AIO_TEST_OFFSCREEN") else {}  # yalnız otomatik test
        webview.create_window(WINDOW_TITLE, url, width=1460, height=960, min_size=(960, 640),
                              background_color="#0d1017", text_select=True, **pos)
        webview.start(gui="edgechromium", private_mode=False, storage_path=str(store))
    except Exception:  # noqa: BLE001
        log.exception("WebView2 penceresi açılamadı; tarayıcı kullanılıyor")
        open_url(url)
    return 0


def open_panel() -> int:
    """Kısayol için: program çalışmıyorsa zamanlanmış görevi tetikle, hazır olunca paneli aç."""
    import urllib.request

    def up() -> bool:
        try:
            urllib.request.urlopen(panel_url() + "/api/state", timeout=1)
            return True
        except OSError:
            return False

    if not up():
        subprocess.run(["schtasks", "/run", "/tn", APP_NAME], creationflags=CREATE_NO_WINDOW)
        for _ in range(40):
            time.sleep(0.5)
            if up():
                break
    if "--browser" in sys.argv:
        open_url(panel_url())
        return 0
    return panel_window()


if __name__ == "__main__":
    _migrate_legacy()  # 0.1.x "AIO Panel" ayarları -> OpenAIO-Panel (bir kez)
    if "--open" in sys.argv:
        sys.exit(open_panel())
    if "--window" in sys.argv:
        sys.exit(panel_window())
    if "--worker" in sys.argv:
        sys.exit(worker())
    if "--restore" in sys.argv:
        sys.exit(restore())
    sys.exit(supervise())
