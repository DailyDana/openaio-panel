"""LibreHardwareMonitorLib sarmalayıcısı (pythonnet/coreclr). Yönetici yetkisi + PawnIO gerekir.

LHM iş parçacığı güvenli değil: bu sınıfın tüm yöntemleri aynı iş parçacığından çağrılmalı.
"""
from __future__ import annotations

import logging
import math
import os
import sys
from pathlib import Path

log = logging.getLogger("aio.sensors")
LIB_DIR = Path(__file__).resolve().parent.parent / "lib"
KEEP_TYPES = {"Temperature", "Fan", "Control", "Load", "Clock", "Power", "Data", "SmallData"}

_loaded = False


def pawnio_installed() -> bool:
    """PawnIO sürücüsü (LHM'nin donanım erişimi için) kurulu mu?"""
    import winreg
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Services\PawnIO"))
        return True
    except OSError:
        return False


# Otomatik sensör takma adları: her bilgisayarda (Intel/AMD/NVIDIA/Intel Arc) doğru sensörü bulur
AUTO_CPU = "auto:cpu"
AUTO_GPU = "auto:gpu"
_CPU_NAMES = ("CPU Package", "Core (Tctl/Tdie)", "Tctl", "Tdie", "CPU (Tctl/Tdie)", "Core Max", "Core Average")
_GPU_NAMES = ("GPU Core", "GPU Temperature", "GPU Hot Spot")


def resolve_auto(snap: dict) -> dict:
    """{'auto:cpu': gerçek kimlik, 'auto:gpu': gerçek kimlik}"""
    out = {}
    temps = [s for s in snap.values() if s["type"] == "Temperature"]
    cpu = [s for s in temps if "/intelcpu/" in s["id"] or "/amdcpu/" in s["id"]]
    for name in _CPU_NAMES:
        hit = next((s for s in cpu if s["name"] == name), None)
        if hit:
            out[AUTO_CPU] = hit["id"]
            break
    else:
        if cpu:
            out[AUTO_CPU] = cpu[0]["id"]
        else:  # işlemci sensörü yoksa anakartın CPU sıcaklığı
            mb = next((s for s in temps if "/lpc/" in s["id"] and s["name"] == "CPU"), None)
            if mb:
                out[AUTO_CPU] = mb["id"]
    gpu = [s for s in temps if s["id"].startswith("/gpu")]
    for name in _GPU_NAMES:
        hit = next((s for s in gpu if s["name"] == name), None)
        if hit:
            out[AUTO_GPU] = hit["id"]
            break
    else:
        if gpu:
            out[AUTO_GPU] = gpu[0]["id"]
    return out


def _load_clr():
    global _loaded
    if _loaded:
        return
    from pythonnet import load
    # .NET Framework 4.8 (Windows 10/11'de hazır) — ayrı .NET kurulumu gerekmez; lib/ net472 derlemeleri
    load("netfx")
    import clr  # noqa: F401
    sys.path.append(str(LIB_DIR))
    os.environ["PATH"] = str(LIB_DIR) + os.pathsep + os.environ.get("PATH", "")
    clr.AddReference(str(LIB_DIR / "LibreHardwareMonitorLib.dll"))
    _loaded = True


class Sensors:
    def __init__(self):
        _load_clr()
        from LibreHardwareMonitor.Hardware import Computer
        self.c = Computer()
        self.c.IsCpuEnabled = True
        self.c.IsGpuEnabled = True
        self.c.IsMotherboardEnabled = True
        self.c.IsMemoryEnabled = True
        self.c.IsControllerEnabled = False
        self.c.IsStorageEnabled = False
        self.c.IsNetworkEnabled = False
        self.c.Open()
        self.by_id = {}
        self.touched = set()

    def _walk(self, hw, out, hwname):
        hw.Update()
        for s in hw.Sensors:
            st = str(s.SensorType)
            if st not in KEEP_TYPES:
                continue
            sid = str(s.Identifier)
            self.by_id[sid] = s
            v = s.Value
            v = float(v) if v is not None else None
            if v is not None and not math.isfinite(v):
                v = None
            out[sid] = {"id": sid, "name": str(s.Name), "type": st, "hw": hwname, "value": v}
        for sub in hw.SubHardware:
            self._walk(sub, out, str(sub.Name))

    def read(self) -> dict:
        out = {}
        for hw in self.c.Hardware:
            self._walk(hw, out, str(hw.Name))
        return out

    def controls(self, snap: dict) -> list[dict]:
        """Kontrol edilebilir kanallar; aynı sıradaki fan RPM sensörüyle eşleştirilir."""
        res = []
        for sid, s in snap.items():
            if s["type"] != "Control":
                continue
            rpm_id = sid.replace("/control/", "/fan/")
            res.append({"id": sid, "name": s["name"], "hw": s["hw"], "value": s["value"],
                        "rpm_id": rpm_id if rpm_id in snap else None,
                        "rpm": snap.get(rpm_id, {}).get("value")})
        return res

    def set_control(self, sid: str, pct: float) -> None:
        s = self.by_id.get(sid)
        if s is None or s.Control is None:
            raise KeyError(sid)
        s.Control.SetSoftware(float(pct))
        self.touched.add(sid)

    def reset_control(self, sid: str) -> None:
        s = self.by_id.get(sid)
        if s is not None and s.Control is not None:
            s.Control.SetDefault()
        self.touched.discard(sid)

    def reset_all(self) -> None:
        """Dokunulan (yoksa tüm) kontrol kanallarını BIOS'a geri verir."""
        ids = list(self.touched) or [k for k, s in self.by_id.items() if str(s.SensorType) == "Control"]
        for sid in ids:
            try:
                self.reset_control(sid)
            except Exception as e:  # noqa: BLE001
                log.warning("kanal sıfırlanamadı %s: %s", sid, e)

    def close(self) -> None:
        try:
            self.c.Close()
        except Exception:  # noqa: BLE001
            pass


def restore_all_defaults() -> None:
    """Gözcü süreç için: tüm fan kanallarını BIOS kontrolüne döndürür."""
    s = Sensors()
    try:
        s.read()
        for sid, sen in list(s.by_id.items()):
            if str(sen.SensorType) == "Control" and sen.Control is not None:
                try:
                    sen.Control.SetDefault()
                except Exception as e:  # noqa: BLE001
                    log.warning("SetDefault %s: %s", sid, e)
    finally:
        s.close()
