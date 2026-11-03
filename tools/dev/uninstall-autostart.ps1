<#
  AIO Panel otomatik başlatmasını kaldırır ve TT RGB Plus'ı eski hâline getirir.
  Ne yapar: "AIO Panel" görevini durdurup siler, programı kapatır (fanlar BIOS'a döner),
  Başlat menüsü kısayolunu siler, "TT RGB PLUS" görevini yeniden etkinleştirir.
  Ne zaman çalıştırılır: AIO Panel'den vazgeçip TT RGB Plus'a dönmek istendiğinde, yönetici PowerShell'den.
  Ayarlar ve medya (%APPDATA%\AIO-Panel) silinmez.
#>
#Requires -RunAsAdministrator
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Stop-ScheduledTask -TaskName 'AIO Panel' -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name='python.exe'" |
    Where-Object { $_.CommandLine -match [regex]::Escape((Join-Path $root 'main.py')) } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
# zorla kapatıldıysa fanları BIOS'a geri ver
& python (Join-Path $root 'main.py') --restore
Unregister-ScheduledTask -TaskName 'AIO Panel' -Confirm:$false -ErrorAction SilentlyContinue
Remove-Item (Join-Path ([Environment]::GetFolderPath('Programs')) 'AIO Panel.lnk') -ErrorAction SilentlyContinue
Get-ScheduledTask -TaskName 'TT RGB PLUS' -ErrorAction SilentlyContinue | Enable-ScheduledTask | Out-Null
Write-Host "AIO Panel kaldırıldı, TT RGB PLUS görevi yeniden etkin. TT'yi şimdi açmak için: Start-ScheduledTask 'TT RGB PLUS'"
