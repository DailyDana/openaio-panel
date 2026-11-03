"""Monitör ve pencere yansıtma (GDI). Monitör: BitBlt (Pillow ImageGrab). Pencere: PrintWindow
(PW_RENDERFULLCONTENT), böylece pencere başka pencerelerin arkasında kalsa da yakalanır.
Küçültülmüş (simge durumundaki) pencereler yakalanamaz."""
from __future__ import annotations

import ctypes
import ctypes.wintypes as W

from PIL import Image, ImageGrab

from .i18n import t

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi")
k32 = ctypes.WinDLL("kernel32", use_last_error=True)

PW_RENDERFULLCONTENT = 2
DWMWA_CLOAKED = 14
DWMWA_EXTENDED_FRAME_BOUNDS = 9

for fn, res, args in (
    ("GetWindowTextLengthW", ctypes.c_int, [W.HWND]),
    ("GetWindowTextW", ctypes.c_int, [W.HWND, W.LPWSTR, ctypes.c_int]),
    ("IsWindowVisible", W.BOOL, [W.HWND]),
    ("IsWindow", W.BOOL, [W.HWND]),
    ("IsIconic", W.BOOL, [W.HWND]),
    ("GetWindowRect", W.BOOL, [W.HWND, ctypes.POINTER(W.RECT)]),
    ("GetClientRect", W.BOOL, [W.HWND, ctypes.POINTER(W.RECT)]),
    ("GetWindowThreadProcessId", W.DWORD, [W.HWND, ctypes.POINTER(W.DWORD)]),
    ("GetWindowDC", W.HDC, [W.HWND]),
    ("ReleaseDC", ctypes.c_int, [W.HWND, W.HDC]),
    ("PrintWindow", W.BOOL, [W.HWND, W.HDC, W.UINT]),
    ("GetAncestor", W.HWND, [W.HWND, W.UINT]),
    ("GetWindowLongW", ctypes.c_long, [W.HWND, ctypes.c_int]),
    ("ClientToScreen", W.BOOL, [W.HWND, ctypes.POINTER(W.POINT)]),
    ("GetMonitorInfoW", W.BOOL, [W.HMONITOR, ctypes.c_void_p]),
    ("EnumDisplayMonitors", W.BOOL, [W.HDC, ctypes.c_void_p, ctypes.c_void_p, W.LPARAM]),
    ("EnumWindows", W.BOOL, [ctypes.c_void_p, W.LPARAM]),
):
    f = getattr(user32, fn)
    f.restype, f.argtypes = res, args
gdi32.CreateCompatibleDC.restype = W.HDC
gdi32.CreateCompatibleDC.argtypes = [W.HDC]
gdi32.CreateCompatibleBitmap.restype = W.HBITMAP
gdi32.CreateCompatibleBitmap.argtypes = [W.HDC, ctypes.c_int, ctypes.c_int]
gdi32.SelectObject.restype = W.HGDIOBJ
gdi32.SelectObject.argtypes = [W.HDC, W.HGDIOBJ]
gdi32.DeleteObject.argtypes = [W.HGDIOBJ]
gdi32.DeleteDC.argtypes = [W.HDC]
gdi32.GetDIBits.argtypes = [W.HDC, W.HBITMAP, W.UINT, W.UINT, W.LPVOID, W.LPVOID, W.UINT]

_dpi_done = False


def ensure_dpi_aware() -> None:
    """Ölçekli ekranlarda gerçek piksel koordinatlarını almak için (süreç başına bir kez)."""
    global _dpi_done
    if _dpi_done:
        return
    _dpi_done = True
    try:
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # PER_MONITOR_AWARE_V2
    except (AttributeError, OSError):
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except (AttributeError, OSError):
            pass


# ---------------- monitörler ----------------
class MONITORINFOEXW(ctypes.Structure):
    _fields_ = [("cbSize", W.DWORD), ("rcMonitor", W.RECT), ("rcWork", W.RECT),
                ("dwFlags", W.DWORD), ("szDevice", W.WCHAR * 32)]


def list_monitors() -> list[dict]:
    ensure_dpi_aware()
    out = []
    PROC = ctypes.WINFUNCTYPE(W.BOOL, W.HMONITOR, W.HDC, ctypes.POINTER(W.RECT), W.LPARAM)

    def cb(hmon, _hdc, _rc, _lp):
        mi = MONITORINFOEXW()
        mi.cbSize = ctypes.sizeof(mi)
        user32.GetMonitorInfoW(hmon, ctypes.byref(mi))
        r = mi.rcMonitor
        out.append({"index": len(out), "name": mi.szDevice, "primary": bool(mi.dwFlags & 1),
                    "left": r.left, "top": r.top, "width": r.right - r.left, "height": r.bottom - r.top})
        return True

    user32.EnumDisplayMonitors(None, None, PROC(cb), 0)
    return out


def grab_monitor(index: int) -> Image.Image:
    ensure_dpi_aware()
    mons = list_monitors()
    if not mons:
        raise RuntimeError(t("no_monitor"))
    m = mons[index] if 0 <= index < len(mons) else mons[0]
    bbox = (m["left"], m["top"], m["left"] + m["width"], m["top"] + m["height"])
    return ImageGrab.grab(bbox=bbox, all_screens=True)


