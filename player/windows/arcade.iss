; AI Arcade: Windows installer (Inno Setup 6). Built by:  python player/build.py --target windows
; Installs for the current user only (no administrator), into %LOCALAPPDATA%\Programs\AI Arcade.
; The player's data and settings live in %APPDATA%\AI Arcade and are never touched by
; an update or by uninstalling, so they are kept.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef SourceDir
  #error Pass /DSourceDir=<assembled app folder>
#endif
#ifndef OutputDir
  #define OutputDir "dist"
#endif

[Setup]
AppId={{9220B315-30CF-4E5E-B35F-6423A2ED1139}
AppName=AI Arcade
AppVersion={#AppVersion}
AppVerName=AI Arcade {#AppVersion}
AppPublisher=AI Arcade project
DefaultDirName={localappdata}\Programs\AI Arcade
DefaultGroupName=AI Arcade
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
OutputBaseFilename=AI-Arcade-{#AppVersion}-windows-x64-setup
Compression=lzma2/fast
SolidCompression=yes
LZMANumBlockThreads=4
WizardStyle=modern
UninstallDisplayName=AI Arcade
UninstallDisplayIcon={app}\python\pythonw.exe
CloseApplications=yes
SetupLogging=yes

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[InstallDelete]
; An update replaces the program completely; the player's data folder is elsewhere.
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\envs"
Type: filesandordirs; Name: "{app}\code"
Type: filesandordirs; Name: "{app}\pages"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\AI Arcade"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\code\player\launcher.py"""; WorkingDir: "{app}"; Comment: "Play the AI Arcade"
Name: "{autodesktop}\AI Arcade"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\code\player\launcher.py"""; WorkingDir: "{app}"; Comment: "Play the AI Arcade"; Tasks: desktopicon

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\code\player\launcher.py"""; WorkingDir: "{app}"; Description: "Start the AI Arcade now"; Flags: postinstall nowait skipifsilent

[UninstallDelete]
; Byte-code caches made while playing. Your settings and players in %APPDATA%\AI Arcade stay.
Type: filesandordirs; Name: "{app}"

[Messages]
FinishedLabel=AI Arcade is installed. Open it from the Start menu. On the first start it asks for your OpenAI API key.
