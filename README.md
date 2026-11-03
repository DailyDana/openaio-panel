<p align="center"><img src="assets/icon.png" width="96" alt=""></p>

# OpenAIO Panel

An open-source Windows app that replaces **TT RGB Plus** for the LCD on Thermaltake AIO coolers, and adds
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

**Fans and temperatures** work on most PCs regardless of the cooler brand: anything LibreHardwareMonitor
supports (most Intel/AMD boards, Intel/AMD/NVIDIA GPUs), as long as the pump and fans are plugged into
motherboard headers. Windows 10/11 x64.

**LCD screens** (Thermaltake, USB vendor `264A`):

| Cooler | Screen | Status |
|---|---|---|
| Toughliquid Ultra 240 / 280 / 360 / 420 (incl. RGB) | 2.1" round, 480×480, `264A:2328` "AX" | ✅ tested (one unit, firmware 1.0.5.4) |
| Floe RC Ultra 240 / 360 — CPU block | same 2.1" "AX" screen | 🟡 should work (same driver class in TT RGB Plus), untested |
| Floe RC Ultra — memory block | 3.9" | ❌ not yet (sibling protocol, needs an owner to test) |
| Floe Ultra, TH V2/V3 Ultra, MAGFloe Ultra, LCD kits, ... | various | ❌ different protocols |

Some later production batches of the same coolers use an "HKC" screen with a different protocol. The app
recognises this (it only reads the firmware reply first and never sends commands to a screen it does not
understand) and shows a message instead.

**Help add your screen:** open the **About** tab → *Create diagnostics file* → attach it to a
[new issue](../../issues/new). The file lists Thermaltake USB devices and their report sizes; it contains no
serial numbers, user names or file paths. A USB capture of TT RGB Plus sending an image (Wireshark + USBPcap)
helps the most.

## Updates

The app checks GitHub for a newer published release once a day (can be turned off in **About**). When one is
available it shows a banner and a tray notification; *Update now* downloads the installer, verifies it against
the release's `.sha256` file and installs it silently, keeping your previous installer choices.

## Install

1. Download `OpenAIO-Panel-Setup-x.y.z.exe` from [Releases](../../releases) and run it.
2. Keep the default options:
   - start at sign-in (runs elevated; needed for fan/temperature access)
   - stop TT RGB Plus from auto-starting (both cannot drive the LCD at the same time)
   - install the PawnIO driver if missing (downloaded from its [official release](https://pawnio.eu))
3. The panel opens in its own window. Later: Start menu → **OpenAIO Panel**, or the tray icon.
   The language follows the installer (switch it any time from the top-right menu).

Uninstalling removes the scheduled task, returns the fans to the BIOS and re-enables TT RGB Plus if the
installer had disabled it. Your settings and media stay in `%APPDATA%\OpenAIO-Panel`.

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
.\build.ps1 -Version 0.2.0    # tests -> PyInstaller -> dist\OpenAIO-Panel-Setup-0.2.0.exe
```

Run without packaging (elevated shell): `python main.py --worker` · restore BIOS fan control: `python main.py --restore`

## License

MIT. Bundled components and their licenses: [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

OpenAIO Panel is an independent project and is not affiliated with, endorsed by or supported by Thermaltake. Thermaltake, Toughliquid and Floe are trademarks of their owner and are used here only to describe hardware compatibility.

---

## Türkçe

Thermaltake AIO soğutucuların LCD ekranı için **TT RGB Plus yerine** kullanılabilen açık kaynak, hafif bir program. Thermaltake ile bağlantısı yoktur.
Anakart üzerinden fan ve pompa kontrolü de yapar. Ayarlar tarayıcıda açılan yerel bir panelden yapılır.

**Kurulum:** [Releases](../../releases) sayfasından `OpenAIO-Panel-Setup-x.y.z.exe` dosyasını indirip çalıştırın,
varsayılan seçenekleri bırakın. Panel kurulumdan sonra kendi penceresinde açılır (Türkçe/İngilizce, sağ üstten değiştirilir); daha sonra Başlat menüsünden **OpenAIO Panel**
ya da sistem tepsisindeki simgeden ulaşılır.

**Özellikler:** GIF/görsel oynatma ve derece derece döndürme, monitör ya da pencere yansıtma, ekrana sıcaklık/saat/yazı
ekleme, fan ve pompa için sabit hız ya da sıcaklık eğrisi. Program kapanır ya da çökerse fanlar BIOS'a döner.

**Desteklenen ekran:** Thermaltake Toughliquid Ultra LCD (USB `264A:2328`). Başka bir Thermaltake LCD'niz varsa
issue açın.