# ---------------- pencereler ----------------
def _title(hwnd) -> str:
    n = user32.GetWindowTextLengthW(hwnd)
    if n <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def _exe(hwnd) -> str:
    pid = W.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    try:
        import psutil
        return psutil.Process(pid.value).name()
    except Exception:  # noqa: BLE001
        return ""


def _cloaked(hwnd) -> bool:
    v = ctypes.c_int(0)
    dwmapi.DwmGetWindowAttribute(W.HWND(hwnd), DWMWA_CLOAKED, ctypes.byref(v), ctypes.sizeof(v))
    return v.value != 0


def list_windows() -> list[dict]:
    """Görev çubuğunda görünen türden üst düzey pencereler."""
    ensure_dpi_aware()
    out = []
    PROC = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
    GA_ROOTOWNER, GWL_EXSTYLE, WS_EX_TOOLWINDOW = 3, -20, 0x80

    def cb(hwnd, _lp):
        if not user32.IsWindowVisible(hwnd) or _cloaked(hwnd):
            return True
        if user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOOLWINDOW:
            return True
        t = _title(hwnd)
        if not t or user32.GetAncestor(hwnd, GA_ROOTOWNER) != hwnd:
            return True
        r = W.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        if r.right - r.left < 50 or r.bottom - r.top < 50:
            return True
        out.append({"hwnd": int(hwnd), "title": t, "exe": _exe(hwnd), "minimized": bool(user32.IsIconic(hwnd))})
        return True

    user32.EnumWindows(PROC(cb), 0)
    return out


def find_window(title: str, exe: str, hint_hwnd: int = 0) -> int:
    """Kayıtlı pencereyi bulur: önce eski hwnd, sonra tam başlık, sonra exe + başlık parçası, sonra yalnız exe."""
    if hint_hwnd and user32.IsWindow(hint_hwnd) and _title(hint_hwnd) and \
            (not exe or _exe(hint_hwnd).lower() == exe.lower()):
        return hint_hwnd
    wins = list_windows()
    for w in wins:
        if w["title"] == title and (not exe or w["exe"].lower() == exe.lower()):
            return w["hwnd"]
    low = (title or "").lower()
    for w in wins:
        if exe and w["exe"].lower() == exe.lower() and low and (low in w["title"].lower() or w["title"].lower() in low):
            return w["hwnd"]
    for w in wins:
        if exe and w["exe"].lower() == exe.lower():
            return w["hwnd"]
    return 0


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", W.DWORD), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long),
                ("biPlanes", W.WORD), ("biBitCount", W.WORD), ("biCompression", W.DWORD),
                ("biSizeImage", W.DWORD), ("biXPelsPerMeter", ctypes.c_long), ("biYPelsPerMeter", ctypes.c_long),
                ("biClrUsed", W.DWORD), ("biClrImportant", W.DWORD)]


def grab_window(hwnd: int, client_only: bool = True) -> Image.Image:
    ensure_dpi_aware()
    if not user32.IsWindow(hwnd):
        raise RuntimeError(t("win_closed"))
    if user32.IsIconic(hwnd):
        raise RuntimeError(t("win_minimized"))
    r = W.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    w, h = r.right - r.left, r.bottom - r.top
    if w <= 0 or h <= 0:
        raise RuntimeError(t("win_zero"))
    wdc = user32.GetWindowDC(hwnd)
    mdc = gdi32.CreateCompatibleDC(wdc)
    bmp = gdi32.CreateCompatibleBitmap(wdc, w, h)
    old = gdi32.SelectObject(mdc, bmp)
    try:
        if not user32.PrintWindow(hwnd, mdc, PW_RENDERFULLCONTENT):
            raise RuntimeError(t("capture_failed"))
        bi = BITMAPINFOHEADER()
        bi.biSize = ctypes.sizeof(bi)
        bi.biWidth, bi.biHeight, bi.biPlanes, bi.biBitCount = w, -h, 1, 32
        buf = ctypes.create_string_buffer(w * h * 4)
        if not gdi32.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bi), 0):
            raise RuntimeError(t("capture_failed"))
        im = Image.frombuffer("RGB", (w, h), buf, "raw", "BGRX", 0, 1)
    finally:
        gdi32.SelectObject(mdc, old)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(mdc)
        user32.ReleaseDC(hwnd, wdc)
    if client_only:
        # pencere çerçevesi ve başlık çubuğunu at: istemci alanının ekran konumunu bul
        cr = W.RECT()
        user32.GetClientRect(hwnd, ctypes.byref(cr))
        pt = W.POINT(0, 0)
        user32.ClientToScreen(hwnd, ctypes.byref(pt))
        x0, y0 = pt.x - r.left, pt.y - r.top
        cw, ch = cr.right - cr.left, cr.bottom - cr.top
        if cw > 0 and ch > 0 and x0 >= 0 and y0 >= 0 and x0 + cw <= w and y0 + ch <= h:
            im = im.crop((x0, y0, x0 + cw, y0 + ch))
    return im


def prescale(im: Image.Image, target: int = 480) -> Image.Image:
    """Büyük kareyi hızlıca küçült (fit() öncesi); kısa kenar hedefin 2 katının altına inmez."""
    f = min(im.size) // (target * 2)
    return im.reduce(f) if f >= 2 else im
