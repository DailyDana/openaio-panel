"""assets/icon.ico üretir (tepsi simgesiyle aynı tasarım: koyu daire + yeşil halka + merkez nokta)."""
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]


def draw(size: int) -> Image.Image:
    s = size * 4  # kenar yumuşatma için büyük çiz, sonra küçült
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    w = max(4, s // 11)
    d.ellipse((w // 2, w // 2, s - w // 2, s - w // 2), fill=(20, 26, 40, 255), outline=(20, 210, 160, 255), width=w)
    r = s // 7
    d.ellipse((s // 2 - r, s // 2 - r, s // 2 + r, s // 2 + r), fill=(20, 210, 160, 255))
    # akış izi: halkada küçük bir yay
    d.arc((s * 0.24, s * 0.24, s * 0.76, s * 0.76), 200, 320, fill=(160, 240, 220, 255), width=max(2, s // 28))
    return im.resize((size, size), Image.Resampling.LANCZOS)


def main():
    out = ROOT / "assets"
    out.mkdir(exist_ok=True)
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    big = draw(256)
    big.save(out / "icon.ico", sizes=[(n, n) for n in sizes])
    big.save(out / "icon.png")
    print("yazıldı:", out / "icon.ico")


if __name__ == "__main__":
    main()
