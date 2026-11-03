"""Fan/pompa eğri mantığı (donanımdan bağımsız, test edilebilir).

Güvenlik kuralları:
  * Kaynak sensör yoksa / okunamıyorsa -> %100
  * Kritik sensör (varsayılan CPU paket) eşiği aşarsa -> yönetilen tüm kanallar %100
  * Adı "pump" içeren kanalın tabanı %50'nin altına inemez
  * "bios" modundaki kanala hiç dokunulmaz (None döner)
"""
from __future__ import annotations

import math

PUMP_FLOOR = 50.0


def interp(points: list, x: float) -> float:
    pts = sorted((float(a), float(b)) for a, b in points)
    if not pts:
        return 100.0
    if x <= pts[0][0]:
        return pts[0][1]
    if x >= pts[-1][0]:
        return pts[-1][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x0 <= x <= x1:
            if x1 == x0:
                return y1
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return pts[-1][1]


def _valid(v) -> bool:
    return v is not None and isinstance(v, (int, float)) and math.isfinite(v)


def floor_for(name: str, cfg_min: float) -> float:
    f = max(0.0, float(cfg_min))
    if "pump" in name.lower():
        f = max(f, PUMP_FLOOR)
    return min(f, 100.0)


class ChannelState:
    __slots__ = ("temp", "output")

    def __init__(self):
        self.temp = None     # histerezisli sıcaklık
        self.output = None   # son uygulanan %


def step(name: str, ch: dict, values: dict, state: ChannelState, dt: float,
         critical: bool) -> tuple[float | None, str]:
    """Bir kanal için yeni çıkışı hesaplar. (yüzde ya da None=BIOS, açıklama) döner."""
    mode = ch.get("mode", "bios")
    if mode == "bios":
        state.temp = state.output = None
        return None, "bios"
    lo = floor_for(name, ch.get("min", 0))
    reason = ""
    if critical:
        target, reason = 100.0, "critical"
    elif mode == "fixed":
        target = float(ch.get("fixed", 100))
    elif mode == "curve":
        t = values.get(ch.get("source"))
        if not _valid(t):
            target, reason = 100.0, "no_sensor"
            state.temp = None
        else:
            h = max(0.0, float(ch.get("hysteresis", 0)))
            if state.temp is None or t > state.temp or state.temp - t >= h:
                state.temp = t
            target = interp(ch.get("points") or [], state.temp)
    else:
        target, reason = 100.0, "unknown"
    target = max(lo, min(100.0, target))

    prev = state.output
    if prev is None or critical or reason:
        out = target
    else:
        up = max(0.1, float(ch.get("step_up", 10))) * dt
        down = max(0.1, float(ch.get("step_down", 3))) * dt
        out = min(target, prev + up) if target > prev else max(target, prev - down)
    out = round(max(lo, min(100.0, out)), 1)
    state.output = out
    # durum kodu: bios | critical | no_sensor | unknown | fixed | "<sıcaklık>°C"
    return out, reason or ("fixed" if mode == "fixed" else f"{state.temp:.0f}°C")


def is_critical(fcfg: dict, values: dict) -> bool:
    v = values.get(fcfg.get("critical_sensor"))
    return _valid(v) and v >= float(fcfg.get("critical_temp", 90))
