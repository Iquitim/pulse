; Instalador do Pulse para Windows — Inno Setup (SPEC-12).
; Uso (no runner Windows do CI ou com o Inno Setup instalado):
;   iscc packaging\windows\pulse.iss /DAppVersion=1.1.1
; Saída: Pulse-Setup-<versão>.exe — instala em %ProgramFiles%\Pulse,
; atalho no menu Iniciar e na área de trabalho, desinstalador.
; O desinstalador NÃO remove os dados do usuário (%APPDATA%\Pulse):
; pergunta antes (SPEC-12, item 4).

#define AppName "Pulse"
#ifndef AppVersion
  #define AppVersion "1.1.1"
#endif

[Setup]
AppId={{A1B2C3D4-1111-4000-8000-000000000001}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Pulse Open Source
AppPublisherURL=https://github.com/Iquitim/pulse
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
OutputDir=..\..
OutputBaseFilename=Pulse-Setup-{#AppVersion}
Compression=lzma
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
UninstallDisplayIcon={app}\Pulse.exe

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\..\dist\Pulse\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\Pulse.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\Pulse.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Pulse.exe"; Description: "{cm:LaunchProgram,{#StringChange(AppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent runasoriginaluser

[UninstallDelete]
; Os dados do usuário ficam fora do pacote e NÃO são apagados
; automaticamente. A pergunta é feita pelo assistente de desinstalação
; (ver [Code] abaixo) — aqui só registramos a intenção.
Type: filesandordirs; Name: "{userappdata}\Pulse"; Check: DeleteUserData
Type: filesandordirs; Name: "{app}\data"; Check: DeletePortableData

[Code]
var
  DeleteUserDataFlag: Boolean;
  DeletePortableDataFlag: Boolean;

function DeleteUserData(): Boolean;
begin
  Result := DeleteUserDataFlag;
end;

function DeletePortableData(): Boolean;
begin
  Result := DeletePortableDataFlag;
end;

function InitializeUninstall(): Boolean;
begin
  Result := True;
  if MsgBox('Excluir também os dados do Pulse (banco de dados, uploads e configurações em %APPDATA%\Pulse)?' + #13#10 + 'Escolha NÃO para manter seus dados ao reinstalar depois.',
    mbConfirmation, MB_YESNO) = IDYES then
    DeleteUserDataFlag := True;
  if DirExists(ExpandConstant('{app}\data')) then
    if MsgBox('Excluir também a pasta de dados portátil (data\) ao lado do app?',
      mbConfirmation, MB_YESNO) = IDYES then
      DeletePortableDataFlag := True;
end;
