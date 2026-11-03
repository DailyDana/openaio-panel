; OpenAIO Panel kurulum programı (Inno Setup 6.1+)
; Derleme: build.ps1  (önce PyInstaller ile dist\OpenAIOPanel oluşturulur)
; 0.1.x "AIO Panel" kurulumlarını yerinde yükseltir (aynı AppId): eski klasör/görev/kısayollar temizlenir.

#ifndef AppVersion
  #define AppVersion "0.2.0"
#endif
#define AppName "OpenAIO Panel"
#define AppExe "OpenAIOPanel.exe"
#define RepoUrl "https://github.com/DailyDana/openaio-panel"
#define LegacyName "AIO Panel"
#define LegacyExe "AIOPanel.exe"
#define PawnIOUrl "https://github.com/namazso/PawnIO.Setup/releases/latest/download/PawnIO_setup.exe"

[Setup]
AppId={{6C1E5C1F-8E0A-4C52-9B7E-3A7D2B1AA105}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=DailyDana
AppPublisherURL={#RepoUrl}
AppSupportURL={#RepoUrl}/issues
AppUpdatesURL={#RepoUrl}/releases
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
UsePreviousAppDir=no
UsePreviousGroup=no
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\dist
OutputBaseFilename=OpenAIO-Panel-Setup-{#AppVersion}
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=no
LicenseFile=..\LICENSE

[Languages]
Name: "tr"; MessagesFile: "compiler:Languages\Turkish.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
tr.TaskAutostart=Oturum açılınca otomatik başlat (önerilir; fan/sıcaklık için yönetici yetkisiyle çalışır)
en.TaskAutostart=Start automatically at sign-in (recommended; runs elevated for fan/temperature access)
tr.TaskDisableTT=TT RGB Plus'ın otomatik açılmasını kapat (ikisi aynı anda ekrana yazamaz)
en.TaskDisableTT=Stop TT RGB Plus from starting automatically (both cannot drive the screen at once)
tr.TaskPawnIO=PawnIO sürücüsünü indir ve kur (işlemci sıcaklığı ve fan kontrolü için gerekli)
en.TaskPawnIO=Download and install the PawnIO driver (required for CPU temperature and fan control)
tr.GroupOptions=Seçenekler:
en.GroupOptions=Options:
tr.OpenPanel=Ayar panelini aç
en.OpenPanel=Open the settings panel
tr.InstallingPawnIO=PawnIO sürücüsü kuruluyor...
en.InstallingPawnIO=Installing the PawnIO driver...
tr.SettingUpTask=Otomatik başlatma ayarlanıyor...
en.SettingUpTask=Setting up autostart...
tr.PawnIOFailed=PawnIO indirilemedi. Kuruluma onsuz devam edilecek; daha sonra https://pawnio.eu adresinden kurabilirsiniz.
en.PawnIOFailed=Could not download PawnIO. Setup will continue without it; you can install it later from https://pawnio.eu.

[Tasks]
Name: "autostart"; Description: "{cm:TaskAutostart}"; GroupDescription: "{cm:GroupOptions}"
Name: "disablett"; Description: "{cm:TaskDisableTT}"; GroupDescription: "{cm:GroupOptions}"; Check: TTTaskExists
Name: "pawnio"; Description: "{cm:TaskPawnIO}"; GroupDescription: "{cm:GroupOptions}"; Check: not PawnIOInstalled
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; 0.1.x "AIO Panel" kalıntıları (program klasörü, Başlat menüsü grubu, masaüstü kısayolu)
Type: filesandordirs; Name: "{autopf}\{#LegacyName}"
Type: filesandordirs; Name: "{autoprograms}\{#LegacyName}"
Type: files; Name: "{autodesktop}\{#LegacyName}.lnk"

[Files]
Source: "..\dist\OpenAIOPanel\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "task.ps1"; DestDir: "{app}"; Flags: ignoreversion

[Registry]
; eski anahtarı kaldır; panel dili "Otomatik"te kurulumda seçilen dili kullanır (tr / en)
Root: HKLM; Subkey: "Software\{#LegacyName}"; ValueType: none; Flags: deletekey
Root: HKLM; Subkey: "Software\{#AppName}"; ValueType: string; ValueName: "Language"; ValueData: "{language}"; Flags: uninsdeletekey

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"; Parameters: "--open"; IconFilename: "{app}\{#AppExe}"
Name: "{group}\{cm:UninstallProgram,{#AppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Parameters: "--open"; Tasks: desktopicon

[Run]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\task.ps1"" -Migrate"; Flags: runhidden waituntilterminated
Filename: "{tmp}\PawnIO_setup.exe"; Parameters: "-install"; StatusMsg: "{cm:InstallingPawnIO}"; Tasks: pawnio; Check: PawnIODownloaded; Flags: waituntilterminated
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\task.ps1"" -Install -Exe ""{app}\{#AppExe}"" {code:TTFlag}"; StatusMsg: "{cm:SettingUpTask}"; Tasks: autostart; Flags: runhidden waituntilterminated
; görev varsa onunla (yönetici yetkisiyle) başlat, yoksa doğrudan
Filename: "schtasks.exe"; Parameters: "/run /tn ""{#AppName}"""; Tasks: autostart; Flags: runhidden nowait
Filename: "{app}\{#AppExe}"; Tasks: not autostart; Flags: nowait
Filename: "{app}\{#AppExe}"; Parameters: "--open"; Description: "{cm:OpenPanel}"; Flags: postinstall nowait runasoriginaluser skipifsilent

[UninstallRun]
Filename: "taskkill.exe"; Parameters: "/F /IM {#AppExe}"; Flags: runhidden waituntilterminated; RunOnceId: "kill"
; zorla kapatıldı: fanları BIOS'a geri ver
Filename: "{app}\{#AppExe}"; Parameters: "--restore"; Flags: runhidden waituntilterminated; RunOnceId: "restore"
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\task.ps1"" -Uninstall"; Flags: runhidden waituntilterminated; RunOnceId: "task"

[Code]
var
  DownloadPage: TDownloadWizardPage;
  PawnIOOk: Boolean;

function PawnIOInstalled: Boolean;
begin
  Result := RegKeyExists(HKLM, 'SYSTEM\CurrentControlSet\Services\PawnIO');
end;

function TTTaskExists: Boolean;
begin
  Result := RegKeyExists(HKLM, 'SOFTWARE\Microsoft\Windows NT\CurrentVersion\Schedule\TaskCache\Tree\TT RGB PLUS');
end;

function PawnIODownloaded: Boolean;
begin
  Result := PawnIOOk and FileExists(ExpandConstant('{tmp}\PawnIO_setup.exe'));
end;

function TTFlag(Param: String): String;
begin
  if WizardIsTaskSelected('disablett') then Result := '-DisableTT' else Result := '';
end;

procedure InitializeWizard;
begin
  DownloadPage := CreateDownloadPage(SetupMessage(msgWizardPreparing), SetupMessage(msgPreparingDesc), nil);
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if (CurPageID = wpReady) and WizardIsTaskSelected('pawnio') then
  begin
    DownloadPage.Clear;
    DownloadPage.Add('{#PawnIOUrl}', 'PawnIO_setup.exe', '');
    DownloadPage.Show;
    try
      try
        DownloadPage.Download;
        PawnIOOk := True;
      except
        PawnIOOk := False;
        if not DownloadPage.AbortedByUser then
          SuppressibleMsgBox(CustomMessage('PawnIOFailed') + #13#10#13#10 + GetExceptionMessage, mbError, MB_OK, IDOK);
      end;
    finally
      DownloadPage.Hide;
    end;
  end;
end;

{ Çalışan kopyayı (yeni ya da eski adlı) kapat; zorla kapatıldığı için fanları BIOS'a geri ver }
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
  Legacy: String;
begin
  Result := '';
  Exec('taskkill.exe', '/F /IM {#AppExe}', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Exec('taskkill.exe', '/F /IM {#LegacyExe}', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Legacy := ExpandConstant('{autopf}\{#LegacyName}\{#LegacyExe}');
  if FileExists(ExpandConstant('{app}\{#AppExe}')) then
    Exec(ExpandConstant('{app}\{#AppExe}'), '--restore', '', SW_HIDE, ewWaitUntilTerminated, Code)
  else if FileExists(Legacy) then
    Exec(Legacy, '--restore', '', SW_HIDE, ewWaitUntilTerminated, Code);
end;
