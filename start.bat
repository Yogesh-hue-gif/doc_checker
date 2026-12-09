@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"

set "DEDICATED_ENV_NAME=drdo_env"
set "TARGET_PY="

set "CANDIDATES=%~dp0.conda_env\python.exe;%~dp0.venv\Scripts\python.exe;%USERPROFILE%\miniconda3\envs\%DEDICATED_ENV_NAME%\python.exe;%USERPROFILE%\anaconda3\envs\%DEDICATED_ENV_NAME%\python.exe;C:\ProgramData\miniconda3\envs\%DEDICATED_ENV_NAME%\python.exe;C:\ProgramData\anaconda3\envs\%DEDICATED_ENV_NAME%\python.exe"

for %%P in ("%CANDIDATES:;=" "%") do (
    if exist "%%~P" (
        "%%~P" -c "import PySide6, docx, pymupdf, openpyxl, pandas" >nul 2>nul
        if !errorlevel! equ 0 (
            set "TARGET_PY=%%~P"
            goto :launch
        )
    )
)

echo [ERROR] Dedicated offline environment with all required dependencies was not found.
echo Checked paths:
echo   1. %~dp0.conda_env\python.exe
echo   2. %~dp0.venv\Scripts\python.exe
echo   3. Conda env '%DEDICATED_ENV_NAME%' in miniconda3/anaconda3
echo.
echo Please ensure your dedicated environment has: PySide6, python-docx, PyMuPDF, openpyxl, pandas.
pause
exit /b 1

:launch
echo [OK] Launching DocVerify Offline using dedicated environment:
echo      "%TARGET_PY%"
"%TARGET_PY%" main.py
if errorlevel 1 (
    echo.
    echo [ERROR] Application exited with error code %errorlevel%.
    pause
    exit /b %errorlevel%
)
