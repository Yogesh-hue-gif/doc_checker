@echo off
cd /d "%~dp0"

set "VENV_PY=%~dp0.venv\Scripts\python.exe"

if not exist "%VENV_PY%" (
    echo [ERROR] Dedicated .venv not found at "%VENV_PY%".
    pause
    exit /b 1
)

"%VENV_PY%" -c "import PySide6, docx, pymupdf, openpyxl, pandas" >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Dependencies missing inside .venv.
    pause
    exit /b 1
)

echo [OK] Launching DocVerify Offline using dedicated .venv...
"%VENV_PY%" main.py
if errorlevel 1 (
    echo.
    echo [ERROR] Application exited with error code %errorlevel%.
    pause
    exit /b %errorlevel%
)
