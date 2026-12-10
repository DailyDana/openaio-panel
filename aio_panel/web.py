"""Yerel ayar paneli: http://127.0.0.1:<port>  (stdlib http.server + SSE).

Güvenlik: yalnızca 127.0.0.1'e bağlanır; Host başlığı localhost olmalı (DNS rebinding'e karşı);
değiştiren her istek "X-AIO: 1" başlığı ister (başka sitelerin tarayıcı üzerinden istek atmasına karşı).
"""
from __future__ import annotations

import json
import logging
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from . import i18n
from .config import MEDIA_DIR
from .i18n import t

log = logging.getLogger("aio.web")
STATIC = Path(__file__).resolve().parent / "static"
MAX_UPLOAD = 300 * 1024 * 1024
MEDIA_EXT = {".gif", ".png", ".jpg", ".jpeg", ".webp", ".bmp", ".apng"}


def safe_name(name: str) -> str:
    name = Path(unquote(name)).name
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
    return name[:120] or "medya"


def make_handler(app):
    class H(BaseHTTPRequestHandler):
        server_version = "OpenAIOPanel/1"

        def log_message(self, fmt, *args):  # sessiz
            pass

        # --- yardımcılar ---
        def _host_ok(self) -> bool:
            host = (self.headers.get("Host") or "").split(":")[0].lower()
            return host in ("127.0.0.1", "localhost")

        def _send(self, code: int, body: bytes, ctype: str = "application/json; charset=utf-8", extra=None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, code=200):
            self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

        def _body(self, limit=2 * 1024 * 1024) -> bytes:
            n = int(self.headers.get("Content-Length") or 0)
            if n > limit:
                raise ValueError(t("too_big"))
            return self.rfile.read(n)

        def _media_list(self):
            MEDIA_DIR.mkdir(parents=True, exist_ok=True)
            return sorted(p.name for p in MEDIA_DIR.iterdir() if p.suffix.lower() in MEDIA_EXT)

        # --- GET ---
        def do_GET(self):
            if not self._host_ok():
                return self._send(403, b"{}")
            u = urlparse(self.path)
            if u.path in ("/", "/index.html"):
                return self._send(200, (STATIC / "index.html").read_bytes(), "text/html; charset=utf-8")
            if u.path == "/api/state":
                st = app.state()
                with app.lock:
                    st["sensors"] = app.meta
                st["config"] = app.config()
                st["lang"] = i18n.lang()
                st["media_files"] = self._media_list()
                return self._json(st)
            if u.path == "/api/diagnostics":
                from . import diag
                body = json.dumps(diag.collect(app.state()), ensure_ascii=False, indent=2).encode("utf-8")
                fname = time.strftime("openaio-panel-diagnostics-%Y%m%d-%H%M%S.json")
                return self._send(200, body, "application/json; charset=utf-8",
                                  {"Content-Disposition": f'attachment; filename="{fname}"'})
            if u.path == "/api/monitors":
                from . import capture
                return self._json(capture.list_monitors())
            if u.path == "/api/windows":
                from . import capture
                return self._json(capture.list_windows())
            if u.path == "/preview.jpg":
                p = app.preview
                if not p:
                    return self._send(204, b"")
                return self._send(200, p, "image/jpeg")
            if u.path.startswith("/media/"):
                f = MEDIA_DIR / safe_name(u.path[7:])
                if f.is_file():
                    return self._send(200, f.read_bytes(), "application/octet-stream")
                return self._send(404, b"{}")
            if u.path == "/api/events":
                return self._sse()
            return self._send(404, b"{}")

        def _sse(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            try:
                while not app.stop.is_set():
                    data = json.dumps(app.state(), ensure_ascii=False)
                    self.wfile.write(f"data: {data}\n\n".encode("utf-8"))
                    self.wfile.flush()
                    time.sleep(1)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                pass

        # --- POST ---
        def do_POST(self):
            if not self._host_ok() or self.headers.get("X-AIO") != "1":
                return self._send(403, b'{"error":"yasak"}')
            u = urlparse(self.path)
            try:
                if u.path == "/api/config":
                    cfg = json.loads(self._body())
                    return self._json({"config": app.apply_config(cfg)})
                if u.path == "/api/upload":
                    q = parse_qs(u.query)
                    name = safe_name((q.get("name") or ["medya"])[0])
                    if Path(name).suffix.lower() not in MEDIA_EXT:
                        return self._json({"error": t("bad_type")}, 400)
                    data = self._body(MAX_UPLOAD)
                    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
                    dst = MEDIA_DIR / name
                    stem, suf, k = dst.stem, dst.suffix, 1
                    while dst.exists():
                        dst = MEDIA_DIR / f"{stem}-{k}{suf}"
                        k += 1
                    dst.write_bytes(data)
                    return self._json({"name": dst.name})
                if u.path == "/api/diagnostics/save":
                    # panel penceresi (WebView2) dosya indirmez: %APPDATA%\OpenAIO-Panel\diagnostics'e kaydet, Gezgin'de göster
                    import subprocess
                    from . import diag
                    from .config import APP_DIR
                    d = APP_DIR / "diagnostics"
                    d.mkdir(parents=True, exist_ok=True)
                    f = d / time.strftime("openaio-panel-diagnostics-%Y%m%d-%H%M%S.json")
                    f.write_text(json.dumps(diag.collect(app.state()), ensure_ascii=False, indent=2), encoding="utf-8")
                    subprocess.Popen(["explorer.exe", "/select,", str(f)], creationflags=0x08000000)
                    return self._json({"path": str(f)})
                if u.path == "/api/update/check":
                    return self._json(app.updater.check())
                if u.path == "/api/update/install":
                    return self._json(app.updater.install())
                if u.path == "/api/media/delete":
                    name = safe_name(json.loads(self._body()).get("name", ""))
                    f = MEDIA_DIR / name
                    if f.is_file():
                        f.unlink()
                    return self._json({"ok": True})
            except (ValueError, OSError) as e:
                return self._json({"error": str(e)}, 400)
            return self._send(404, b"{}")

    return H


# Ayarlı port alınamazsa sırayla denenecek yedekler. Windows (Hyper-V/WSL) TCP port
# aralıklarını açılışta rastgele ayırabiliyor; ayrılmış porta bind WinError 10013 verir.
# Yedekler sabit tutuldu ki panelin adresi (ve WebView2 depolaması) açılıştan açılışa
# mümkün olduğunca aynı kalsın. Hepsi doluysa son çare 0: boş portu işletim sistemi seçer.
FALLBACK_PORTS = (27870, 37870, 47870, 0)


class WebServer:
    def __init__(self, app, port: int):
        handler = make_handler(app)
        last_err: OSError | None = None
        for p in (port, *(fp for fp in FALLBACK_PORTS if fp != port)):
            try:
                self.httpd = ThreadingHTTPServer(("127.0.0.1", p), handler)
                break
            except OSError as e:  # 10013 (ayrılmış/izin yok), 10048 (kullanımda)
                last_err = e
                log.warning("port %d alınamadı (%s), sıradaki deneniyor", p, e)
        else:
            raise last_err  # type: ignore[misc]
        self.port = self.httpd.server_address[1]
        self.httpd.daemon_threads = True
        self.thread = threading.Thread(target=self.httpd.serve_forever, name="web", daemon=True)

    def start(self):
        self.thread.start()

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()
