"""Medya yükleme (GIF/WebP/APNG/PNG/JPG), 480x480'e oturtma, bilgi katmanı ve JPEG üretimi."""
from __future__ import annotations

import io
import time
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageSequence

from .config import MEDIA_DIR

SIZE = 480
MAX_FRAMES = 900
FONT_DIR = Path(r"C:\Windows\Fonts")
FONTS = {
    "bahnschrift": ("bahnschrift.ttf", "Bold"),
    "segoe": ("segoeuib.ttf", None),
    "consolas": ("consolab.ttf", None),
    "arial": ("arialbd.ttf", None),
    "impact": ("impact.ttf", None),
}
ROT = {90: Image.Transpose.ROTATE_270, 180: Image.Transpose.ROTATE_180, 270: Image.Transpose.ROTATE_90}


@lru_cache(maxsize=64)
def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    fname, variation = FONTS.get(name, FONTS["bahnschrift"])
    try:
        f = ImageFont.truetype(str(FONT_DIR / fname), size)
        if variation:
            try:
                f.set_variation_by_name(variation)
            except Exception:  # noqa: BLE001
                pass
        return f
    except OSError:
        return ImageFont.load_default(size)


def hex_rgb(s: str, default=(255, 255, 255)) -> tuple:
    try:
        s = s.lstrip("#")
        return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))
    except (ValueError, AttributeError, IndexError):
        return default


def resolve_media(name: str) -> Path:
    p = Path(name)
    return p if p.is_absolute() else MEDIA_DIR / name


