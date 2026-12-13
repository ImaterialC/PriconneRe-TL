@echo off
setlocal
where py >nul 2>nul
if errorlevel 1 (
  echo Python 3 is required. Install Python from https://www.python.org/downloads/windows/ and enable the Python Launcher.
  pause
  exit /b 1
)
py -3 -c "import PIL" >nul 2>nul
if errorlevel 1 (
  echo Installing Pillow dependency...
  py -3 -m pip install -r "%~dp0requirements.txt"
  if errorlevel 1 (
    echo Failed to install dependencies.
    pause
    exit /b 1
  )
)
py -3 "%~dp0AtlasDelta.pyz"
if errorlevel 1 pause
endlocal
