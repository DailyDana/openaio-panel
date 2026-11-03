<#
  AIO Panel kurulum yardımcısı (kurulum/kaldırma programı yönetici olarak çağırır).
    -Install -Exe <yol> [-User <DOMAIN\ad>] [-DisableTT] : oturum açılışı görevi (en yüksek ayrıcalık) oluşturur
    -Uninstall                                           : görevi siler, TT görevini (devre dışıysa) geri açar
#>
param(
    [switch]$Install,
    [switch]$Uninstall,
    [string]$Exe,
    [string]$User = '',
    [switch]$DisableTT
)
$ErrorActionPreference = 'Stop'
$TaskName = 'AIO Panel'
$Marker = Join-Path $env:ProgramData 'AIO-Panel\tt-disabled-by-aio-panel'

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
        -Settings $settings -Description 'AIO Panel: AIO LCD ekranı + fan/pompa kontrolü' -Force | Out-Null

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
    Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
    if (Test-Path $Marker) {
        Get-ScheduledTask -TaskName 'TT RGB PLUS' -ErrorAction SilentlyContinue | Enable-ScheduledTask | Out-Null
        Remove-Item $Marker -Force
    }
    exit 0
}
throw "-Install ya da -Uninstall verin"