def fit(im: Image.Image, zoom: int, ox: int, oy: int, bg: tuple, angle: float = 0,
        mode: str = "cover", size: tuple = (SIZE, SIZE)) -> Image.Image:
    """Ölçekler (cover: ekranı kaplar, contain: tamamı sığar), saat yönünde `angle` derece döndürür,
    kaydırıp 480x480'e oturtur. Cover modunda döndürmede yuvarlak ekranın içi boş kalmaz."""
    im = im.convert("RGBA")
    w, h = im.size
    W, H = size
    if mode == "contain-round":   # yuvarlak ekran: köşeler de daireye sığsın (köşegen = çap)
        scale = min(W, H) / (w * w + h * h) ** 0.5
    elif mode == "contain":
        scale = min(W / w, H / h)
    else:
        scale = max(W / w, H / h)
    scale *= zoom / 100.0
    nw, nh = max(1, round(w * scale)), max(1, round(h * scale))
    im = im.resize((nw, nh), Image.Resampling.LANCZOS if scale < 1 else Image.Resampling.BICUBIC)
    a = float(angle) % 360
    if a:
        im = im.rotate(-a, resample=Image.Resampling.BICUBIC, expand=True)
        nw, nh = im.size
    canvas = Image.new("RGBA", (W, H), bg + (255,))
    canvas.paste(im, ((W - nw) // 2 + int(ox), (H - nh) // 2 + int(oy)), im)
    return canvas.convert("RGB")


def encode(im: Image.Image, quality: int) -> bytes:
    b = io.BytesIO()
    im.save(b, "JPEG", quality=quality, optimize=False)
    return b.getvalue()


class Media:
    """Bir medya dosyasının 480x480 kareleri; bellekte JPEG (q=92) olarak saklanır."""

    def __init__(self, path: Path, zoom: int = 100, ox: int = 0, oy: int = 0, bg: str = "#000000",
                 angle: float = 0, size: tuple = (SIZE, SIZE)):
        self.path = Path(path)
        self.frames: list[bytes] = []
        self.durations: list[float] = []
        bgc = hex_rgb(bg, (0, 0, 0))
        with Image.open(self.path) as im:
            n = getattr(im, "n_frames", 1)
            stride = max(1, -(-n // MAX_FRAMES))
            for i, fr in enumerate(ImageSequence.Iterator(im)):
                if i % stride:
                    continue
                d = fr.info.get("duration", im.info.get("duration", 0)) or 0
                d = (d * stride) / 1000.0
                self.frames.append(encode(fit(fr.copy(), zoom, ox, oy, bgc, angle, size=size), 92))
                self.durations.append(d if d >= 0.02 else (0.1 if n > 1 else 1.0))
        if not self.frames:
            raise ValueError("kare yok")
        self.animated = len(self.frames) > 1

    def total(self) -> float:
        return sum(self.durations)


def blank(bg: str = "#000000", size: tuple = (SIZE, SIZE)) -> Media:
    m = Media.__new__(Media)
    m.path = Path("<boş>")
    m.frames = [encode(Image.new("RGB", tuple(size), hex_rgb(bg, (0, 0, 0))), 92)]
    m.durations = [1.0]
    m.animated = False
    return m


# ---------------- bilgi katmanı ----------------

def fmt_value(v, decimals: int) -> str:
    if v is None:
        return "--"
    return f"{v:.{max(0, int(decimals))}f}"


def widget_parts(w: dict, values: dict, now: datetime) -> tuple[str, str]:
    """(etiket, değer metni) döner."""
    t = w.get("type")
    if t == "clock":
        from .i18n import DAYS, lang
        fmt = (w.get("format") or "%H:%M").replace("%A", DAYS[lang()][now.weekday()])
        try:
            return "", now.strftime(fmt)
        except ValueError:
            return "", now.strftime("%H:%M")
    if t == "text":
        return "", w.get("text", "")
    v = values.get(w.get("sensor"))
    return w.get("label", ""), fmt_value(v, w.get("decimals", 0)) + (w.get("unit") or "")


def render_overlay(widgets: list, values: dict, now: datetime | None = None,
                   size: tuple = (SIZE, SIZE)) -> Image.Image:
    now = now or datetime.now()
    layer = Image.new("RGBA", tuple(size), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for w in widgets:
        label, value = widget_parts(w, values, now)
        size = max(8, min(300, int(w.get("size", 64))))
        x, y = int(w.get("x", 240)), int(w.get("y", 240))
        col = hex_rgb(w.get("color", "#ffffff")) + (255,)
        lcol = hex_rgb(w.get("label_color", "#a0a8b8")) + (255,)
        fv = font(w.get("font", "bahnschrift"), size)
        sw = max(1, size // 16) if w.get("outline", True) else 0
        layout = w.get("layout", "stacked") if label else "value"
        items = []  # (metin, font, renk, xy, anchor)
        if layout == "stacked":
            fl = font(w.get("font", "bahnschrift"), max(8, int(size * 0.4)))
            items.append((label, fl, lcol, (x, y - int(size * 0.62)), "mm"))
            items.append((value, fv, col, (x, y), "mm"))
        elif layout == "inline":
            fl = font(w.get("font", "bahnschrift"), max(8, int(size * 0.55)))
            lw = d.textlength(label + " ", font=fl)
            vw = d.textlength(value, font=fv)
            x0 = x - (lw + vw) / 2
            items.append((label + " ", fl, lcol, (x0, y), "lm"))
            items.append((value, fv, col, (x0 + lw, y), "lm"))
        else:
            items.append((value, fv, col, (x, y), "mm"))
        if w.get("panel"):
            boxes = [d.textbbox(xy, txt, font=f, anchor=a, stroke_width=sw) for txt, f, _, xy, a in items if txt]
            if boxes:
                pad = max(6, size // 6)
                bx = (min(b[0] for b in boxes) - pad, min(b[1] for b in boxes) - pad,
                      max(b[2] for b in boxes) + pad, max(b[3] for b in boxes) + pad)
                d.rounded_rectangle(bx, radius=pad * 2, fill=(0, 0, 0, 150))
        for txt, f, c, xy, a in items:
            if txt:
                d.text(xy, txt, font=f, fill=c, anchor=a, stroke_width=sw, stroke_fill=(0, 0, 0, 220))
    return layer


def message_frame(text: str, bg: str = "#000000", size: tuple = (SIZE, SIZE)) -> Image.Image:
    """Yansıtma yapılamadığında ekranda gösterilecek açıklama karesi."""
    im = Image.new("RGB", tuple(size), hex_rgb(bg, (0, 0, 0)))
    d = ImageDraw.Draw(im)
    d.multiline_text((size[0] // 2, size[1] // 2), text, font=font("segoe", 26), fill=(200, 205, 215),
                     anchor="mm", align="center", spacing=8)
    return im


def compose(base: bytes | Image.Image, overlay: Image.Image | None, dim: int) -> Image.Image:
    im = base.convert("RGB") if isinstance(base, Image.Image) else Image.open(io.BytesIO(base)).convert("RGB")
    if dim > 0:
        im = Image.blend(im, Image.new("RGB", im.size, (0, 0, 0)), max(0, min(80, dim)) / 100.0)
    if overlay is not None:
        im = im.convert("RGBA")
        im.alpha_composite(overlay)
        im = im.convert("RGB")
    return im


def rotate(im: Image.Image, deg: int) -> Image.Image:
    t = ROT.get(int(deg) % 360)
    return im.transpose(t) if t is not None else im


class FrameTimer:
    """Kare süresine göre sıradaki kareyi seçer."""

    def __init__(self, media: Media):
        self.media = media
        self.i = 0
        self.next_at = time.monotonic()

    def due(self, now: float) -> bool:
        return now >= self.next_at

    def advance(self, now: float, min_dt: float) -> int:
        i = self.i
        dur = max(self.media.durations[i], min_dt)
        self.next_at += dur
        if self.next_at < now - 0.5:  # çok geride kaldıysa saati yeniden hizala
            self.next_at = now + dur
        self.i = (self.i + 1) % len(self.media.frames)
        return i
