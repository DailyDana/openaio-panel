"""Thermaltake Toughliquid "AX" LCD (USB 264A:2328) sürücüsü.

Protokol (TT RGB Plus 3.0.7 trafiğinden çıkarıldı):
  - Feature 0x03 0x1a            -> hazırlık; ardından GetFeature 0x07 0x1a ekran bilgisini verir
                                   (07 00 .. e0 01 e0 01 04 05 = 480x480)
  - Feature 03 0c BR 00 00 00 00 e0 01 e0 01 04 05 -> parlaklık (BR = 0..100) + 480x480 mod
  - Output rapor 0x02, 1024 bayt: 02 09 00 SON  UZ_lo UZ_hi  SIRA_lo SIRA_hi  + en çok 1016 bayt JPEG
  - GetFeature 0x0F              -> TT bunu ~2 sn'de bir soruyor (canlılık yoklaması)
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as W
import threading

from .i18n import t

VID, PID = 0x264A, 0x2328
WIDTH = HEIGHT = 480
REPORT_LEN = 1024
CHUNK = REPORT_LEN - 8  # 1016

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
hid = ctypes.WinDLL("hid", use_last_error=True)
setupapi = ctypes.WinDLL("setupapi", use_last_error=True)


class GUID(ctypes.Structure):
    _fields_ = [("Data1", W.DWORD), ("Data2", W.WORD), ("Data3", W.WORD), ("Data4", ctypes.c_ubyte * 8)]


class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [("cbSize", W.DWORD), ("InterfaceClassGuid", GUID), ("Flags", W.DWORD),
                ("Reserved", ctypes.c_size_t)]


class OVERLAPPED(ctypes.Structure):
    _fields_ = [("Internal", ctypes.c_size_t), ("InternalHigh", ctypes.c_size_t),
                ("Offset", W.DWORD), ("OffsetHigh", W.DWORD), ("hEvent", W.HANDLE)]


INVALID_HANDLE = W.HANDLE(-1).value
GENERIC_RW = 0xC0000000
FILE_SHARE_RW = 3
OPEN_EXISTING = 3
FILE_FLAG_OVERLAPPED = 0x40000000
ERROR_IO_PENDING = 997
WAIT_OBJECT_0 = 0

k32.CreateFileW.restype = W.HANDLE
k32.CreateFileW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, W.LPVOID, W.DWORD, W.DWORD, W.HANDLE]
k32.CreateEventW.restype = W.HANDLE
k32.CreateEventW.argtypes = [W.LPVOID, W.BOOL, W.BOOL, W.LPCWSTR]
k32.WriteFile.argtypes = [W.HANDLE, W.LPCVOID, W.DWORD, ctypes.POINTER(W.DWORD), ctypes.POINTER(OVERLAPPED)]
k32.GetOverlappedResult.argtypes = [W.HANDLE, ctypes.POINTER(OVERLAPPED), ctypes.POINTER(W.DWORD), W.BOOL]
k32.WaitForSingleObject.argtypes = [W.HANDLE, W.DWORD]
k32.WaitForSingleObject.restype = W.DWORD
k32.CancelIoEx.argtypes = [W.HANDLE, ctypes.POINTER(OVERLAPPED)]
k32.CloseHandle.argtypes = [W.HANDLE]
k32.ResetEvent.argtypes = [W.HANDLE]
hid.HidD_SetFeature.argtypes = [W.HANDLE, ctypes.c_void_p, W.ULONG]
hid.HidD_GetFeature.argtypes = [W.HANDLE, ctypes.c_void_p, W.ULONG]
setupapi.SetupDiGetClassDevsW.restype = W.HANDLE
setupapi.SetupDiGetClassDevsW.argtypes = [ctypes.POINTER(GUID), W.LPCWSTR, W.HWND, W.DWORD]
setupapi.SetupDiEnumDeviceInterfaces.argtypes = [W.HANDLE, W.LPVOID, ctypes.POINTER(GUID), W.DWORD,
                                                 ctypes.POINTER(SP_DEVICE_INTERFACE_DATA)]
setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [W.HANDLE, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA),
                                                      W.LPVOID, W.DWORD, ctypes.POINTER(W.DWORD), W.LPVOID]
setupapi.SetupDiDestroyDeviceInfoList.argtypes = [W.HANDLE]

GUID_HID = GUID(0x4D1E55B2, 0xF16F, 0x11CF, (ctypes.c_ubyte * 8)(0x88, 0xCB, 0x00, 0x11, 0x11, 0x00, 0x00, 0x30))


class LcdError(OSError):
    pass


def packetize(jpeg: bytes) -> list[bytes]:
    """Bir JPEG'i cihazın beklediği 1024 baytlık çıkış raporlarına böler."""
    if not jpeg:
        raise ValueError("boş JPEG")
    n = (len(jpeg) + CHUNK - 1) // CHUNK
    if n > 0xFFFF:
        raise ValueError("JPEG çok büyük")
    out = []
    for i in range(n):
        part = jpeg[i * CHUNK:(i + 1) * CHUNK]
        last = 1 if i == n - 1 else 0
        hdr = bytes([0x02, 0x09, 0x00, last]) + len(part).to_bytes(2, "little") + i.to_bytes(2, "little")
        out.append((hdr + part).ljust(REPORT_LEN, b"\0"))
    return out


