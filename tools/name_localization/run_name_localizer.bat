@echo off
setlocal EnableExtensions

set "SCRIPT_DIR=%~dp0"
for %%I in ("%SCRIPT_DIR%..\..") do set "REPO_ROOT=%%~fI"

where py >nul 2>&1
if %ERRORLEVEL%==0 (
    set "PYTHON_CMD=py -3"
) else (
    where python >nul 2>&1
    if %ERRORLEVEL%==0 (
        set "PYTHON_CMD=python"
    ) else (
        echo [ERROR] Python 3 was not found in PATH.
        echo Install Python 3.9+ from https://www.python.org/downloads/ and try again.
        exit /b 1
    )
)

if "%~1"=="" goto :usage
if /I "%~1"=="--test" goto :run_tests
if /I "%~1"=="test" goto :run_tests

%PYTHON_CMD% "%SCRIPT_DIR%name_localizer.py" %*
exit /b %ERRORLEVEL%

:run_tests
echo [INFO] Running Name Localizer unit tests...
%PYTHON_CMD% -m unittest -v "%SCRIPT_DIR%test_name_localizer.py"
exit /b %ERRORLEVEL%

:usage
echo ============================================================================
echo  PriconneRe-TL Name Texture Localization Pipeline
echo ============================================================================
echo.
echo Usage:
echo   run_name_localizer.bat test
echo   run_name_localizer.bat run --master-db ^<path\to\master.db^> --jp-dir ^<path\to\Datamine\name^> [options]
echo   run_name_localizer.bat promote --master-db ^<path\to\master.db^> --jp-dir ^<path\to\Datamine\name^> [--apply]
echo   run_name_localizer.bat organize-custom --master-db ^<path\to\master.db^> [--apply]
echo.
echo Common options for "run":
echo   --apply             Write exact-match PNG copies into Generated\^<Character^>\
echo   --recolor           Stage Pink ^<^-^> Golden recolors in _work\name_localization\Needs_Review_Recolored\
echo   --render-drafts     Render draft PNGs for missing characters (requires --font ^<file.ttf^>)
echo   --include-new-folder Include Name\New folder\ as active EN templates
echo.
exit /b 0
