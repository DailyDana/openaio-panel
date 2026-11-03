"""Güncelleme denetimi: GitHub'daki son YAYINLANMIŞ sürüm (taslak/ön sürüm değil).

Akış: denetle -> yeni sürüm varsa bildir -> kullanıcı isterse kurulum dosyasını indir, aynı sürümdeki
.sha256 dosyasıyla doğrula, sessiz kur (/SILENT). Kurulum programı çalışan kopyayı kapatır, fanları BIOS'a
verir, önceki kurulum seçeneklerini koruyarak kurar ve programı yeniden başlatır.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

from .i18n import t
from .version import APP_NAME, GITHUB_REPO, __version__

log = logging.getLogger("aio.update")
API = os.environ.get("AIO_UPDATE_API", f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest")
DOWNLOAD_PREFIX = f"https://github.com/{GITHUB_REPO}/releases/download/"
FIRST_CHECK_DELAY = 60
CHECK_EVERY = 24 * 3600


def parse_version(s: str) -> tuple:
    """'v1.2.3' / '1.2' -> (1, 2, 3); sayı olmayan kısım varsa en düşük sayılır."""
    m = re.match(r"^\s*v?(\d+(?:\.\d+)*)", s or "")
    if not m:
        return (0,)
    parts = [int(x) for x in m.group(1).split(".")]
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)


def is_newer(latest: str, current: str) -> bool:
    return parse_version(latest) > parse_version(current)


def pick_assets(release: dict) -> tuple[dict | None, dict | None]:
    """(kurulum .exe, .sha256) varlıklarını bulur."""
    exe = sha = None
    for a in release.get("assets") or []:
        n = a.get("name", "")
        if re.search(r"-Setup-[\d.]+\.exe$", n, re.I):
            exe = a
        elif n.lower().endswith(".exe.sha256"):
            sha = a
    return exe, sha


def _get(url: str, timeout: int = 20) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": f"{APP_NAME.replace(' ', '')}/{__version__}",
                                               "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


class Updater:
    def __init__(self, get_config, frozen: bool):
        self.get_config = get_config
        self.frozen = frozen
        self.lock = threading.Lock()
        self.state = {"current": __version__, "latest": None, "available": False, "notes": "",
                      "page": f"https://github.com/{GITHUB_REPO}/releases", "checked_at": None,
                      "status": "idle", "error": "", "can_install": frozen, "repo": GITHUB_REPO}
        self._release = None
        self.on_new = None          # yeni sürüm bulunduğunda çağrılır (tepsi bildirimi)
        self._notified = None

    def snapshot(self) -> dict:
        with self.lock:
            return dict(self.state)

    def _set(self, **kw):
        with self.lock:
            self.state.update(kw)

    # ---------- denetim ----------
    def check(self) -> dict:
        self._set(status="checking", error="")
        try:
            rel = json.loads(_get(API))
            tag = rel.get("tag_name") or ""
            skip = (self.get_config().get("update") or {}).get("skip_version") or ""
            newer = is_newer(tag, __version__)
            self._release = rel
            self._set(latest=tag.lstrip("v"), notes=(rel.get("body") or "")[:4000],
                      page=rel.get("html_url") or self.state["page"],
                      available=newer and tag.lstrip("v") != skip.lstrip("v"),
                      checked_at=time.time(), status="idle")
            if self.state["available"] and self._notified != tag and self.on_new:
                self._notified = tag
                try:
                    self.on_new(tag.lstrip("v"))
                except Exception:  # noqa: BLE001
                    log.exception("bildirim gösterilemedi")
        except urllib.error.HTTPError as e:
            # 404: henüz yayınlanmış sürüm yok — hata sayma
            self._set(status="idle", checked_at=time.time(), error="" if e.code == 404 else f"HTTP {e.code}")
        except Exception as e:  # noqa: BLE001
            self._set(status="idle", checked_at=time.time(), error=str(e))
        return self.snapshot()

    def loop(self, stop: threading.Event) -> None:
        if stop.wait(FIRST_CHECK_DELAY):
            return
        while not stop.is_set():
            if (self.get_config().get("update") or {}).get("auto_check", True):
                self.check()
            if stop.wait(CHECK_EVERY):
                return

    # ---------- kurulum ----------
    def install(self) -> dict:
        if not self.frozen:
            self._set(error=t("upd_dev"))
            return self.snapshot()
        rel = self._release
        if not rel or not self.state["available"]:
            return self.snapshot()
        exe, sha = pick_assets(rel)
        if not exe:
            self._set(error=t("upd_no_asset"))
            return self.snapshot()
        if not sha:
            self._set(error=t("upd_no_hash"))
            return self.snapshot()
        url, sha_url = exe["browser_download_url"], sha["browser_download_url"]
        if not (url.startswith(DOWNLOAD_PREFIX) and sha_url.startswith(DOWNLOAD_PREFIX)):
            self._set(error=t("upd_bad_url"))
            return self.snapshot()
        threading.Thread(target=self._download_and_run, args=(url, sha_url, exe["name"]), daemon=True).start()
        self._set(status="downloading", error="")
        return self.snapshot()

    def _download_and_run(self, url: str, sha_url: str, name: str) -> None:
        try:
            expected = _get(sha_url).decode("ascii", "replace").split()[0].strip().lower()
            data = _get(url, timeout=300)
            if hashlib.sha256(data).hexdigest() != expected:
                self._set(status="idle", error=t("upd_bad_hash"))
                return
            d = Path(tempfile.gettempdir()) / "OpenAIO-Panel-update"
            d.mkdir(exist_ok=True)
            path = d / Path(name).name
            path.write_bytes(data)
            self._set(status="installing")
            log.info("güncelleme kuruluyor: %s", path)
            # Kurulum çalışan kopyayı (bu süreci de) kapatacak. "cmd /c start" ile başlat: aradaki cmd hemen
            # kapandığı için kurulum bu sürecin alt süreci sayılmaz ve onunla birlikte sonlandırılmaz.
            NO_WINDOW, NEW_GROUP, BREAKAWAY = 0x08000000, 0x00000200, 0x01000000
            cmd = ["cmd.exe", "/c", "start", '""', str(path), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-"]
            try:
                subprocess.Popen(cmd, creationflags=NO_WINDOW | NEW_GROUP | BREAKAWAY, close_fds=True)
            except OSError:  # iş nesnesi ayrılmaya izin vermiyorsa
                subprocess.Popen(cmd, creationflags=NO_WINDOW | NEW_GROUP, close_fds=True)
        except Exception as e:  # noqa: BLE001
            log.exception("güncelleme başarısız")
            self._set(status="idle", error=str(e))


def frozen() -> bool:
    return bool(getattr(sys, "frozen", False))
