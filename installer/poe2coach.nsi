; POE2 Coach installer (NSIS 3). Built by tools/make_release.py:
;   makensis -DVERSION=1.0.4 -DSRC=<staged folder> -DOUTFILE=<setup.exe> poe2coach.nsi
; Per-user install (no admin): %LOCALAPPDATA%\Programs\POE2Coach
; Silent update (used by the app): Setup.exe /S /UPDATE /D=<install folder>  -> restarts the app when done.
; User data (%LOCALAPPDATA%\POE2Coach: settings, guides, log) is never touched.

Unicode true
SetCompressor /SOLID lzma
RequestExecutionLevel user
ManifestDPIAware true

!include MUI2.nsh
!include FileFunc.nsh
!include LogicLib.nsh

!define APPKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\POE2Coach"

Name "POE2 코치 ${VERSION}"
OutFile "${OUTFILE}"
InstallDir "$LOCALAPPDATA\Programs\POE2Coach"
InstallDirRegKey HKCU "Software\POE2Coach" "InstallDir"
BrandingText "POE2 코치 ${VERSION}"
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "POE2 Coach"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "FileDescription" "POE2 Coach installer"
VIAddVersionKey "LegalCopyright" "personal use"

!define MUI_ICON "${SRC}\app\poe2coach\assets\poe2-coach.ico"
!define MUI_UNICON "${SRC}\app\poe2coach\assets\poe2-coach.ico"
!define MUI_ABORTWARNING
!define MUI_FINISHPAGE_RUN "$INSTDIR\POE2Coach.exe"
!define MUI_FINISHPAGE_RUN_TEXT "POE2 코치 바로 실행"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Korean"

Var UPDATE

Function .onInit
  StrCpy $UPDATE 0
  ${GetParameters} $R0
  ClearErrors
  ${GetOptions} $R0 "/UPDATE" $R1
  ${IfNot} ${Errors}
    StrCpy $UPDATE 1
  ${EndIf}
FunctionEnd

; The app closes itself before an update, but Windows may need a moment to let go of its files.
Function WaitForApp
  StrCpy $R2 0
  ${Do}
    ${IfNot} ${FileExists} "$INSTDIR\runtime\python312.dll"
      ${Break}
    ${EndIf}
    ClearErrors
    Delete "$INSTDIR\runtime\python312.dll"
    ${IfNot} ${Errors}
      ${Break}
    ${EndIf}
    IntOp $R2 $R2 + 1
    ${If} $R2 >= 40
      MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "POE2 코치가 아직 켜져 있어요. 창을 닫고 '다시 시도'를 눌러 주세요." /SD IDCANCEL IDRETRY retry
      Abort
      retry:
      StrCpy $R2 0
    ${EndIf}
    Sleep 500
  ${Loop}
FunctionEnd

Section "POE2 코치" SecMain
  SetShellVarContext current
  SetOutPath "$INSTDIR"
  Call WaitForApp
  ; replace program folders completely so removed files do not linger
  RMDir /r "$INSTDIR\app.new"
  RMDir /r "$INSTDIR\app.old"
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\runtime"
  RMDir /r "$INSTDIR\pob2"
  File /r "${SRC}\*.*"

  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "Software\POE2Coach" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU "${APPKEY}" "DisplayName" "POE2 코치"
  WriteRegStr HKCU "${APPKEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${APPKEY}" "Publisher" "POE2 Coach"
  WriteRegStr HKCU "${APPKEY}" "DisplayIcon" "$INSTDIR\POE2Coach.exe"
  WriteRegStr HKCU "${APPKEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${APPKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "${APPKEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  WriteRegDWORD HKCU "${APPKEY}" "NoModify" 1
  WriteRegDWORD HKCU "${APPKEY}" "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  WriteRegDWORD HKCU "${APPKEY}" "EstimatedSize" "$0"

  ${If} $UPDATE = 0
    CreateShortcut "$SMPROGRAMS\POE2 코치.lnk" "$INSTDIR\POE2Coach.exe"
    CreateShortcut "$DESKTOP\POE2 코치.lnk" "$INSTDIR\POE2Coach.exe"
  ${EndIf}
  ${If} $UPDATE = 1
    ExecShell "" "$INSTDIR\POE2Coach.exe"   ; ShellExecute honours 'always run as admin' (Exec would fail with 740)
  ${EndIf}
SectionEnd

Section "Uninstall"
  SetShellVarContext current
  Delete "$SMPROGRAMS\POE2 코치.lnk"
  Delete "$DESKTOP\POE2 코치.lnk"
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\app.new"
  RMDir /r "$INSTDIR\app.old"
  RMDir /r "$INSTDIR\runtime"
  RMDir /r "$INSTDIR\pob2"
  RMDir /r "$INSTDIR\LICENSES"
  Delete "$INSTDIR\POE2Coach.exe"
  Delete "$INSTDIR\debug_run.bat"
  Delete "$INSTDIR\base.json"
  Delete "$INSTDIR\사용법.txt"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "${APPKEY}"
  DeleteRegKey HKCU "Software\POE2Coach"
SectionEnd
