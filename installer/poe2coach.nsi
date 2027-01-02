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
!define MUI_FINISHPAGE_TEXT "POE2 코치 ${VERSION}이(가) 준비됐어요. 아래를 체크한 채로 마침을 누르면 바로 켜져요."
!define MUI_FINISHPAGE_RUN "$INSTDIR\POE2Coach.exe"
!define MUI_FINISHPAGE_RUN_TEXT "POE2 코치 바로 실행"

!define MUI_PAGE_CUSTOMFUNCTION_SHOW WelcomeShow
!insertmacro MUI_PAGE_WELCOME
!define MUI_PAGE_CUSTOMFUNCTION_PRE DirPre
!insertmacro MUI_PAGE_DIRECTORY
!define MUI_PAGE_CUSTOMFUNCTION_SHOW FilesShow
!insertmacro MUI_PAGE_INSTFILES
!define MUI_PAGE_CUSTOMFUNCTION_SHOW FinishShow
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Korean"

Var UPDATE
Var EXISTING      ; 1 = the coach is already installed here: this run is an update (same folder, no folder page)

; New install and update read differently (review 2026-12-18); the wizard has no extra steps.
Function WelcomeShow
  ${If} $EXISTING = 1
    SendMessage $mui.WelcomePage.Title ${WM_SETTEXT} 0 "STR:POE2 코치 ${VERSION}(으)로 업데이트"
    SendMessage $mui.WelcomePage.Text ${WM_SETTEXT} 0 "STR:이미 설치된 코치를 같은 폴더에서 새 버전으로 바꿔요.$\r$\n$\r$\n설정·가이드·저장한 목표·로그는 다른 폴더(%LOCALAPPDATA%\POE2Coach)에 있어서 그대로 남아요.$\r$\n$\r$\n코치가 켜져 있으면 먼저 꺼 주세요. '다음'을 누르면 시작해요."
  ${EndIf}
FunctionEnd

Function DirPre
  ${If} $EXISTING = 1
    Abort                                  ; update: keep the folder it is in
  ${EndIf}
FunctionEnd

Function FilesShow
  ${If} $EXISTING = 1
    !insertmacro MUI_HEADER_TEXT "업데이트 중" "POE2 코치를 ${VERSION}(으)로 바꾸는 중이에요."
  ${Else}
    !insertmacro MUI_HEADER_TEXT "설치 중" "POE2 코치 ${VERSION}을(를) 설치하는 중이에요."
  ${EndIf}
FunctionEnd

Function FinishShow
  ; the themed check box ignores text colours (black text on the dark page): drop its theme, then colour it
  System::Call 'UxTheme::SetWindowTheme(p $mui.FinishPage.Run, w " ", w " ")'
  SetCtlColors $mui.FinishPage.Run E8D7A8 141820
  ${If} $EXISTING = 1
    SendMessage $mui.FinishPage.Title ${WM_SETTEXT} 0 "STR:업데이트가 끝났어요"
  ${EndIf}
FunctionEnd

Function .onInit
  StrCpy $UPDATE 0
  StrCpy $EXISTING 0
  ReadRegStr $R3 HKCU "Software\POE2Coach" "InstallDir"
  ${If} $R3 != ""
  ${AndIf} ${FileExists} "$R3\POE2Coach.exe"
    StrCpy $EXISTING 1
  ${EndIf}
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

; Keep the engine being replaced as pob2.prev (설정 → 정보 → "이전 엔진으로" = the way back). Copied, not moved, and
; before WaitForApp removes anything: if the copy fails the update stops with the old install untouched, the old
; pob2.prev kept, and the old coach started again (review 2e87e50).
;; one completeness check for every engine folder the installer keeps, restores, drops or promotes (review 16037d8:
;; a folder with only HeadlessWrapper.lua is not a way back): the same files and folder Engine.check needs on Windows,
;; pob.ENGINE_FILES + ENGINE_DIRS + WINDOWS_FILES (review f17a2ac: two marker files are not a usable engine).
;; Push <folder>, Call IsWholeEngine, Pop $R8 -> "1" whole / "0" not
Function IsWholeEngine
  Exch $R7
  ${If} ${FileExists} "$R7\src\HeadlessWrapper.lua"
  ${AndIf} ${FileExists} "$R7\src\Launch.lua"
  ${AndIf} ${FileExists} "$R7\src\Modules\Main.lua"
  ${AndIf} ${FileExists} "$R7\src\Modules\CalcOffence.lua"
  ${AndIf} ${FileExists} "$R7\runtime\lua\dkjson.lua"
  ${AndIf} ${FileExists} "$R7\src\TreeData\1_0\*.*"
  ${AndIf} ${FileExists} "$R7\runtime\lua51.dll"
    StrCpy $R7 "1"
  ${Else}
    StrCpy $R7 "0"
  ${EndIf}
  Exch $R7
