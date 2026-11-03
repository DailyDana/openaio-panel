"""LibreHardwareMonitorLib'i ve bağımlılıklarını NuGet'ten .NET Framework 4.7.2 için indirir -> lib/
Böylece program Windows 10/11'de hazır gelen .NET Framework 4.8 ile çalışır, ayrı .NET kurulumu gerekmez.

Kullanım:  python tools/fetch_lhm.py [sürüm]     (varsayılan 0.9.6)
"""
from __future__ import annotations

import io
import re
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "lib"  # --out <klasör> ile değiştirilebilir
FW_PREF = ["net472", "net471", "net47", "net462", "net461", "net46", "net452", "net45", "netstandard2.0"]
GROUP_NAMES = {"net472": ".NETFramework4.7.2", "net471": ".NETFramework4.7.1", "net47": ".NETFramework4.7",
               "net462": ".NETFramework4.6.2", "net461": ".NETFramework4.6.1", "net46": ".NETFramework4.6",
               "net452": ".NETFramework4.5.2", "net45": ".NETFramework4.5", "netstandard2.0": ".NETStandard2.0"}
# .NET Framework 4.8'de zaten bulunan (paket gerektirmeyen) çerçeve derlemeleri
SKIP = {"netstandard.library", "microsoft.netcore.platforms", "microsoft.netframework.referenceassemblies"}


def get(url: str) -> bytes:
    import time
    req = urllib.request.Request(url, headers={"User-Agent": "openaio-panel-build"})
    for attempt in range(5):
        try:
            return urllib.request.urlopen(req, timeout=60).read()
        except OSError:
            if attempt == 4:
                raise
            time.sleep(2 * (attempt + 1))


def min_version(spec: str) -> str:
    return spec.strip("[]() ").split(",")[0].strip()


def fetch(pid: str, ver: str, seen: dict, fw_hint: str = "net472") -> None:
    key = pid.lower()
    if key in SKIP or key in seen:
        return
    data = get(f"https://api.nuget.org/v3-flatcontainer/{key}/{ver}/{key}.{ver}.nupkg")
    z = zipfile.ZipFile(io.BytesIO(data))
    names = z.namelist()
    # önce çalışma zamanına özel (runtimes/win-x64/lib/<fw>/), yoksa genel lib/<fw>/
    prefix = "runtimes/win-x64/lib/" if any(n.lower().startswith("runtimes/win-x64/lib/") for n in names) else "lib/"
    depth = prefix.count("/")
    fws = {n.split("/")[depth].lower() for n in names if n.lower().startswith(prefix) and n.count("/") > depth}
    chosen = next((f for f in FW_PREF if f in fws), None)
    seen[key] = (ver, chosen)
    if chosen:
        for n in names:
            if n.lower().startswith(f"{prefix}{chosen}/") and n.lower().endswith(".dll"):
                (OUT / Path(n).name).write_bytes(z.read(n))
    nuspec = z.read(next(n for n in names if n.endswith(".nuspec"))).decode("utf-8", "replace")
    groups = dict(re.findall(r'<group targetFramework="([^"]+)"\s*/?>(.*?)(?:</group>|(?=<group)|$)', nuspec, re.S))
    want = GROUP_NAMES.get(chosen or fw_hint, ".NETFramework4.7.2")
    body = None
    for gname in (want, ".NETFramework4.6.2", ".NETFramework4.6.1", ".NETStandard2.0"):
        for g, b in groups.items():
            if g.lower().replace(" ", "") == gname.lower():
                body = b
                break
        if body is not None:
            break
    if body is None and not groups:
        body = nuspec
    for dep, dver in re.findall(r'<dependency id="([^"]+)" version="([^"]+)"', body or ""):
        fetch(dep, min_version(dver), seen)


def main() -> None:
    global OUT
    args = sys.argv[1:]
    if "--out" in args:
        i = args.index("--out")
        OUT = Path(args[i + 1]).resolve()
        del args[i:i + 2]
    ver = args[0] if args else "0.9.6"
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    seen: dict = {}
    fetch("LibreHardwareMonitorLib", ver, seen)
    for k, (v, fw) in sorted(seen.items()):
        print(f"{k:45} {v:12} {fw}")
    (OUT / "PAKETLER.txt").write_text("\n".join(f"{k} {v} {fw}" for k, (v, fw) in sorted(seen.items())),
                                      encoding="utf-8")


if __name__ == "__main__":
    main()
