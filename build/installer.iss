; Inno Setup script for Chess Review. Built by build.bat: ISCC /DVersion=x.y.z build\installer.iss
#ifndef Version
  #define Version "0.0.0"
#endif

[Setup]
AppId={{6E0C5B7A-3C1F-4E8B-9C2D-7A41F2B8C0D5}
AppName=Chess Review
AppVersion={#Version}
AppVerName=Chess Review {#Version}
AppPublisher=Chess Review
VersionInfoVersion={#Version}
; Per-user install: no administrator rights needed, and the app can keep its data next to itself.
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\Chess Review
DisableDirPage=no
DisableProgramGroupPage=yes
UsePreviousAppDir=yes
OutputDir=Output
OutputBaseFilename=ChessReview-Setup-{#Version}
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\ChessReview.exe
UninstallDisplayName=Chess Review
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile=..\LICENSE

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Shortcuts:"

[InstallDelete]
; Updates: remove the previous version's program files first (your data is not touched).
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\ChessReview\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Chess Review"; Filename: "{app}\ChessReview.exe"
Name: "{autodesktop}\Chess Review"; Filename: "{app}\ChessReview.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\ChessReview.exe"; Description: "Open Chess Review now"; Flags: nowait postinstall skipifsilent

[Code]
// The app window uses Microsoft Edge WebView2, which current Windows 10/11 already have.
function HasWebView2(): Boolean;
var
  v: String;
begin
  Result :=
    (RegQueryStringValue(HKLM, 'SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', v) and (v <> '') and (v <> '0.0.0.0')) or
    (RegQueryStringValue(HKLM, 'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', v) and (v <> '') and (v <> '0.0.0.0')) or
    (RegQueryStringValue(HKCU, 'Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', v) and (v <> '') and (v <> '0.0.0.0'));
end;

function InitializeSetup(): Boolean;
var
  ErrorCode: Integer;
begin
  Result := True;
  if not HasWebView2() then
  begin
    if MsgBox('Chess Review needs Microsoft Edge WebView2, a free Windows component that seems to be missing.' + #13#10#13#10 +
              'Open Microsoft''s download page now? (Install it, then run this setup again.)',
              mbConfirmation, MB_YESNO) = IDYES then
      ShellExec('open', 'https://developer.microsoft.com/microsoft-edge/webview2/', '', '', SW_SHOWNORMAL, ewNoWait, ErrorCode);
    Result := False;
  end;
end;

// Uninstalling removes the program. Your games and analysis stay unless you choose to delete them.
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    // Only in a real Chess Review folder: its settings file and analysis folder must both be there.
    if FileExists(ExpandConstant('{app}\config.json')) and DirExists(ExpandConstant('{app}\data\analysis')) then
      // A silent uninstall (e.g. by an update) answers No: data is never deleted without asking.
      if SuppressibleMsgBox('Also delete your downloaded games, analysis and settings?' + #13#10 +
                '(Choose No to keep them for a later reinstall.)', mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then
      begin
        DelTree(ExpandConstant('{app}\data'), True, True, True);
        DelTree(ExpandConstant('{app}\reports'), True, True, True);
        if FileExists(ExpandConstant('{app}\engine\stockfish.exe')) then
          DelTree(ExpandConstant('{app}\engine'), True, True, True);
        DeleteFile(ExpandConstant('{app}\config.json'));
        RemoveDir(ExpandConstant('{app}'));
      end;
end;
