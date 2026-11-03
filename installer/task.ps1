<#
  OpenAIO Panel kurulum yardımcısı (kurulum/kaldırma programı yönetici olarak çağırır).
    -Migrate                                             : eski "AIO Panel" (0.1.x) görevini ve işaretini temizler/taşır
    -Install -Exe <yol> [-User <DOMAIN\ad>] [-DisableTT] : oturum açılışı görevi (en yüksek ayrıcalık) oluşturur
    -Uninstall                                           : görevi siler, TT görevini (kurulum kapattıysa) geri açar
#>
param(
    [switch]$Migrate,
    [switch]$Install,
    [switch]$Uninstall,
    [string]$Exe,
    [string]$User = '',
    [switch]$DisableTT
)
$ErrorActionPreference = 'Stop'
$TaskName   = 'OpenAIO Panel'
$LegacyTask = 'AIO Panel'
$Marker       = Join-Path $env:ProgramData 'OpenAIO-Panel\tt-disabled-by-openaio-panel'
$LegacyMarker = Join-Path $env:ProgramData 'AIO-Panel\tt-disabled-by-aio-panel'

if ($Migrate) {
    # 0.1.x "AIO Panel" görevi: durdur ve sil (yenisi -Install ile kurulur)
    Stop-ScheduledTask -TaskName $LegacyTask -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $LegacyTask -Confirm:$false -ErrorAction SilentlyContinue
    # "TT'yi biz kapattık" işaretini taşı ki kaldırırken TT geri açılabilsin
    if (Test-Path $LegacyMarker) {
        New-Item -ItemType Directory -Force (Split-Path $Marker) | Out-Null
        Move-Item $LegacyMarker $Marker -Force
        Remove-Item (Split-Path $LegacyMarker) -Recurse -Force -ErrorAction SilentlyContinue
    }
    exit 0
}

if ($Install) {
    if (-not (Test-Path $Exe)) { throw "exe bulunamadı: $Exe" }
    # Kurulum başka bir yönetici hesabıyla yükseltilmiş olabilir: görevi masaüstünde oturumu açık kullanıcıya bağla
    if (-not $User) { $User = (Get-CimInstance Win32_ComputerSystem).UserName }
    if (-not $User) { $User = "$env:USERDOMAIN\$env:USERNAME" }
    $action    = New-ScheduledTaskAction -Execute $Exe -WorkingDirectory (Split-Path $Exe)
    $trigger   = New-ScheduledTaskTrigger -AtLogOn -User $User
    $trigger.Delay = 'PT10S'
    $principal = New-ScheduledTaskPrincipal -UserId $User -LogonType Interactive -RunLevel Highest
    $settings  = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
                 -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew `
                 -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -StartWhenAvailable
    Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Principal $principal `
        -Settings $settings -Description 'OpenAIO Panel: AIO LCD screen + fan/pump control' -Force | Out-Null

    if ($DisableTT) {
        $tt = Get-ScheduledTask -TaskName 'TT RGB PLUS' -ErrorAction SilentlyContinue
        if ($tt -and $tt.State -ne 'Disabled') {
            $tt | Disable-ScheduledTask | Out-Null
            New-Item -ItemType Directory -Force (Split-Path $Marker) | Out-Null
            Set-Content -Path $Marker -Value (Get-Date -Format o)
        }
        Get-Process TTRGBPlus, TTRGBPLUSGUI_V3 -ErrorAction SilentlyContinue | Stop-Process -Force
    }
    exit 0
}

if ($Uninstall) {
    foreach ($n in $TaskName, $LegacyTask) {
        Stop-ScheduledTask -TaskName $n -ErrorAction SilentlyContinue
        Unregister-ScheduledTask -TaskName $n -Confirm:$false -ErrorAction SilentlyContinue
    }
    foreach ($m in $Marker, $LegacyMarker) {
        if (Test-Path $m) {
            Get-ScheduledTask -TaskName 'TT RGB PLUS' -ErrorAction SilentlyContinue | Enable-ScheduledTask | Out-Null
            Remove-Item $m -Force
        }
    }
    exit 0
}
throw "-Migrate, -Install ya da -Uninstall verin"