FunctionEnd

Function KeepPrevEngine
  Push "$INSTDIR\pob2"
  Call IsWholeEngine
  Pop $R8
  ${If} $R8 != "1"
    Return
  ${EndIf}
  RMDir /r "$INSTDIR\pob2.prev.new"
  ClearErrors
  CreateDirectory "$INSTDIR\pob2.prev.new"
  CopyFiles /SILENT "$INSTDIR\pob2\*.*" "$INSTDIR\pob2.prev.new"
  StrCpy $R6 "0"
  ${IfNot} ${Errors}
    Push "$INSTDIR\pob2.prev.new"
    Call IsWholeEngine
    Pop $R6
  ${EndIf}
  ${If} $R6 != "1"
    RMDir /r "$INSTDIR\pob2.prev.new"
    Goto keep_failed
  ${EndIf}
  ; promote the copy without ever deleting the old backup first: old pob2.prev -> pob2.prev.old (a rename, so it
  ; stays whole), pob2.prev.new -> pob2.prev, and only then drop .old. Any failed step puts the old one back and
  ; stops; the current pob2 is still whole, nothing of the install is removed yet (reviews dbe5903, d7d2aba)
  ; an earlier run stopped half way (restore failed, or the process was killed): a good .old with no good
  ; pob2.prev is the only backup left, so put it back first and never delete it (review 2785fdf)
  Push "$INSTDIR\pob2.prev.old"
  Call IsWholeEngine
  Pop $R6
  Push "$INSTDIR\pob2.prev"
  Call IsWholeEngine
  Pop $R5
  ${If} $R6 == "1"
  ${AndIf} $R5 != "1"
    RMDir /r "$INSTDIR\pob2.prev"
    ClearErrors
    Rename "$INSTDIR\pob2.prev.old" "$INSTDIR\pob2.prev"
    StrCpy $R5 "0"
    ${IfNot} ${Errors}
      Push "$INSTDIR\pob2.prev"
      Call IsWholeEngine
      Pop $R5
    ${EndIf}
    ${If} $R5 != "1"
      RMDir /r "$INSTDIR\pob2.prev.new"
      Goto keep_failed
    ${EndIf}
  ${EndIf}
  ; from here a .old is only a leftover next to a good pob2.prev (or not a whole engine): safe to drop
  RMDir /r "$INSTDIR\pob2.prev.old"
  ${If} ${FileExists} "$INSTDIR\pob2.prev.old\*.*"
    RMDir /r "$INSTDIR\pob2.prev.new"
    Goto keep_failed
  ${EndIf}
  ${If} ${FileExists} "$INSTDIR\pob2.prev\*.*"
    ClearErrors
    Rename "$INSTDIR\pob2.prev" "$INSTDIR\pob2.prev.old"
    ${If} ${Errors}
    ${OrIf} ${FileExists} "$INSTDIR\pob2.prev\*.*"
      RMDir /r "$INSTDIR\pob2.prev.new"
      Goto keep_failed
    ${EndIf}
  ${EndIf}
  ClearErrors
  Rename "$INSTDIR\pob2.prev.new" "$INSTDIR\pob2.prev"
  StrCpy $R5 "0"
  ${IfNot} ${Errors}
    Push "$INSTDIR\pob2.prev"
    Call IsWholeEngine
    Pop $R5
  ${EndIf}
  ${If} $R5 != "1"
    RMDir /r "$INSTDIR\pob2.prev.new"
    ${If} ${FileExists} "$INSTDIR\pob2.prev.old\*.*"
      Rename "$INSTDIR\pob2.prev.old" "$INSTDIR\pob2.prev"
    ${EndIf}
    Goto keep_failed
  ${EndIf}
  RMDir /r "$INSTDIR\pob2.prev.old"
  Return
  keep_failed:
    ${If} $UPDATE = 1
      ExecShell "" "$INSTDIR\POE2Coach.exe"
    ${EndIf}
    MessageBox MB_OK|MB_ICONEXCLAMATION "이전 계산 엔진을 보관하지 못해서 업데이트를 멈췄어요. 디스크 공간이나 잠긴 파일을 확인하고 다시 시도해 주세요. 지금 코치는 그대로예요." /SD IDOK
    Abort
FunctionEnd

Section "POE2 코치" SecMain
  SetShellVarContext current
  SetOutPath "$INSTDIR"
  Call KeepPrevEngine                  ; before anything is removed: a failed copy leaves the old install whole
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
  RMDir /r "$INSTDIR\pob2.prev"
  RMDir /r "$INSTDIR\pob2.prev.new"
  RMDir /r "$INSTDIR\pob2.prev.old"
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