def find_device_paths(vid: int = VID, pid: int = PID) -> list[str]:
    tag = f"vid_{vid:04x}&pid_{pid:04x}"
    h = setupapi.SetupDiGetClassDevsW(ctypes.byref(GUID_HID), None, None, 0x12)  # PRESENT|DEVICEINTERFACE
    if h == INVALID_HANDLE:
        return []
    paths = []
    try:
        i = 0
        while True:
            ifd = SP_DEVICE_INTERFACE_DATA()
            ifd.cbSize = ctypes.sizeof(ifd)
            if not setupapi.SetupDiEnumDeviceInterfaces(h, None, ctypes.byref(GUID_HID), i, ctypes.byref(ifd)):
                break
            i += 1
            need = W.DWORD()
            setupapi.SetupDiGetDeviceInterfaceDetailW(h, ctypes.byref(ifd), None, 0, ctypes.byref(need), None)
            buf = ctypes.create_string_buffer(need.value)
            # SP_DEVICE_INTERFACE_DETAIL_DATA_W.cbSize: 64 bit'te 8
            ctypes.c_uint32.from_buffer(buf).value = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
            if setupapi.SetupDiGetDeviceInterfaceDetailW(h, ctypes.byref(ifd), buf, need, None, None):
                path = ctypes.wstring_at(ctypes.addressof(buf) + 4)
                if tag in path.lower():
                    paths.append(path)
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(h)
    return paths


class AxLcd:
    """Tek bir AX LCD bağlantısı. Tüm çağrılar aynı iş parçacığından yapılmalı (kilit yine de var)."""

    def __init__(self, path: str | None = None, timeout_ms: int = 1500):
        self.path = path
        self.timeout_ms = timeout_ms
        self.handle = None
        self.event = None
        self.firmware = ""
        self.lock = threading.Lock()

    # --- bağlantı ---
    def open(self) -> None:
        if self.path is None:
            paths = find_device_paths()
            if not paths:
                raise LcdError(2, t("lcd_not_found"))
            self.path = paths[0]
        h = k32.CreateFileW(self.path, GENERIC_RW, FILE_SHARE_RW, None, OPEN_EXISTING, FILE_FLAG_OVERLAPPED, None)
        if h in (None, INVALID_HANDLE):
            err = ctypes.get_last_error()
            self.path = None
            raise LcdError(err, t("lcd_open_failed", err=err))
        self.handle = h
        self.event = k32.CreateEventW(None, True, False, None)

    def close(self) -> None:
        with self.lock:
            if self.handle:
                k32.CloseHandle(self.handle)
            if self.event:
                k32.CloseHandle(self.event)
            self.handle = self.event = None

    @property
    def is_open(self) -> bool:
        return bool(self.handle)

    # --- düşük seviye ---
    def set_feature(self, data: bytes) -> None:
        buf = (ctypes.c_ubyte * 64)(*data[:64].ljust(64, b"\0"))
        with self.lock:
            if not hid.HidD_SetFeature(self.handle, buf, 64):
                raise LcdError(ctypes.get_last_error(), t("lcd_feature"))

    def get_feature(self, report_id: int, prefix: bytes = b"") -> bytes:
        buf = (ctypes.c_ubyte * 64)(*(bytes([report_id]) + prefix).ljust(64, b"\0"))
        with self.lock:
            if not hid.HidD_GetFeature(self.handle, buf, 64):
                raise LcdError(ctypes.get_last_error(), t("lcd_feature"))
        return bytes(buf)

    def _write(self, pkt: bytes) -> None:
        ov = OVERLAPPED()
        ov.hEvent = self.event
        k32.ResetEvent(self.event)
        n = W.DWORD()
        ok = k32.WriteFile(self.handle, pkt, len(pkt), ctypes.byref(n), ctypes.byref(ov))
        if not ok:
            err = ctypes.get_last_error()
            if err != ERROR_IO_PENDING:
                raise LcdError(err, t("lcd_write", err=err))
            if k32.WaitForSingleObject(self.event, self.timeout_ms) != WAIT_OBJECT_0:
                k32.CancelIoEx(self.handle, ctypes.byref(ov))
                k32.GetOverlappedResult(self.handle, ctypes.byref(ov), ctypes.byref(n), True)
                raise LcdError(1460, t("lcd_timeout"))
            if not k32.GetOverlappedResult(self.handle, ctypes.byref(ov), ctypes.byref(n), False):
                err = ctypes.get_last_error()
                raise LcdError(err, t("lcd_write", err=err))

    # --- yüksek seviye ---
    def init(self, brightness: int = 66) -> dict:
        fw = self.get_feature(0x0A)
        self.firmware = fw[6:16].split(b"\0")[0].decode("ascii", "replace")
        self.set_feature(b"\x03\x1a")
        info = self.get_feature(0x07, b"\x1a")
        w = int.from_bytes(info[7:9], "little")
        h = int.from_bytes(info[9:11], "little")
        self.set_brightness(brightness)
        return {"firmware": self.firmware, "width": w, "height": h}

    def set_brightness(self, value: int) -> None:
        v = max(0, min(100, int(value)))
        self.set_feature(bytes([0x03, 0x0C, v, 0, 0, 0, 0]) + WIDTH.to_bytes(2, "little")
                         + HEIGHT.to_bytes(2, "little") + b"\x04\x05")

    def poll(self) -> bytes:
        return self.get_feature(0x0F)

    def send_jpeg(self, jpeg: bytes) -> None:
        pkts = packetize(jpeg)
        with self.lock:
            for p in pkts:
                self._write(p)
