import math
import sys
import threading
import time
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aio_panel import render  # noqa: E402
from aio_panel.config import normalize  # noqa: E402


def _circle_has_bg(im: Image.Image, bg=(255, 0, 255)) -> bool:
    """Yuvarlak ekranın içinde (r<236) arka plan rengi kalmış mı?"""
    px = im.load()
    for a in range(0, 360, 3):
        for r in (60, 150, 235):
            x = 240 + r * math.cos(math.radians(a))
            y = 240 + r * math.sin(math.radians(a))
            p = px[int(x), int(y)]
            if all(abs(p[i] - bg[i]) < 40 for i in range(3)):
                return True
    return False


@pytest.mark.parametrize("angle", [0, 17, 45, 90, 133, 271])
def test_rotation_never_leaves_gaps_inside_round_screen(angle):
    src = Image.new("RGB", (640, 360), (30, 160, 60))  # 16:9, arka plan rengiyle çakışmasın
    out = render.fit(src, 100, 0, 0, (255, 0, 255), angle)
    assert out.size == (480, 480)
    assert not _circle_has_bg(out)


def test_rotation_direction_is_clockwise():
    src = Image.new("RGB", (480, 480), (0, 0, 0))
    src.paste((255, 255, 255), (230, 0, 250, 60))  # üstte beyaz işaret
    out = render.fit(src, 100, 0, 0, (0, 0, 0), 90)
    assert out.getpixel((450, 240))[0] > 200  # saat yönünde 90° -> işaret sağda
    assert out.getpixel((30, 240))[0] < 50


def test_contain_shows_whole_wide_image():
    src = Image.new("RGB", (1920, 1080), (200, 200, 200))
    out = render.fit(src, 100, 0, 0, (0, 0, 0), 0, "contain")
    assert out.getpixel((240, 20)) == (0, 0, 0)       # üst/alt bant
    assert out.getpixel((5, 240))[0] > 150           # sol kenara kadar görüntü


def test_contain_round_keeps_corners_inside_circle():
    src = Image.new("RGB", (1920, 1080), (200, 200, 200))
    out = render.fit(src, 100, 0, 0, (0, 0, 0), 0, "contain-round")
    bbox = Image.eval(out.convert("L"), lambda v: 255 if v > 100 else 0).getbbox()
    x0, y0, x1, y1 = bbox
    for x, y in ((x0, y0), (x1 - 1, y1 - 1)):
        assert math.hypot(x - 240, y - 240) <= 241


def test_config_angle_and_source_normalized():
    c = normalize({"lcd": {"angle": -30, "source": "hacker", "mirror": {"fps": 99, "fit": "x"}}})
    assert c["lcd"]["angle"] == 330 and c["lcd"]["source"] == "media"
    assert c["lcd"]["mirror"]["fps"] == 30 and c["lcd"]["mirror"]["fit"] == "contain"


def test_media_with_angle(tmp_path):
    p = tmp_path / "a.png"
    Image.new("RGB", (300, 200), (10, 120, 220)).save(p)
    m = render.Media(p, angle=33)
    assert len(m.frames) == 1


def test_message_frame():
    im = render.message_frame("Yansıtma yapılamadı\npencere bulunamadı")
    assert im.size == (480, 480) and im.getbbox() is not None


# ---------- pencere yakalama: kendi açtığımız ekran dışı pencere ----------
@pytest.mark.skipif(bool(__import__("os").environ.get("AIO_CI")), reason="CI'da etkileşimli masaüstü yok")
def test_grab_own_offscreen_window():
    tk = pytest.importorskip("tkinter")
    from aio_panel import capture
    capture.ensure_dpi_aware()
    ready = threading.Event()
    info = {}

    def ui():
        root = tk.Tk()
        root.title("aio-panel-test-penceresi")
        root.geometry("400x300+-3000+-3000")
        root.configure(bg="#ff0000")
        root.update()
        info["hwnd"] = int(root.wm_frame(), 16)
        ready.set()
        end = time.time() + 4
        while time.time() < end and not info.get("done"):
            root.update()
            time.sleep(0.02)
        root.destroy()

    t = threading.Thread(target=ui, daemon=True)
    t.start()
    assert ready.wait(5)
    try:
        time.sleep(0.3)
        wins = capture.list_windows()
        assert any(w["title"] == "aio-panel-test-penceresi" for w in wins)
        hwnd = capture.find_window("aio-panel-test-penceresi", "", 0)
        assert hwnd
        # pencere ilk karelerde henüz boyanmamış (beyaz) olabilir: boyanana kadar yeniden yakala
        end = time.time() + 3
        while True:
            im = capture.grab_window(hwnd, client_only=True)
            r, g, b = im.convert("RGB").getpixel((im.width // 2, im.height // 2))
            if (r > 200 and g < 60 and b < 60) or time.time() > end:
                break
            time.sleep(0.1)
        assert r > 200 and g < 60 and b < 60, (r, g, b)
    finally:
        info["done"] = True
        t.join(5)
