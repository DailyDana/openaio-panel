<#
  OpenAIO Panel sürüm derlemesi:  .\build.ps1 [-Version 0.1.0]
  1) testler  2) simge  3) PyInstaller -> dist\OpenAIOPanel  4) Inno Setup -> dist\OpenAIO-Panel-Setup-<sürüm>.exe
  Gerekenler: python (pillow psutil pythonnet pystray pyinstaller pytest), Inno Setup 6 (ISCC.exe)
#>
param([string]$Version = '0.1.0')
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

python -m pytest -q
if ($LASTEXITCODE) { throw "testler başarısız" }
python tools\make_icon.py

# sürüm numarasını exe bilgisine işle
(Get-Content version_info.txt -Raw) -replace '\d+\.\d+\.\d+', $Version `
    -replace 'filevers=\(\d+, \d+, \d+, 0\)', ("filevers=(" + ($Version -replace '\.', ', ') + ", 0)") `
    -replace 'prodvers=\(\d+, \d+, \d+, 0\)', ("prodvers=(" + ($Version -replace '\.', ', ') + ", 0)") |
    Set-Content version_info.txt -Encoding utf8
(Get-Content aio_panel\version.py -Raw) -replace '__version__ = "[^"]+"', "__version__ = `"$Version`"" |
    Set-Content aio_panel\version.py -Encoding utf8 -NoNewline

python -m PyInstaller --noconfirm --clean aio-panel.spec
if ($LASTEXITCODE) { throw "PyInstaller başarısız" }

$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe") |
        Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 (ISCC.exe) bulunamadı" }
& $iscc "/DAppVersion=$Version" installer\aio-panel.iss
if ($LASTEXITCODE) { throw "Inno Setup başarısız" }

$setup = Join-Path $root "dist\OpenAIO-Panel-Setup-$Version.exe"
$hash = (Get-FileHash $setup -Algorithm SHA256).Hash.ToLower()
"$hash  OpenAIO-Panel-Setup-$Version.exe" | Set-Content "$setup.sha256" -Encoding ascii
Write-Host "Hazır: $setup`nSHA256: $hash"
