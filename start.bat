@echo off
rem Africa Twin CRF1100 dashboard emulator. Needs Python 3 and QEMU for Windows.
rem   start.bat                      - firmware *.update is searched next to this file
rem   start.bat demo                 - animated speed / rpm / gear
rem   start.bat "D:\CRF1100_v3.10.update"
cd /d "%~dp0"
set ARGS=
:loop
if "%~1"=="" goto run
if /I "%~1"=="demo" (set ARGS=%ARGS% --demo) else (set ARGS=%ARGS% "%~1")
shift
goto loop
:run
where py >nul 2>nul && (py -3 crf1100.py %ARGS% & goto end)
where python >nul 2>nul && (python crf1100.py %ARGS% & goto end)
echo Python 3 not found. Install it from https://www.python.org/downloads/
pause
:end
