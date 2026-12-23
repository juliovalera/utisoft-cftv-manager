Unicode true
RequestExecutionLevel user
!include "MUI2.nsh"
!include "x64.nsh"
!include "LogicLib.nsh"
!include "Sections.nsh"
!include "WordFunc.nsh"
!define PRODUCT "Utisoft CFTV Manager"
!define UNKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\UtisoftCFTVManager"
!define STARTKEY "Software\Microsoft\Windows\CurrentVersion\Run"
!define PY "$INSTDIR\runtime\pythonw.exe"
!define ICO "$INSTDIR\app\static\utisoft.ico"
Name "${PRODUCT}"
OutFile "${OUTFILE}"
InstallDir "$LOCALAPPDATA\Programs\Utisoft CFTV Manager"
SetCompressor /FINAL zlib
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "${PRODUCT}"
VIAddVersionKey "FileDescription" "Instalador do Utisoft CFTV Manager"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" "Júlio César Valera"
!define MUI_ICON "${PAYLOAD}/app/static/utisoft.ico"
!define MUI_UNICON "${PAYLOAD}/app/static/utisoft.ico"
!define MUI_WELCOMEPAGE_TITLE "Instalar o Utisoft CFTV Manager"
!define MUI_WELCOMEPAGE_TEXT "O assistente instalará o programa para a sua conta e criará atalhos na Área de Trabalho e no menu Iniciar.$\r$\n$\r$\nMantenha a internet conectada para obter o FFmpeg. Antes de atualizar, conclua os downloads e feche o painel anterior."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "${PY}"
!define MUI_FINISHPAGE_RUN_PARAMETERS "-m app.windows abrir"
!define MUI_FINISHPAGE_RUN_TEXT "Abrir o monitor agora"
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "PortugueseBR"

!macro StopServer
  IfFileExists "${PY}" 0 stopped
  nsExec::ExecToLog '"$INSTDIR\runtime\python.exe" -m app.windows parar'
  Pop $0
  StrCmp $0 0 stopped
  MessageBox MB_ICONSTOP "Não foi possível encerrar o servidor anterior. Saia da conta do Windows e tente novamente." /SD IDOK
  Abort
  stopped:
!macroend

Section "Programa, Área de Trabalho e menu Iniciar" Core
  SectionIn RO
  SetShellVarContext current
  SetOutPath "$INSTDIR"
  !insertmacro StopServer
  File /r "${PAYLOAD}/*"
  DetailPrint "Preparando o FFmpeg e verificando o servidor local..."
  nsExec::ExecToLog /TIMEOUT=180000 '"$INSTDIR\runtime\python.exe" -m app.windows preparar'
  Pop $0
  ${If} $0 != 0
    MessageBox MB_ICONSTOP "Falha ao preparar o programa. Confira a internet e o acesso a files.pythonhosted.org. Execute o instalador novamente." /SD IDOK
    SetErrorLevel 2
    Abort
  ${EndIf}
  SetOutPath "$INSTDIR"
  ClearErrors
  CreateShortcut "$DESKTOP\${PRODUCT}.lnk" "${PY}" "-m app.windows abrir" "${ICO}" 0
  CreateShortcut "$SMPROGRAMS\${PRODUCT}.lnk" "${PY}" "-m app.windows abrir" "${ICO}" 0
  IfErrors 0 linksOK
  MessageBox MB_ICONSTOP "Não foi possível criar os atalhos. Confira as permissões da Área de Trabalho e do menu Iniciar." /SD IDOK
  SetErrorLevel 3
  Abort
  linksOK:
  WriteUninstaller "$INSTDIR\Desinstalar.exe"
  WriteRegStr HKCU "${UNKEY}" "DisplayName" "${PRODUCT}"
  WriteRegStr HKCU "${UNKEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNKEY}" "Publisher" "Júlio César Valera"
  WriteRegStr HKCU "${UNKEY}" "DisplayIcon" "${ICO}"
  WriteRegStr HKCU "${UNKEY}" "UninstallString" '"$INSTDIR\Desinstalar.exe"'
  WriteRegStr HKCU "${UNKEY}" "InstallLocation" "$INSTDIR"
  WriteRegDWORD HKCU "${UNKEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNKEY}" "NoRepair" 1
SectionEnd

Section /o "Iniciar o servidor ao entrar no Windows" Auto
  WriteRegStr HKCU "${STARTKEY}" "${PRODUCT}" '"${PY}" -m app.windows servidor'
SectionEnd

Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "É necessário Windows de 64 bits."
    Abort
  ${EndIf}
  ReadRegStr $0 HKCU "${UNKEY}" "DisplayVersion"
  ${If} $0 != ""
  ${AndIf} ${FileExists} "${PY}"
    ${VersionCompare} "$0" "${VERSION}" $1
    ${If} $1 == 1
      MessageBox MB_ICONSTOP "A versão instalada ($0) é mais recente. Instalação cancelada." /SD IDOK
      Abort
    ${ElseIf} $1 == 0
      StrCpy $2 "Reinstalar a versão ${VERSION}?"
    ${Else}
      StrCpy $2 "Atualizar da versão $0 para ${VERSION}?"
    ${EndIf}
    MessageBox MB_YESNO|MB_ICONQUESTION "$2$\r$\nSua configuração será preservada. Conclua os downloads e feche o painel antes de continuar." /SD IDYES IDYES confirmed
    Abort
    confirmed:
  ${EndIf}
  ReadRegStr $0 HKCU "${STARTKEY}" "${PRODUCT}"
  ${If} $0 == '"${PY}" -m app.windows servidor'
    !insertmacro SelectSection ${Auto}
  ${EndIf}
FunctionEnd

Section -Finish
  ${IfNot} ${SectionIsSelected} ${Auto}
    ReadRegStr $0 HKCU "${STARTKEY}" "${PRODUCT}"
    ${If} $0 == '"${PY}" -m app.windows servidor'
      DeleteRegValue HKCU "${STARTKEY}" "${PRODUCT}"
    ${EndIf}
  ${EndIf}
SectionEnd

!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
!insertmacro MUI_DESCRIPTION_TEXT ${Core} "Inclui o Python e prepara o FFmpeg. O ícone inicia o servidor e abre o monitor no navegador padrão."
!insertmacro MUI_DESCRIPTION_TEXT ${Auto} "Opcional. O ícone funciona mesmo com esta opção desmarcada."
!insertmacro MUI_FUNCTION_DESCRIPTION_END

Section "Uninstall"
  SetShellVarContext current
  !insertmacro StopServer
  ReadRegStr $0 HKCU "${STARTKEY}" "${PRODUCT}"
  ${If} $0 == '"${PY}" -m app.windows servidor'
    DeleteRegValue HKCU "${STARTKEY}" "${PRODUCT}"
  ${EndIf}
  DeleteRegKey HKCU "${UNKEY}"
  Delete "$DESKTOP\${PRODUCT}.lnk"
  Delete "$SMPROGRAMS\${PRODUCT}.lnk"
  !include "${UNFILES}"
  Delete "$INSTDIR\runtime\ffmpeg.exe"
  RMDir "$INSTDIR\runtime"
  Delete "$INSTDIR\Desinstalar.exe"
  RMDir "$INSTDIR"
SectionEnd
