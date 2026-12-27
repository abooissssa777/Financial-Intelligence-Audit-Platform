; Inno Setup recipe: iscc /DVersion=1.0.0 desktop\installer.iss
#define English "Financial Intelligence & Audit Platform"

[Setup]
AppId={{6E0C6B0B-6A0E-4B57-9C0A-4B8C0E7E5D11}
AppName={cm:Program}
AppVersion={#Version}
AppVerName={cm:Program} {#Version}
UninstallDisplayName={cm:Program}
; Program Files keeps the path plain ASCII, which PostgreSQL needs
DefaultDirName={autopf}\FinPlatform
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
CloseApplications=yes
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\FinPlatform.exe
OutputDir=..\output
OutputBaseFilename=FinPlatform-Setup-{#Version}
VersionInfoVersion={#Version}
ShowLanguageDialog=auto

[Languages]
Name: "ar"; MessagesFile: "compiler:Languages\Arabic.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
ar.Program=منصة الذكاء المالي والتدقيق
en.Program={#English}
ar.Desktop=أيقونة على سطح المكتب
en.Desktop=Desktop icon
ar.Open=فتح البرنامج الآن
en.Open=Open the program now
ar.Webview=جارٍ تجهيز مكون العرض من مايكروسوفت…
en.Webview=Preparing Microsoft's display component…
ar.CloseFirst=البرنامج مفتوح. أغلقه ثم اضغط موافق.
en.CloseFirst=The program is open. Close it, then press OK.

[Tasks]
Name: "desktop"; Description: "{cm:Desktop}"

[InstallDelete]
; An update must not leave old modules behind. The books are elsewhere and are never touched.
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\pgsql"

[Files]
Source: "..\dist\FinPlatform\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "..\build\MicrosoftEdgeWebview2Setup.exe"; Flags: dontcopy

[Icons]
Name: "{autoprograms}\{cm:Program}"; Filename: "{app}\FinPlatform.exe"
Name: "{autodesktop}\{cm:Program}"; Filename: "{app}\FinPlatform.exe"; Tasks: desktop

[Run]
Filename: "{app}\FinPlatform.exe"; Description: "{cm:Open}"; Flags: postinstall nowait skipifsilent runasoriginaluser

[Code]
function OpenEvent(Access: LongWord; Inherit: LongBool; Name: String): THandle; external 'OpenEventW@kernel32.dll stdcall';
function SetEvent(Event: THandle): LongBool; external 'SetEvent@kernel32.dll stdcall';
function CloseHandle(Handle: THandle): LongBool; external 'CloseHandle@kernel32.dll stdcall';

{ The program has no window to close, so it is asked to end itself. Versions before 1.8 had one, and the person closes it }
function Closed: Boolean;
var Event: THandle; I: Integer;
begin
  Result := not CheckForMutexes('FinPlatformDesktop');
  while not Result do begin
    Event := OpenEvent(2, False, 'FinPlatformDesktopQuit');
    if Event <> 0 then begin
      SetEvent(Event);
      CloseHandle(Event);
      for I := 1 to 240 do begin
        if not CheckForMutexes('FinPlatformDesktop') then Break;
        Sleep(250);
      end;
    end;
    Result := not CheckForMutexes('FinPlatformDesktop');
    if not Result and (SuppressibleMsgBox(CustomMessage('CloseFirst'), mbError, MB_OKCANCEL, IDCANCEL) = IDCANCEL) then Break;
  end;
end;

function InitializeSetup: Boolean;
begin
  Result := Closed;
end;

function InitializeUninstall: Boolean;
begin
  Result := Closed;
end;

const Webview = 'Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';

function HasWebview: Boolean;
var V: String;
begin
  Result := (RegQueryStringValue(HKLM, 'SOFTWARE\WOW6432Node\' + Webview, 'pv', V)
    or RegQueryStringValue(HKCU, 'Software\' + Webview, 'pv', V)) and (V <> '') and (V <> '0.0.0.0');
end;

procedure CurStepChanged(Step: TSetupStep);
var Code: Integer;
begin
  { Windows 11 and current Windows 10 have it already; this needs the internet only when it is missing }
  if (Step = ssPostInstall) and not HasWebview then begin
    WizardForm.StatusLabel.Caption := CustomMessage('Webview');
    ExtractTemporaryFile('MicrosoftEdgeWebview2Setup.exe');
    Exec(ExpandConstant('{tmp}\MicrosoftEdgeWebview2Setup.exe'), '/silent /install', '', SW_HIDE, ewWaitUntilTerminated, Code);
  end;
end;
