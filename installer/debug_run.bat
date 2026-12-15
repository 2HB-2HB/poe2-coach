@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "TCL_LIBRARY=%~dp0runtime\Library\lib\tcl8.6"
set "TK_LIBRARY=%~dp0runtime\Library\lib\tk8.6"
set "PATH=%~dp0runtime\Library\bin;%~dp0runtime;%PATH%"
"%~dp0runtime\python.exe" -I -X utf8 "%~dp0app\run_coach.pyw"
echo.
echo [exit code %ERRORLEVEL%] Press any key to close.
pause >nul
