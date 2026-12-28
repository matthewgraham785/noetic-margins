#define AppName "Noetic Margins"
#define SourceDir "..\dist\ComplianceCandidate\Noetic Margins"
#define QtDir SourceDir + "\_internal\PySide6"
#if FileExists(QtDir + "\Qt6VirtualKeyboard.dll") || FileExists(QtDir + "\plugins\platforminputcontexts\qtvirtualkeyboardplugin.dll")
  #error Unexpected Qt Virtual Keyboard files in candidate
#endif

[Setup]
; Keep this ID stable across upgrades.
AppId={{B47D376B-71E7-48F0-AC46-0D1300E158CF}
AppName={#AppName}
AppVersion=2.0 Preview 2
AppPublisher=MG Design
VersionInfoVersion=2.0.0.2
VersionInfoProductTextVersion=2.0.0-preview.2
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
DefaultDirName={localappdata}\Programs\{#AppName}
DisableDirPage=yes
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\{#AppName}.exe
SetupIconFile=..\assets\icons\noetic-margins.ico
OutputDir=..\dist\compliance-installer
OutputBaseFilename=Noetic-Margins-2.0-Preview-2-Compliance-Setup-x64
InfoBeforeFile=..\THIRD_PARTY_NOTICES.md
WizardStyle=modern
Compression=lzma2
SolidCompression=yes

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; Flags: unchecked

[InstallDelete]
#include "obsolete-runtime.iss"
; Remove only obsolete program files left by earlier preview installers.
Type: files; Name: "{app}\_internal\PySide6\plugins\platforminputcontexts\qtvirtualkeyboardplugin.dll"
Type: files; Name: "{app}\_internal\PySide6\Qt6VirtualKeyboard.dll"
Type: files; Name: "{app}\_internal\PySide6\Qt6Quick.dll"
Type: files; Name: "{app}\_internal\PySide6\Qt6Qml.dll"
Type: files; Name: "{app}\_internal\PySide6\Qt6QmlMeta.dll"
Type: files; Name: "{app}\_internal\PySide6\Qt6QmlModels.dll"
Type: files; Name: "{app}\_internal\PySide6\Qt6QmlWorkerScript.dll"
Type: files; Name: "{app}\_internal\PySide6\Qt6OpenGL.dll"

[Files]
Source: "{#SourceDir}\{#AppName}.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#SourceDir}\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\{#AppName}"; Filename: "{app}\{#AppName}.exe"
Name: "{userdesktop}\{#AppName}"; Filename: "{app}\{#AppName}.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppName}.exe"; Description: "Launch {#AppName}"; Flags: nowait postinstall skipifsilent

[Code]
function InitializeSetup(): Boolean;
var
  Key: String;
  Installed, Major, Minor, Build: Cardinal;
begin
  Key := 'SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64';
  Result := RegQueryDWordValue(HKLM64, Key, 'Installed', Installed) and
    (Installed = 1) and RegQueryDWordValue(HKLM64, Key, 'Major', Major) and
    RegQueryDWordValue(HKLM64, Key, 'Minor', Minor) and
    RegQueryDWordValue(HKLM64, Key, 'Bld', Build) and
    ((Major > 14) or ((Major = 14) and
      ((Minor > 44) or ((Minor = 44) and (Build >= 35211)))));
  if not Result then
    SuppressibleMsgBox('Install or repair the Microsoft Visual C++ v14 x64 Redistributable (14.44.35211 or newer), then rerun Setup:' +
      ' https://aka.ms/vc14/vc_redist.x64.exe', mbError, MB_OK, IDOK);
end;
