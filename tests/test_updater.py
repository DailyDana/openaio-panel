import hashlib
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aio_panel import updater  # noqa: E402
from aio_panel.version import __version__  # noqa: E402


def test_versions():
    assert updater.parse_version("v1.2.3") == (1, 2, 3)
    assert updater.parse_version("0.2") == (0, 2, 0)
    assert updater.parse_version("bozuk") == (0,)
    assert updater.is_newer("v0.10.0", "0.9.9")
    assert not updater.is_newer("0.2.0", "0.2.0")
    assert not updater.is_newer("v0.1.9", "0.2.0")


def test_pick_assets():
    rel = {"assets": [{"name": "OpenAIO-Panel-Setup-1.2.0.exe"}, {"name": "OpenAIO-Panel-Setup-1.2.0.exe.sha256"},
                      {"name": "source.zip"}]}
    exe, sha = updater.pick_assets(rel)
    assert exe["name"].endswith(".exe") and sha["name"].endswith(".sha256")
    assert updater.pick_assets({"assets": []}) == (None, None)


# ---------- sahte GitHub sunucusu ----------
class _Srv:
    def __init__(self, release, files):
        srv = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path == "/latest":
                    if srv.release is None:
                        self.send_response(404); self.end_headers(); return
                    body = json.dumps(srv.release).encode()
                elif self.path in srv.files:
                    body = srv.files[self.path]
                else:
                    self.send_response(404); self.end_headers(); return
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.release, self.files = release, files
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()


@pytest.fixture
def fake(monkeypatch):
    payload = b"MZ fake installer"
    srv = _Srv(None, {})
    rel = {"tag_name": "v99.0.0", "body": "Yenilikler", "html_url": srv.base + "/rel",
           "assets": [{"name": "OpenAIO-Panel-Setup-99.0.0.exe", "browser_download_url": srv.base + "/dl/setup.exe"},
                      {"name": "OpenAIO-Panel-Setup-99.0.0.exe.sha256", "browser_download_url": srv.base + "/dl/setup.sha"}]}
    srv.release = rel
    srv.files = {"/dl/setup.exe": payload,
                 "/dl/setup.sha": (hashlib.sha256(payload).hexdigest() + "  OpenAIO-Panel-Setup-99.0.0.exe").encode()}
    monkeypatch.setattr(updater, "API", srv.base + "/latest")
    monkeypatch.setattr(updater, "DOWNLOAD_PREFIX", srv.base + "/dl/")
    yield srv
    srv.close()


def test_check_finds_new_version_and_notifies_once(fake):
    cfg = {"update": {"auto_check": True, "skip_version": ""}}
    u = updater.Updater(lambda: cfg, frozen=True)
    seen = []
    u.on_new = seen.append
    st = u.check()
    assert st["available"] and st["latest"] == "99.0.0" and st["notes"] == "Yenilikler"
    u.check()
    assert seen == ["99.0.0"]  # aynı sürüm için bir kez bildirim


def test_skip_version(fake):
    cfg = {"update": {"skip_version": "99.0.0"}}
    st = updater.Updater(lambda: cfg, frozen=True).check()
    assert st["latest"] == "99.0.0" and not st["available"]


def test_no_release_is_not_an_error(fake):
    fake.release = None
    st = updater.Updater(lambda: {}, frozen=True).check()
    assert not st["available"] and st["error"] == ""


def test_install_rejects_bad_hash_and_foreign_url(fake, monkeypatch):
    started = []
    monkeypatch.setattr(updater.subprocess, "Popen", lambda *a, **k: started.append(a))
    u = updater.Updater(lambda: {}, frozen=True)
    u.check()
    fake.files["/dl/setup.sha"] = b"0" * 64 + b"  x.exe"
    u.install()
    for _ in range(50):
        if u.snapshot()["status"] == "idle" and u.snapshot()["error"]:
            break
        time.sleep(0.05)
    assert u.snapshot()["error"] and not started  # sağlama tutmadı -> çalıştırılmadı

    u2 = updater.Updater(lambda: {}, frozen=True)
    u2.check()
    monkeypatch.setattr(updater, "DOWNLOAD_PREFIX", "https://github.com/someone-else/")
    assert u2.install()["error"] and not started


def test_install_runs_verified_installer(fake, monkeypatch):
    started = []
    monkeypatch.setattr(updater.subprocess, "Popen", lambda *a, **k: started.append(a[0]))
    u = updater.Updater(lambda: {}, frozen=True)
    u.check()
    u.install()
    for _ in range(50):
        if started:
            break
        time.sleep(0.05)
    assert started and "/SILENT" in started[0] and started[0][0] == "cmd.exe"
    assert u.snapshot()["status"] == "installing"


def test_dev_copy_does_not_install(fake):
    u = updater.Updater(lambda: {}, frozen=False)
    u.check()
    assert u.install()["error"]


def test_diagnostics_has_no_serial():
    from aio_panel import diag
    d = diag.collect({})
    s = json.dumps(d)
    assert d["version"] == __version__ and "thermaltake_hid_devices" in d
    assert "serial" not in s.lower() and "\\\\?\\\\hid" not in s.lower()
