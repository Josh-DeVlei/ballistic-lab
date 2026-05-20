; Inno Setup script for Ballistic Lab
; Requires PyInstaller output in ..\dist\BallisticLab\

#define AppName      "Ballistic Lab"
#define AppVersion   "1.2"
#define AppPublisher "Ballistic Lab"
#define AppExeName   "BallisticLab.exe"
#define SourceDir    "..\dist\BallisticLab"

[Setup]
AppId={{A1B2C3D4-E5F6-7890-ABCD-EF1234567890}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
OutputDir=Output
OutputBaseFilename=BallisticLab_Setup
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
; Require no admin rights — installs to %AppData% if no admin
PrivilegesRequiredOverridesAllowed=dialog
UninstallDisplayIcon={app}\{#AppExeName}
SetupIconFile=                    ; add path to .ico here if you have one

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional icons:"; Flags: unchecked

[Files]
; Copy entire PyInstaller output folder
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
; Start Menu shortcut
Name: "{group}\{#AppName}";       Filename: "{app}\{#AppExeName}"; Comment: "Open Ballistic Lab in your browser"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
; Optional desktop shortcut
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Run]
; Offer to launch after install
Filename: "{app}\{#AppExeName}"; Description: "Launch {#AppName} now"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Clean up any leftover files on uninstall
Type: filesandordirs; Name: "{app}"
