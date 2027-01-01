@echo off
setlocal
cd /d "%~dp0"

if not "%~1"=="" (
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0update.ps1" -WaitPid "%~1"
  exit /b %errorlevel%
)

where git >nul 2>nul
if errorlevel 1 (
  echo Git for Windows is required to update this source checkout.
  pause
  exit /b 1
)

for /f %%i in ('git status --porcelain') do (
  echo Local changes are present. Commit or back them up before updating.
  pause
  exit /b 1
)

echo Updating from GitHub...
git pull --ff-only origin tendermx-preventive-maintenance
if errorlevel 1 (
  echo Update failed. Your local source and database were not reset.
  pause
  exit /b 1
)

where py >nul 2>nul
if errorlevel 1 (
  echo Python launcher is required to rebuild the Windows application.
  pause
  exit /b 1
)

echo Installing build requirements...
if not exist ".venv\Scripts\python.exe" py -m venv .venv
if errorlevel 1 (
  echo Could not create the build environment.
  pause
  exit /b 1
)
.venv\Scripts\python.exe -m pip install -r requirements-build.txt
if errorlevel 1 (
  echo Could not install build requirements.
  pause
  exit /b 1
)

echo Building the updated application...
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --windowed --name "Capital Biomedical Toolkit" --add-data "Capital_Group_Biomedical_Toolkit.html;." --collect-all customtkinter --collect-all qrcode main.py
if errorlevel 1 (
  echo Build failed. Review the error above.
  pause
  exit /b 1
)

echo Starting the updated application...
start "" "dist\Capital Biomedical Toolkit\Capital Biomedical Toolkit.exe"
endlocal
