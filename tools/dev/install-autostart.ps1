<#
  AIO Panel otomatik başlatma kurulumu.
  Ne yapar:
    1) "AIO Panel" zamanlanmış görevini oluşturur: oturum açılınca, en yüksek yetkiyle,
       pythonw main.py (gözcü) çalışır. Fan/sıcaklık için yönetici yetkisi gerekir.
    2) TT RGB Plus'ın "TT RGB PLUS" görevini DEVRE DIŞI bırakır (silmez) ve açıksa kapatır;
       ikisi aynı anda LCD'ye yazamaz.
    3) Başlat menüsüne "AIO Panel" kısayolu ekler (paneli açar; kapalıysa programı başlatır).
  Ne zaman çalıştırılır: bir kez, yönetici PowerShell'den. Geri almak için: uninstall-autostart.ps1
#>
#Requires -RunAsAdministrator
$ErrorActionPreference = 'Stop'
$root    = Split-Path -Parent $MyInvocation.MyCommand.Path
# WindowsApps takma adı yerine gerçek yorumlayıcı yolu
$pyexe   = (& python -c "import sys; print(sys.executable)").Trim()
$pythonw = Join-Path (Split-Path $pyexe) 'pythonw.exe'
if (-not (Test-Path $pythonw)) { throw "pythonw.exe bulunamadı" }
$main = Join-Path $root 'main.py'

# 1) AIO Panel görevi
$action   = New-ScheduledTaskAction -Execute $pythonw -Argument "`"$main`"" -WorkingDirectory $root
$trigger  = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$trigger.Delay = 'PT10S'
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
            -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew `
            -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -StartWhenAvailable
Register-ScheduledTask -TaskName 'AIO Panel' -Action $action -Trigger $trigger -Principal $principal `
    -Settings $settings -Description 'Thermaltake AX LCD + fan/pompa kontrolü (D:\Projects\aio-panel)' -Force | Out-Null
Write-Host "Görev oluşturuldu: AIO Panel -> $pythonw `"$main`""

# 2) TT RGB Plus'ı devre dışı bırak
$tt = Get-ScheduledTask -TaskName 'TT RGB PLUS' -ErrorAction SilentlyContinue
if ($tt) { $tt | Disable-ScheduledTask | Out-Null; Write-Host "TT RGB PLUS görevi devre dışı bırakıldı" }
Get-Process TTRGBPlus, TTRGBPLUSGUI_V3 -ErrorAction SilentlyContinue | Stop-Process -Force
Write-Host "TT RGB Plus süreçleri kapatıldı"

# 3) Başlat menüsü kısayolu
$lnk = Join-Path ([Environment]::GetFolderPath('Programs')) 'AIO Panel.lnk'
$sh = New-Object -ComObject WScript.Shell
$s = $sh.CreateShortcut($lnk)
$s.TargetPath = $pythonw
$s.Arguments = "`"$main`" --open"
$s.WorkingDirectory = $root
$s.Description = 'AIO Panel ayarlarını aç'
$s.Save()
Write-Host "Kısayol: $lnk"

# Şimdi başlat (zaten çalışıyorsa görev yeni kopya açmaz)
Start-ScheduledTask -TaskName 'AIO Panel'
Write-Host "Başlatıldı. Panel: http://127.0.0.1:8787"
