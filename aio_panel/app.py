"""Uygulama çekirdeği: donanım iş parçacığı (sensör + fan) ve LCD iş parçacığı."""
from __future__ import annotations

import logging
import os
import threading
import time
from datetime import datetime

import psutil

from . import capture, fans, i18n
from .i18n import t
from .config import ConfigStore
from .lcd import AxLcd, LcdError, LcdUnsupported, scan_vendor
from .render import (FrameTimer, Media, blank, compose, encode, fit, hex_rgb, message_frame, render_overlay,
                     resolve_media, rotate)

log = logging.getLogger("aio.app")
TT_NAMES = {"ttrgbplus.exe"}


class App:
    def __init__(self):
        self.store = ConfigStore()
        self.cfg = self.store.get()
        i18n.set_lang(self.cfg["ui"]["lang"])
        self.cfg_version = 0
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.values: dict = {}
        self.auto: dict = {}
        self.meta: list = []
        self.controls: list = []
        self.fan_status: dict = {}
        self.hw_status = {"ok": False, "error": t("starting")}
        self.lcd_status = {"connected": False, "fps": 0.0, "error": "", "firmware": "",
                           "tt_running": False, "media": "", "frames": 0}
        self.preview: bytes | None = None
        self.threads: list[threading.Thread] = []
        from .updater import Updater, frozen
        self.updater = Updater(lambda: self.config(), frozen())

    # ---------- ayar ----------
    def config(self) -> dict:
        with self.lock:
            return self.cfg

    def apply_config(self, new: dict) -> dict:
        cfg = self.store.set(new)
        i18n.set_lang(cfg["ui"]["lang"])
        with self.lock:
            self.cfg = cfg
            self.cfg_version += 1
        return cfg

    def state(self) -> dict:
        with self.lock:
            return {
                "values": self.values,
                "auto": self.auto,
                "controls": self.controls,
                "fan_status": self.fan_status,
                "hw": dict(self.hw_status),
                "lcd": dict(self.lcd_status),
                "update": self.updater.snapshot(),
            }

    @staticmethod
    def _reason(code: str, err: str = "") -> str:
        """fans.step durum kodunu seçili dile çevirir; sıcaklık metni ("47°C") olduğu gibi kalır."""
        if code in ("bios", "critical", "no_sensor", "fixed", "unknown"):
            return t("r_" + code)
        if code == "write":
            return t("r_write", e=err)
        return code

    # ---------- yaşam döngüsü ----------
    def _guard(self, fn, name):
        """İş parçacığı beklenmedik biçimde biterse süreci kodla kapat; gözcü fanları sıfırlayıp yeniden başlatır."""
        try:
            fn()
        except BaseException:  # noqa: BLE001
            log.exception("%s iş parçacığı çöktü", name)
        if not self.stop.is_set():
            log.error("%s iş parçacığı durdu; süreç kapatılıyor", name)
            logging.shutdown()
            os._exit(3)

    def start(self) -> None:
        for fn, name in ((self._hw_loop, "hw"), (self._lcd_loop, "lcd")):
            t = threading.Thread(target=self._guard, args=(fn, name), name=name, daemon=True)
            t.start()
            self.threads.append(t)
        # güncelleme denetimi kritik değil: çökerse süreci kapatma
        threading.Thread(target=self.updater.loop, args=(self.stop,), name="update", daemon=True).start()

    def shutdown(self, timeout: float = 5.0) -> None:
        self.stop.set()
        for t in self.threads:
            t.join(timeout)

    # ---------- donanım: sensör + fan ----------
    def _hw_loop(self) -> None:
        from .sensors import Sensors, pawnio_installed, resolve_auto
        pawnio = pawnio_installed()
        if not pawnio:
            log.warning("PawnIO kurulu değil")
        sensors = None
        states: dict[str, fans.ChannelState] = {}
        last_set: dict[str, tuple[float, float]] = {}
        last = time.monotonic()
        fails = 0
        try:
            while not self.stop.is_set():
                if sensors is None:
                    try:
                        sensors = Sensors()
                        with self.lock:
                            self.hw_status = {"ok": True, "error": ""}
                        log.info("sensörler açıldı")
                    except Exception as e:  # noqa: BLE001
                        log.exception("sensörler açılamadı")
                        with self.lock:
                            self.hw_status = {"ok": False, "error": t("sensors_failed", e=e)}
                        self.stop.wait(10)
                        continue
                t0 = time.monotonic()
                try:
                    snap = sensors.read()
                    fails = 0
                except Exception as e:  # noqa: BLE001
                    fails += 1
                    log.warning("sensör okuma hatası (%d): %s", fails, e)
                    if fails >= 5:
                        try:
                            sensors.reset_all()
                        finally:
                            sensors.close()
                            sensors = None
                    self.stop.wait(1)
                    continue
                values = {k: v["value"] for k, v in snap.items()}
                auto = resolve_auto(snap)
                for alias, real in auto.items():
                    values[alias] = values.get(real)
                controls = sensors.controls(snap)
                cfg = self.config()["fans"]
                dt = max(0.2, min(5.0, t0 - last))
                last = t0
                critical = fans.is_critical(cfg, values)
                status = {}
                for c in controls:
                    cid = c["id"]
                    ch = cfg["channels"].get(cid)
                    st = states.setdefault(cid, fans.ChannelState())
                    if not ch or ch.get("mode") == "bios":
                        if cid in sensors.touched:
                            sensors.reset_control(cid)
                            log.info("%s BIOS'a verildi", c["name"])
                        st.temp = st.output = None
                        last_set.pop(cid, None)
                        status[cid] = {"out": None, "reason": t("r_bios")}
                        continue
                    out, reason = fans.step(c["name"], ch, values, st, dt, critical)
                    write_err = ""
                    prev = last_set.get(cid)
                    # değişince ya da 10 sn'de bir yeniden yaz (BIOS/başka yazılım ezerse geri al)
                    if prev is None or abs(prev[0] - out) >= 0.5 or t0 - prev[1] > 10:
                        try:
                            sensors.set_control(cid, out)
                            last_set[cid] = (out, t0)
                        except Exception as e:  # noqa: BLE001
                            log.warning("%s ayarlanamadı: %s", c["name"], e)
                            reason, write_err = "write", str(e)
                    status[cid] = {"out": out, "reason": self._reason(reason, write_err)}
                meta = [{"id": s["id"], "name": s["name"], "type": s["type"], "hw": s["hw"]}
                        for s in snap.values()]
                with self.lock:
                    self.auto = auto
                    self.values = values
                    self.controls = controls
                    self.fan_status = status
                    if len(meta) != len(self.meta):
                        self.meta = meta
                    if critical:
                        self.hw_status = {"ok": True, "error": t("critical")}
                    elif not pawnio:
                        self.hw_status = {"ok": True, "pawnio": False, "error": t("no_pawnio")}
                    else:
                        self.hw_status = {"ok": True, "error": ""}
                self.stop.wait(max(0.1, 1.0 - (time.monotonic() - t0)))
        finally:
            if sensors is not None:
                log.info("fan kanalları BIOS'a geri veriliyor")
                sensors.reset_all()
                sensors.close()

    # ---------- LCD ----------
    def _set_lcd(self, **kw) -> None:
        with self.lock:
            self.lcd_status.update(kw)

    def _tt_running(self) -> bool:
        for p in psutil.process_iter(["name"]):
            n = (p.info.get("name") or "").lower()
            if n in TT_NAMES:
                return True
        return False

    def _pick_media(self, lc: dict, slide_start: float) -> str | None:
        items = lc.get("media") or []
        if not items:
            return None
        idx = int(lc.get("active", 0)) % len(items)
        ss = float(lc.get("slide_seconds") or 0)
        if ss > 0 and len(items) > 1:
            idx = (idx + int((time.monotonic() - slide_start) // ss)) % len(items)
        return items[idx]

    def _lcd_loop(self) -> None:
        lcd: AxLcd | None = None
        media = None
        media_key = None
        timer = None
        final_cache: dict = {}
        cache_key = None
        overlay = None
        overlay_key = None
        brightness_sent = None
        tt_checked = 0.0
        tt = False
        last_poll = 0.0
        last_preview = 0.0
        slide_start = time.monotonic()
        fps_n, fps_t = 0, time.monotonic()
        blank_sent = False
        mirror_next = 0.0
        mirror_hwnd = 0
        mirror_lookup = 0.0
        mirror_ok = True
        size = (480, 480)
        scanned = 0.0
        missing_logged = False
        unsupported_until = 0.0

        while not self.stop.is_set():
            now = time.monotonic()
            cfg = self.config()
            lc = cfg["lcd"]
            if now - scanned > 30 or (scanned and lcd is None and now - scanned > 10):
                scanned = now
                try:
                    self._set_lcd(devices=scan_vendor())
                except Exception as e:  # noqa: BLE001
                    log.warning("cihaz taraması: %s", e)
            if now < unsupported_until:
                self.stop.wait(1)
                continue
            if now - tt_checked > 5:
                tt_checked = now
                tt = self._tt_running()
                self._set_lcd(tt_running=tt)
            if tt:
                if lcd:
                    lcd.close()
                    lcd = None
                self._set_lcd(connected=False, error=t("tt_running"))
                self.stop.wait(2)
                continue
            try:
                if lcd is None or not lcd.is_open:
                    lcd = AxLcd()
                    lcd.open()
                    info = lcd.init(lc["brightness"] if lc["enabled"] else 0)
                    brightness_sent = lc["brightness"] if lc["enabled"] else 0
                    blank_sent = False
                    missing_logged = False
                    size = (info["width"], info["height"])
                    media_key = None
                    log.info("LCD bağlandı: %s", info)
                    self._set_lcd(connected=True, error="", unsupported=False, firmware=info["firmware"],
                                  width=size[0], height=size[1])
                want_b = lc["brightness"] if lc["enabled"] else 0
                if want_b != brightness_sent:
                    lcd.set_brightness(want_b)
                    brightness_sent = want_b
                if now - last_poll > 2:
                    last_poll = now
                    lcd.poll()

                if not lc["enabled"]:
                    if not blank_sent:
                        lcd.send_jpeg(encode(compose(blank("#000000", size).frames[0], None, 0), 60))
                        blank_sent = True
                    self.stop.wait(0.5)
                    continue
                blank_sent = False

                # kare olmayan ekranda 90/270 derece montaj döndürmesi çözünürlüğü bozar: yok say
                rot = lc["rotate"] if size[0] == size[1] or lc["rotate"] in (0, 180) else 0

                if lc["source"] in ("monitor", "window"):
                    # ---- ekran / pencere yansıtma ----
                    mr = lc["mirror"]
                    dt = 1.0 / min(lc["fps_cap"], mr["fps"])
                    if now < mirror_next:
                        self.stop.wait(min(mirror_next - now, 0.05))
                        continue
                    mirror_next = max(mirror_next + dt, now - dt) if mirror_next else now + dt
                    media_key = None  # medyaya dönüldüğünde yeniden yüklensin
                    try:
                        if lc["source"] == "monitor":
                            src = capture.grab_monitor(int(mr["monitor"]))
                            label = t("monitor_label", n=int(mr['monitor']) + 1)
                        else:
                            if not (mirror_hwnd and capture.user32.IsWindow(mirror_hwnd)) or \
                                    now - mirror_lookup > 5 and not mirror_ok:
                                mirror_lookup = now
                                mirror_hwnd = capture.find_window(mr["window_title"], mr["window_exe"],
                                                                  int(mr.get("window_hwnd") or 0))
                            if not mirror_hwnd:
                                raise RuntimeError(t("win_not_found"))
                            src = capture.grab_window(mirror_hwnd, bool(mr["client_only"]))
                            label = mr["window_title"] or mr["window_exe"]
                        base = fit(capture.prescale(src), lc["zoom"], lc["offset_x"], lc["offset_y"],
                                   hex_rgb(lc["background"], (0, 0, 0)), lc["angle"],
                                   "contain-round" if mr["fit"] == "contain" and lc["round_preview"] else mr["fit"], size)
                        mirror_ok, err = True, ""
                    except Exception as e:  # noqa: BLE001
                        if mirror_ok:
                            log.info("yansıtma yapılamadı: %s", e)
                        mirror_ok, err = False, t("mirror", e=e)
                        if mirror_hwnd and not capture.user32.IsWindow(mirror_hwnd):
                            mirror_hwnd = 0
                        base = message_frame(t("mirror_frame", e=e), lc["background"], size)
                        label = ""
                    self._set_lcd(media=label, frames=0, error=err, angle=lc["angle"])
                    ov = cfg["overlay"]
                    use_ov = ov["enabled"] and ov["widgets"]
                    if use_ov:
                        okey = (int(time.time()), self.cfg_version)
                        if okey != overlay_key:
                            with self.lock:
                                vals = self.values
                            overlay = render_overlay(ov["widgets"], vals, datetime.now(), size)
                            overlay_key = okey
                    img = compose(base, overlay if use_ov else None, int(ov.get("dim", 0)))
                    lcd.send_jpeg(encode(rotate(img, rot), lc["jpeg_quality"]))
                    if now - last_preview > 0.5:
                        self.preview = encode(img, 80)
                        last_preview = now
                    fps_n += 1
                    if now - fps_t >= 2:
                        self._set_lcd(fps=round(fps_n / (now - fps_t), 1))
                        fps_n, fps_t = 0, now
                    continue
                mirror_next = 0.0

                # medya seçimi / yükleme
                name = self._pick_media(lc, slide_start)
                path = resolve_media(name) if name else None
                try:
                    mtime = path.stat().st_mtime if path else 0
                except OSError:
                    mtime = -1
                key = (str(path), mtime, lc["zoom"], lc["offset_x"], lc["offset_y"], lc["background"], lc["angle"], size)
                if key != media_key:
                    media_key = key
                    final_cache.clear()
                    try:
                        media = Media(path, lc["zoom"], lc["offset_x"], lc["offset_y"], lc["background"],
                                      lc["angle"], size) \
                            if path and mtime >= 0 else blank(lc["background"], size)
                        err = "" if path is None or mtime >= 0 else t("file_missing", name=name)
                    except Exception as e:  # noqa: BLE001
                        log.warning("medya yüklenemedi %s: %s", path, e)
                        media, err = blank(lc["background"], size), t("media_failed", e=e)
                    timer = FrameTimer(media)
                    self._set_lcd(media=name or "", frames=len(media.frames), error=err, angle=lc["angle"])

                min_dt = 1.0 / lc["fps_cap"]
                wait = timer.next_at - time.monotonic()
                if wait > 0:
                    self.stop.wait(min(wait, 0.05))
                    continue
                i = timer.advance(time.monotonic(), min_dt)

                ov = cfg["overlay"]
                if ov["enabled"] and ov["widgets"]:
                    sec = int(time.time())
                    okey = (sec, self.cfg_version)
                    if okey != overlay_key:
                        with self.lock:
                            vals = self.values
                        overlay = render_overlay(ov["widgets"], vals, datetime.now(), size)
                        overlay_key = okey
                    img = compose(media.frames[i], overlay, int(ov.get("dim", 0)))
                    out = encode(rotate(img, rot), lc["jpeg_quality"])
                    if now - last_preview > 0.5:
                        self.preview = encode(img, 80)
                        last_preview = now
                else:
                    ck = (rot, lc["jpeg_quality"], int(ov.get("dim", 0)))
                    if ck != cache_key:
                        final_cache.clear()
                        cache_key = ck
                    out = final_cache.get(i)
                    if out is None:
                        img = compose(media.frames[i], None, ck[2])
                        out = encode(rotate(img, ck[0]), ck[1])
                        final_cache[i] = out
                    if now - last_preview > 0.5:
                        self.preview = media.frames[i] if ck[2] == 0 else encode(compose(media.frames[i], None, ck[2]), 80)
                        last_preview = now

                lcd.send_jpeg(out)
                fps_n += 1
                if now - fps_t >= 2:
                    self._set_lcd(fps=round(fps_n / (now - fps_t), 1))
                    fps_n, fps_t = 0, now
            except LcdUnsupported as e:
                # ekran tanındı ama beklenen protokolü konuşmuyor: ona tekrar tekrar komut gönderme
                log.warning("LCD desteklenmiyor: %s", e)
                self._set_lcd(connected=False, unsupported=True, error=str(e), fps=0.0)
                if lcd:
                    lcd.close()
                lcd = None
                unsupported_until = time.monotonic() + 60
            except LcdError as e:
                not_found = getattr(e, "errno", None) == 2 and not (lcd and lcd.is_open)
                if not not_found or not missing_logged:
                    log.warning("LCD hatası: %s", e)
                missing_logged = missing_logged or not_found
                self._set_lcd(connected=False, error=str(e), fps=0.0)
                if lcd:
                    lcd.close()
                lcd = None
                brightness_sent = None
                self.stop.wait(5 if not_found else 3)
            except Exception as e:  # noqa: BLE001
                log.exception("LCD döngüsünde beklenmeyen hata")
                self._set_lcd(error=t("error", e=e))
                self.stop.wait(2)
        if lcd:
            lcd.close()
