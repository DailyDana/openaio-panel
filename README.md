<p align="center"><img src="assets/icon.png" width="96" alt=""></p>

# AIO Panel

A small Windows app that replaces **TT RGB Plus** for the LCD on Thermaltake AIO coolers, and adds
fan/pump control through the motherboard. The settings panel opens in its own window (WebView2), in English
or Turkish; it is also reachable in any browser at `http://127.0.0.1:8787`.

> Türkçe açıklama aşağıda.

## What it does

- **LCD:** plays GIF / WebP / APNG / PNG / JPG, playlist with slideshow, brightness, zoom/offset,
  free rotation of the image (dial or slider, 1° steps), mounting orientation, screen off
- **Mirror:** shows a monitor or a single window on the LCD (works while the window is behind others)
- **Info overlay:** any sensor (CPU/GPU temperature, load, pump/fan RPM…), clock or text; place it by
  clicking on the preview; size, color, font, layout; ready-made presets
- **Fans and pump:** per header BIOS / fixed / temperature curve, with hysteresis and ramp limits
- **Safety:** critical temperature → all managed fans 100% · missing sensor → 100% · pump never below 50% ·
  on exit or crash the fans are handed back to the BIOS (a watchdog process restarts the app)
- ~120 MB RAM, a few % of one CPU core

## Supported hardware

| | |
|---|---|
| LCD | Thermaltake **Toughliquid Ultra** LCD (USB `264A:2328`, reported as "AX", 480×480). Tested on firmware 1.0.5.4. |
| Fans / temperatures | Anything LibreHardwareMonitor supports (most Intel/AMD boards, Intel/AMD/NVIDIA GPUs) |
| OS | Windows 10/11 x64 |

Other Thermaltake LCDs (LCD Panel Kit, Floe/TH Ultra, ...) use different protocols and are **not supported yet**.
If you own one, open an issue — a USB capture of TT RGB Plus is usually enough to add it.

## Install

1. Download `AIO-Panel-Setup-x.y.z.exe` from [Releases](../../releases) and run it.
2. Keep the default options:
   - start at sign-in (runs elevated; needed for fan/temperature access)
   - stop TT RGB Plus from auto-starting (both cannot drive the LCD at the same time)
   - install the PawnIO driver if missing (downloaded from its [official release](https://pawnio.eu))
3. The panel opens in its own window. Later: Start menu → **AIO Panel**, or the tray icon.
   The language follows the installer (switch it any time from the top-right menu).

Uninstalling removes the scheduled task, returns the fans to the BIOS and re-enables TT RGB Plus if the
installer had disabled it. Your settings and media stay in `%APPDATA%\AIO-Panel`.

## LCD protocol (Toughliquid "AX")

Reverse-engineered from TT RGB Plus 3.0.7. All HID, no driver needed.

| Step | Report | Bytes |
|---|---|---|
| Prepare | SetFeature | `03 1a` |
| Screen info | GetFeature | `07 1a` → `07 00 … e0 01 e0 01 04 05` (480×480) |
| Brightness / mode | SetFeature | `03 0c BR 00 00 00 00 e0 01 e0 01 04 05` (BR = 0–100) |
| Frame | Output, 1024 B | `02 09 00 LAST  LEN(2, LE)  SEQ(2, LE)` + up to 1016 B of JPEG |
| Poll | GetFeature | `0f` (TT asks every ~2 s) |
| Firmware | GetFeature | `0a` |

## Build from source

Python 3.12+, Inno Setup 6.

```powershell
pip install pillow psutil pythonnet pystray pywebview pyinstaller pytest
python tools/fetch_lhm.py     # LibreHardwareMonitorLib + deps (net472) -> lib/
.\build.ps1 -Version 0.1.0    # tests -> PyInstaller -> dist\AIO-Panel-Setup-0.1.0.exe
```

Run without packaging (elevated shell): `python main.py --worker` · restore BIOS fan control: `python main.py --restore`

## License

MIT. Bundled components and their licenses: [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
Not affiliated with Thermaltake.

---

## Türkçe

Thermaltake AIO soğutucuların LCD ekranı için **TT RGB Plus yerine** kullanılabilen hafif bir program.
Anakart üzerinden fan ve pompa kontrolü de yapar. Ayarlar tarayıcıda açılan yerel bir panelden yapılır.

**Kurulum:** [Releases](../../releases) sayfasından `AIO-Panel-Setup-x.y.z.exe` dosyasını indirip çalıştırın,
varsayılan seçenekleri bırakın. Panel kurulumdan sonra kendi penceresinde açılır (Türkçe/İngilizce, sağ üstten değiştirilir); daha sonra Başlat menüsünden **AIO Panel**
ya da sistem tepsisindeki simgeden ulaşılır.

**Özellikler:** GIF/görsel oynatma ve derece derece döndürme, monitör ya da pencere yansıtma, ekrana sıcaklık/saat/yazı
ekleme, fan ve pompa için sabit hız ya da sıcaklık eğrisi. Program kapanır ya da çökerse fanlar BIOS'a döner.

**Desteklenen ekran:** Thermaltake Toughliquid Ultra LCD (USB `264A:2328`). Başka bir Thermaltake LCD'niz varsa
issue açın.
