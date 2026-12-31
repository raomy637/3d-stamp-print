@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

for %%V in (.venv313 .venv) do (
    call :try_venv "%~dp0%%V\Scripts"
    if not errorlevel 1 goto launch
)
echo No usable text-stamp environment found. Check .venv313 or .venv for Python, Tk, Pillow and fontTools. 1>&2
if "%~1"=="" pause
exit /b 1

:launch
set "PYTHONPATH=%~dp0src"
if "%~1"=="" goto gui
"%PYTHON_SCRIPTS%\python.exe" -s -B -X utf8 -m stampgen gui %*
exit /b %errorlevel%

:gui
start "" "%PYTHON_SCRIPTS%\pythonw.exe" -s -B -X utf8 -m stampgen gui
exit /b %errorlevel%

:try_venv
if not exist "%~1\python.exe" exit /b 1
if not exist "%~1\pythonw.exe" exit /b 1
"%~1\python.exe" -I -B -c "import sys, tkinter, PIL.Image, fontTools.ttLib; sys.exit(sys.version_info < (3, 10))" >nul 2>&1
if errorlevel 1 exit /b 1
set "PYTHON_SCRIPTS=%~1"
exit /b 0
