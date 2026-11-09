@echo off
setlocal
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
    echo Python 3.10 or later is required.
    echo Install it from https://www.python.org/downloads/windows/
    pause
    exit /b 1
)

python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"
if errorlevel 1 (
    echo Python 3.10 or later is required.
    echo Install it from https://www.python.org/downloads/windows/
    pause
    exit /b 1
)

where uv >nul 2>nul
if errorlevel 1 (
    echo uv was not found. Installing uv for the current user...
    powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
    if errorlevel 1 (
        echo Could not install uv. See https://docs.astral.sh/uv/getting-started/installation/
        pause
        exit /b 1
    )
    set "PATH=%USERPROFILE%\.local\bin;%PATH%"
)

uv sync
if errorlevel 1 (
    echo Dependency installation failed.
    pause
    exit /b 1
)

if not exist "%USERPROFILE%\.my_mail_bot" mkdir "%USERPROFILE%\.my_mail_bot"
if not exist "%USERPROFILE%\.my_mail_bot\.env" (
    echo No user .env found. Gmail and cloud models remain disabled until configured.
    echo See README.TXT for setup instructions.
)

echo Starting Mail Analysis Agent at http://localhost:8501
uv run streamlit run app.py --server.address 127.0.0.1 --server.port 8501
endlocal
