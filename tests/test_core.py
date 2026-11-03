import io
import sys
from datetime import datetime
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aio_panel import fans  # noqa: E402
from aio_panel.config import ConfigStore, normalize  # noqa: E402
from aio_panel.lcd import CHUNK, packetize  # noqa: E402
from aio_panel import render  # noqa: E402


# ---------- LCD paketleri ----------
def test_packetize_matches_captured_format():
    jpg = bytes(range(256)) * 58  # 14848 bayt -> 15 parça (yakalanan karelerle aynı)
    pk = packetize(jpg)
    assert len(pk) == 15
    assert all(len(p) == 1024 for p in pk)
    assert pk[0][:8] == bytes.fromhex("02090000f8030000")
    last = len(jpg) - 14 * CHUNK
    assert pk[-1][:8] == bytes([2, 9, 0, 1]) + last.to_bytes(2, "little") + (14).to_bytes(2, "little")
    assert b"".join(p[8:8 + int.from_bytes(p[4:6], "little")] for p in pk) == jpg


def test_packetize_single_chunk():
    pk = packetize(b"\xff\xd8abc\xff\xd9")
    assert len(pk) == 1 and pk[0][3] == 1 and pk[0][4:6] == (7).to_bytes(2, "little")


def test_packetize_empty_raises():
    with pytest.raises(ValueError):
        packetize(b"")


# ---------- fan mantığı ----------
PTS = [[30, 20], [50, 40], [70, 80], [85, 100]]


def test_interp():
    assert fans.interp(PTS, 10) == 20
    assert fans.interp(PTS, 40) == 30
    assert fans.interp(PTS, 60) == 60
    assert fans.interp(PTS, 99) == 100
    assert fans.interp([[50, 40], [30, 20]], 40) == 30  # sırasız noktalar


def ch(**kw):
    base = {"mode": "curve", "source": "t", "points": PTS, "min": 0, "hysteresis": 3,
            "step_up": 1000, "step_down": 1000, "fixed": 60}
    base.update(kw)
    return base


def test_bios_mode_returns_none():
    out, why = fans.step("CPU Fan", {"mode": "bios"}, {}, fans.ChannelState(), 1, False)
    assert out is None and why == "bios"


def test_missing_sensor_goes_full():
    out, why = fans.step("CPU Fan", ch(), {}, fans.ChannelState(), 1, False)
    assert out == 100 and why == "no_sensor"
    out, _ = fans.step("CPU Fan", ch(), {"t": float("nan")}, fans.ChannelState(), 1, False)
    assert out == 100


def test_critical_overrides_everything():
    out, why = fans.step("CPU Fan", ch(mode="fixed", fixed=30), {"t": 40}, fans.ChannelState(), 1, True)
    assert out == 100 and why == "critical"
    assert fans.is_critical({"critical_sensor": "c", "critical_temp": 90}, {"c": 91})
    assert not fans.is_critical({"critical_sensor": "c", "critical_temp": 90}, {"c": None})


def test_pump_floor():
    out, _ = fans.step("Pump Fan", ch(mode="fixed", fixed=10), {}, fans.ChannelState(), 1, False)
    assert out == fans.PUMP_FLOOR
    out, _ = fans.step("CPU Fan", ch(mode="fixed", fixed=10), {}, fans.ChannelState(), 1, False)
    assert out == 10


def test_hysteresis_holds_on_small_drop():
    st = fans.ChannelState()
    fans.step("CPU Fan", ch(), {"t": 60}, st, 1, False)
    out, _ = fans.step("CPU Fan", ch(), {"t": 58}, st, 1, False)  # 2 °C düşüş < 3
    assert out == 60
    out, _ = fans.step("CPU Fan", ch(), {"t": 56}, st, 1, False)  # 4 °C düşüş
    assert out == pytest.approx(52)


def test_ramp_limits():
    st = fans.ChannelState()
    c = ch(step_up=10, step_down=2)
    fans.step("CPU Fan", c, {"t": 30}, st, 1, False)  # 20
    out, _ = fans.step("CPU Fan", c, {"t": 85}, st, 1, False)
    assert out == 30  # +10/sn
    out, _ = fans.step("CPU Fan", c, {"t": 30}, st, 1, False)
    assert out == 28  # -2/sn


# ---------- ayarlar ----------
def test_normalize_fills_defaults_and_clamps():
    cfg = normalize({"lcd": {"brightness": 500, "rotate": 100}, "overlay": {"widgets": [{"type": "clock"}]},
                     "fans": {"channels": {"x": {"mode": "fixed"}}}})
    assert cfg["lcd"]["brightness"] == 100 and cfg["lcd"]["rotate"] == 90
    assert cfg["overlay"]["widgets"][0]["size"] == 64
    assert cfg["fans"]["channels"]["x"]["points"]
    assert cfg["web"]["port"] == 8787


def test_store_roundtrip_and_corrupt(tmp_path):
    p = tmp_path / "c.json"
    s = ConfigStore(p)
    s.set({"lcd": {"brightness": 10}})
    assert ConfigStore(p).get()["lcd"]["brightness"] == 10
    p.write_text("{bozuk", encoding="utf-8")
    assert ConfigStore(p).get()["lcd"]["brightness"] == 66
    assert (tmp_path / "c.bozuk.json").exists()


