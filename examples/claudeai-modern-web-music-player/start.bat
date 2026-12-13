@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"
chcp 65001 >nul

set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "PIP_DISABLE_PIP_VERSION_CHECK=1"
set "VENV=.venv"
set "PY=%VENV%\Scripts\python.exe"

echo ================================================
echo  Soundtrack - musicdl Web Player
echo ================================================
echo.

REM ---- locate system Python ------------------------------------------
set "SYS_PY="
where py >nul 2>nul && set "SYS_PY=py -3"
if not defined SYS_PY (
    where python >nul 2>nul && set "SYS_PY=python"
)
if not defined SYS_PY (
    echo [ERROR] Python was not found.
    echo         Install Python 3.10+ from https://www.python.org/downloads/
    echo         and make sure "Add python.exe to PATH" is checked.
    echo.
    pause
    exit /b 1
)

%SYS_PY% -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python 3.10 or newer is required. Current version:
    %SYS_PY% --version
    echo.
    pause
    exit /b 1
)

REM ---- create or validate the virtual environment --------------------
if not exist "%PY%" goto :create_venv
"%PY%" -c "import sys" >nul 2>nul
if errorlevel 1 (
    echo [SETUP] Virtual environment looks broken; rebuilding...
    rmdir /s /q "%VENV%" 2>nul
    goto :create_venv
)
REM fast path: editable install already present, skip pip entirely
"%PY%" -c "import flask, waitress, musicdl" >nul 2>nul
if not errorlevel 1 goto :run
goto :install_deps

:create_venv
echo [SETUP] Creating virtual environment (first run only)...
%SYS_PY% -m venv "%VENV%"
if errorlevel 1 (
    echo [ERROR] Failed to create the virtual environment.
    echo.
    pause
    exit /b 1
)

:install_deps
echo [SETUP] Checking dependencies (first run may take 1-3 minutes)...
"%PY%" -m pip install --upgrade pip >nul 2>nul
if errorlevel 1 "%PY%" -m pip install --upgrade pip --trusted-host pypi.org --trusted-host files.pythonhosted.org >nul 2>nul

set "OK="
set "MIRRORS=https://pypi.tuna.tsinghua.edu.cn/simple https://mirrors.aliyun.com/pypi/simple https://pypi.org/simple"
for %%M in (%MIRRORS%) do (
    if not defined OK (
        echo [SETUP] Installing via %%M
        call :try_install "%%M"
        if not errorlevel 1 set "OK=1"
    )
)
if not defined OK (
    echo.
    echo [ERROR] Dependency installation failed. Check your network/proxy and retry.
    echo.
    pause
    exit /b 1
)

"%PY%" -c "import flask, waitress, musicdl" >nul 2>nul
if errorlevel 1 (
    echo.
    echo [ERROR] Dependencies installed but failed to import.
    echo         Try deleting the ".venv" folder and running again.
    echo.
    pause
    exit /b 1
)

REM ---- run -----------------------------------------------------------
:run
echo.
echo [RUN] Starting the web player... Close this window to stop.
echo.
"%PY%" app.py
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" (
    echo.
    echo [ERROR] The server exited with code %RC%.
    echo.
    pause
)
exit /b %RC%

:try_install
"%PY%" -m pip install -e "..\.." flask waitress -i %~1
if not errorlevel 1 exit /b 0
echo [SETUP] Retrying with relaxed TLS (mirror certificate chain not trusted)...
"%PY%" -m pip install -e "..\.." flask waitress -i %~1 --trusted-host pypi.tuna.tsinghua.edu.cn --trusted-host mirrors.aliyun.com --trusted-host pypi.org --trusted-host files.pythonhosted.org
exit /b %ERRORLEVEL%
