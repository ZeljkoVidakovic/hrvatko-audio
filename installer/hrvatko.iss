; Inno Setup 6 script for Hrvatko MP3 Downloader.
; Per-user install, no admin/UAC prompt. Stable AppId so upgrades stay in place.

#ifndef MyAppVersion
  #define MyAppVersion "0.3.6"
#endif

#define MyAppName "Hrvatko MP3 Downloader"
#define MyAppPublisher "Zeljko Vidakovic"
#define MyAppURL "https://hrvatko.com"
#define MyAppExeName "HrvatkoMP3Downloader.exe"

[Setup]
; Stable identifier: future installer runs upgrade this same Installed Apps entry.
AppId={{8F3C2A91-6B47-4E1D-9C58-2A7F0D4B91E6}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL=https://github.com/ZeljkoVidakovic/hrvatko-audio/releases
DefaultDirName={localappdata}\HrvatkoDownloader
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=HrvatkoMP3Downloader-Setup
SetupIconFile=..\hrvatko\assets\app.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=yes
UsePreviousAppDir=yes
DirExistsWarning=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
AllowNoIcons=yes
VersionInfoVersion={#MyAppVersion}
VersionInfoCompany={#MyAppPublisher}
VersionInfoProductName={#MyAppName}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\hrvatko\assets\app.ico"; DestDir: "{app}"; DestName: "app.ico"; Flags: ignoreversion
Source: "installed.marker"; DestDir: "{app}"; DestName: ".installed"; Flags: ignoreversion
; The managed tools folder (yt-dlp, ffmpeg, ffprobe) is never listed here, so upgrades leave it untouched.

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\app.ico"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"; IconFilename: "{app}\app.ico"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon; IconFilename: "{app}\app.ico"

[Run]
; Interactive install: offer to launch after the wizard finishes.
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
; Silent in-place update: always relaunch the installed app.
Filename: "{app}\{#MyAppExeName}"; Flags: nowait skipifnotsilent

[UninstallDelete]
Type: files; Name: "{app}\.installed"
Type: files; Name: "{app}\app.ico"
Type: dirifempty; Name: "{app}"

[Code]
function UninstallSilentMode: Boolean;
begin
  Result := UninstallSilent;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  BinDir: String;
  SettingsDir: String;
begin
  // Ask only for a real uninstall. Silent runs (including upgrades) skip the prompt
  // and never delete the managed bin folder or saved settings.
  if CurUninstallStep = usUninstall then
  begin
    if UninstallSilentMode then
      Exit;
    if MsgBox('Also remove downloaded tools (yt-dlp and FFmpeg) and app settings?' + #13#10 + #13#10 +
              'Choose Yes to delete them. Choose No to keep them for a later reinstall.',
              mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
    begin
      BinDir := ExpandConstant('{app}\bin');
      SettingsDir := ExpandConstant('{userappdata}\HrvatkoMP3Downloader');
      if DirExists(BinDir) then
        DelTree(BinDir, True, True, True);
      if DirExists(SettingsDir) then
        DelTree(SettingsDir, True, True, True);
    end;
  end;
end;
