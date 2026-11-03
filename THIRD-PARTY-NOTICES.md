# Third-party notices

OpenAIO Panel itself is MIT-licensed (see `LICENSE`). The release bundles the following components,
each under its own license. Source code for every component is available at the linked project.

| Component | Version | License | Source |
|---|---|---|---|
| LibreHardwareMonitorLib | 0.9.6 | MPL-2.0 | https://github.com/LibreHardwareMonitor/LibreHardwareMonitor |
| BlackSharp.Core | 1.0.7 | MPL-2.0 | https://github.com/Blacktempel/BlackSharp |
| DiskInfoToolkit | 1.1.2 | MPL-2.0 | https://github.com/Blacktempel/DiskInfoToolkit |
| RAMSPDToolkit-NDD | 1.4.2 | MPL-2.0 | https://github.com/Blacktempel/RAMSPDToolkit |
| HidSharp | 2.6.4 | Apache-2.0 | https://www.zer7.com/software/hidsharp |
| System.Buffers, System.CodeDom, System.Management, System.Memory, System.Numerics.Vectors, System.Runtime.CompilerServices.Unsafe, System.Security.AccessControl, System.Security.Principal.Windows, System.Threading.AccessControl | see `lib/PAKETLER.txt` | MIT | https://github.com/dotnet |
| Python | 3.x | PSF License | https://www.python.org |
| pythonnet / clr_loader | 3.x / 0.3.x | MIT | https://github.com/pythonnet/pythonnet |
| Pillow | 12.x | MIT-CMU (HPND) | https://github.com/python-pillow/Pillow |
| psutil | 7.x | BSD-3-Clause | https://github.com/giampaolo/psutil |
| pystray | 0.19.x | LGPL-3.0 | https://github.com/moses-palmer/pystray |
| pywebview (incl. Microsoft WebView2 SDK wrappers) | 6.x | BSD-3-Clause (WebView2 SDK: Microsoft, BSD-style) | https://github.com/r0x0r/pywebview |
| bottle / proxy_tools | — | MIT | https://github.com/bottlepy/bottle |

The MPL-2.0 components are distributed unmodified as compiled assemblies (`lib/`).
pystray is shipped as plain `.py` files inside the installation folder (`_internal/pystray/`), so it can be
replaced with a modified version as permitted by the LGPL-3.0.

**Not bundled:** the PawnIO driver (https://pawnio.eu), which LibreHardwareMonitor needs for CPU temperature
and fan access. The installer can download it from its official release URL and run its own installer.
