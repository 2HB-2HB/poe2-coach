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
ShowInstDetails nevershow
ShowUninstDetails nevershow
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
; dark like the app: side picture on the welcome / finish pages, small header picture, dark header band
!define MUI_WELCOMEFINISHPAGE_BITMAP "${__FILEDIR__}\welcome.bmp"
!define MUI_UNWELCOMEFINISHPAGE_BITMAP "${__FILEDIR__}\welcome.bmp"
!define MUI_HEADERIMAGE
!define MUI_HEADERIMAGE_RIGHT
!define MUI_HEADERIMAGE_BITMAP "${__FILEDIR__}\header.bmp"
!define MUI_BGCOLOR 141820
!define MUI_TEXTCOLOR E8D7A8
!define MUI_INSTFILESPAGE_COLORS "E8D7A8 141820"
!define MUI_INSTFILESPAGE_PROGRESSBAR smooth
!define MUI_WELCOMEPAGE_TITLE "POE2 코치 ${VERSION}"
!define MUI_WELCOMEPAGE_TEXT "게임 화면 옆에서 빌드·제작·시세·패시브 길을 알려 주는 개인용 도우미예요.$\r$\n$\r$\n설정·가이드·저장한 목표는 설치해도 그대로 남아요.$\r$\n$\r$\n'다음'을 누르면 설치를 시작해요."
!define MUI_FINISHPAGE_TITLE "설치가 끝났어요"
!define MUI_FINISHPAGE_TEXT "POE2 코치 ${VERSION}을(를) 설치했어요."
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
  DetailPrint "파일 복사 중..."
  SetDetailsPrint none                  ; no "Size: ... Files: ..." lines, just the bar
  File /r "${SRC}\*.*"
  SetDetailsPrint both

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
