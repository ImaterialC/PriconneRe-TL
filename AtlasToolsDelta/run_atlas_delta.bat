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
  echo Installing the Pillow dependency...
  py -3 -m pip install -r "%~dp0requirements.txt"
  if errorlevel 1 (
    echo Failed to install dependencies.
    pause
    exit /b 1
  )
)
if not exist "%~dp0AtlasDeltaSource.zip" (
  echo AtlasDeltaSource.zip is missing. Restore the source package before running Atlas Delta.
  pause
  exit /b 1
)
if exist "%~dp0runtime" rmdir /s /q "%~dp0runtime"
py -3 -m zipfile -e "%~dp0AtlasDeltaSource.zip" "%~dp0runtime"
if errorlevel 1 (
  echo Failed to extract the Atlas Delta source package.
  pause
  exit /b 1
)
py -3 "%~dp0runtime\atlas_delta.py"
if errorlevel 1 pause
endlocal
