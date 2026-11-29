; Inno Setup script. Installs for the current user only, so no admin prompt.
; Built by GitHub Actions:  iscc /DMyAppVersion=0.1.0 packaging\installer.iss
#ifndef MyAppVersion
  #define MyAppVersion "0.0.0"
#endif

[Setup]
AppId={{3E974151-F526-46AD-A62C-13A030AA61F0}
AppName=Studio Manager
AppVersion={#MyAppVersion}
AppPublisher=Nigel's studio
DefaultDirName={localappdata}\Programs\Studio Manager
DefaultGroupName=Studio Manager
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist-installer
OutputBaseFilename=StudioManager-Setup-{#MyAppVersion}
SetupIconFile=..\sm\data\icon.ico
UninstallDisplayIcon={app}\StudioManager.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\dist\StudioManager\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\Studio Manager"; Filename: "{app}\StudioManager.exe"
Name: "{userdesktop}\Studio Manager"; Filename: "{app}\StudioManager.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\StudioManager.exe"; Description: "Start Studio Manager"; Flags: nowait postinstall skipifsilent
; a silent install is an update from inside the app (sm/updater.py): start the new version again
Filename: "{app}\StudioManager.exe"; Flags: nowait; Check: WizardSilent
