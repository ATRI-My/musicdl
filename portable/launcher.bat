@echo off
setlocal
title Soundtrack
cd /d "%~dp0app"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "PYTHONNOUSERSITE=1"
set "MUSICDL_DATA_DIR=%~dp0data"
set "PYTHONPATH=%~dp0app"
set "PATH=%~dp0python;%~dp0python\Scripts;%~dp0python\Lib\site-packages\nodejs_wheel;%PATH%"
"%~dp0python\python.exe" app.py
if errorlevel 1 pause
endlocal