# ---------- görüntü ----------
def test_media_gif_and_overlay(tmp_path):
    frames = [Image.new("RGB", (300, 200), c) for c in ((255, 0, 0), (0, 255, 0), (0, 0, 255))]
    g = tmp_path / "a.gif"
    frames[0].save(g, save_all=True, append_images=frames[1:], duration=[50, 100, 0], loop=0)
    m = render.Media(g)
    assert len(m.frames) == 3 and m.animated
    assert m.durations[0] == pytest.approx(0.05) and m.durations[2] == pytest.approx(0.1)
    ov = render.render_overlay([{"type": "sensor", "sensor": "t", "label": "CPU", "unit": "°C", "decimals": 0,
                                 "x": 240, "y": 240, "size": 64, "layout": "stacked", "panel": True},
                                {"type": "clock", "format": "%H:%M", "x": 240, "y": 400, "size": 30}],
                               {"t": 47.6}, datetime(2026, 11, 3, 14, 5))
    assert ov.size == (480, 480) and ov.getbbox() is not None
    im = render.rotate(render.compose(m.frames[0], ov, 30), 90)
    assert im.size == (480, 480)
    jpg = render.encode(im, 85)
    assert Image.open(io.BytesIO(jpg)).size == (480, 480)


def test_widget_parts():
    now = datetime(2026, 11, 3, 14, 5)
    assert render.widget_parts({"type": "sensor", "sensor": "x", "label": "GPU", "unit": "°C", "decimals": 1},
                               {"x": 45.25}, now) == ("GPU", "45.2°C")
    assert render.widget_parts({"type": "sensor", "sensor": "y", "label": "A", "unit": "%"}, {}, now) == ("A", "--%")
    assert render.widget_parts({"type": "clock", "format": "%H:%M"}, {}, now) == ("", "14:05")


# ---------- otomatik sensör seçimi ----------
def _t(i, name):
    return {"id": i, "name": name, "type": "Temperature", "hw": "x", "value": 40.0}


def test_resolve_auto_intel_amd_nvidia():
    from aio_panel.sensors import resolve_auto
    intel = {s["id"]: s for s in [_t("/intelcpu/0/temperature/0", "Core Max"),
                                   _t("/intelcpu/0/temperature/8", "CPU Package"),
                                   _t("/gpu-intel/0xE20B/temperature/0", "GPU Core")]}
    assert resolve_auto(intel) == {"auto:cpu": "/intelcpu/0/temperature/8",
                                   "auto:gpu": "/gpu-intel/0xE20B/temperature/0"}
    amd = {s["id"]: s for s in [_t("/amdcpu/0/temperature/3", "Core (Tctl/Tdie)"),
                                 _t("/gpu-nvidia/0/temperature/2", "GPU Hot Spot"),
                                 _t("/gpu-nvidia/0/temperature/0", "GPU Core")]}
    assert resolve_auto(amd) == {"auto:cpu": "/amdcpu/0/temperature/3", "auto:gpu": "/gpu-nvidia/0/temperature/0"}
    mb_only = {s["id"]: s for s in [_t("/lpc/nct6687d/0/temperature/0", "CPU")]}
    assert resolve_auto(mb_only) == {"auto:cpu": "/lpc/nct6687d/0/temperature/0"}


# ---------- dil ----------
def test_i18n_messages_and_reasons():
    from aio_panel import i18n
    from aio_panel.app import App
    i18n.set_lang("en")
    assert i18n.t("win_not_found") == "window not found"
    assert App._reason("no_sensor") == "no sensor" and App._reason("47°C") == "47°C"
    assert render.widget_parts({"type": "clock", "format": "%A"}, {}, datetime(2026, 11, 3)) == ("", "Tuesday")
    i18n.set_lang("tr")
    assert i18n.t("win_not_found") == "pencere bulunamadı"
    assert App._reason("critical") == "KRİTİK SICAKLIK"
    assert render.widget_parts({"type": "clock", "format": "%A"}, {}, datetime(2026, 11, 3)) == ("", "Salı")
    assert i18n.resolve("en") == "en" and i18n.resolve("auto") in ("tr", "en")
    assert normalize({"ui": {"lang": "xx"}})["ui"]["lang"] == "auto"


# ---------- eski "AIO Panel" ayarlarının taşınması ----------
def test_legacy_settings_migrated(tmp_path, monkeypatch):
    from aio_panel import config
    old, new = tmp_path / "AIO-Panel", tmp_path / "OpenAIO-Panel"
    (old / "media").mkdir(parents=True)
    (old / "logs").mkdir()
    (old / "config.json").write_text('{"lcd": {"brightness": 12}}', encoding="utf-8")
    (old / "media" / "a.gif").write_bytes(b"GIF89a")
    monkeypatch.setattr(config, "APP_DIR", new)
    monkeypatch.setattr(config, "LEGACY_DIR", old)
    config._migrate_legacy()
    assert (new / "config.json").exists() and (new / "media" / "a.gif").exists()
    assert not (new / "logs").exists() and (old / "config.json").exists()  # eski klasör yedek kalır
    (new / "config.json").write_text("{}", encoding="utf-8")
    config._migrate_legacy()  # ikinci kez dokunmaz
    assert (new / "config.json").read_text(encoding="utf-8") == "{}"
