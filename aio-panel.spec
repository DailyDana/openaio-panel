# PyInstaller tanımı: pyinstaller --noconfirm aio-panel.spec  ->  dist/OpenAIOPanel/OpenAIOPanel.exe
# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

datas = [
    ("aio_panel/static", "aio_panel/static"),
    ("lib", "lib"),
    ("assets/icon.ico", "assets"),
    ("LICENSE", "."),
    ("THIRD-PARTY-NOTICES.md", "."),
]
datas += collect_data_files("pythonnet")      # Python.Runtime.dll
datas += collect_data_files("clr_loader")     # ClrLoader.dll (netfx yükleyici)
datas += collect_data_files("webview")        # WebView2 sarmalayıcı DLL'leri (panel penceresi)
binaries = collect_dynamic_libs("clr_loader") + collect_dynamic_libs("webview")

a = Analysis(
    ["main.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=["pystray._win32", "clr", "webview", "webview.platforms.edgechromium", "webview.platforms.winforms",
                   "aio_panel.i18n", "aio_panel.app", "aio_panel.web", "aio_panel.capture",
                   "aio_panel.sensors", "aio_panel.lcd", "aio_panel.render", "aio_panel.fans", "aio_panel.config"],
    excludes=["tkinter", "matplotlib", "numpy", "pytest", "frida", "playwright"],
    noarchive=False,
    # LGPL-3.0: pystray düz .py dosyaları olarak kurulur, kullanıcı değiştirebilir
    module_collection_mode={"pystray": "py"},
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="OpenAIOPanel",
    console=False,
    icon="assets/icon.ico",
    version="version_info.txt",
    uac_admin=False,   # yetki, zamanlanmış görevin "en yüksek ayrıcalık" ayarından gelir
)
coll = COLLECT(exe, a.binaries, a.datas, name="OpenAIOPanel")
