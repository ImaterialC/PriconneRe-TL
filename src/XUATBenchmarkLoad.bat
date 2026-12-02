@echo off
setlocal EnableDelayedExpansion
chcp 65001 >nul
set "PYTHONIOENCODING=utf-8"

title PriconneRe-TL - XUAT Load & Regex Benchmark

set "SCRIPT_DIR=%~dp0"
set "PY_SCRIPT=%SCRIPT_DIR%XUATBenchmarkLoad.py"
set "OUT_DIR=%SCRIPT_DIR%benchmark_results"
set "BASELINE_JSON=%OUT_DIR%\baseline.json"
set "LINT_REPORT=%OUT_DIR%\regex_audit.txt"

:: ============================================================================
:: 1. DETECT PYTHON & BENCHMARK SCRIPT
:: ============================================================================
if not exist "%PY_SCRIPT%" (
    echo [ERROR] XUATBenchmarkLoad.py was not found in:
    echo         %SCRIPT_DIR%
    echo         Make sure XUATBenchmarkLoad.bat and XUATBenchmarkLoad.py are in the same folder.
    pause
    exit /b 1
)

set "PY_CMD="
where python >nul 2>&1
if %errorlevel%==0 (
    set "PY_CMD=python"
) else (
    where py >nul 2>&1
    if %errorlevel%==0 set "PY_CMD=py -3"
)

if "%PY_CMD%"=="" (
    echo [ERROR] Python 3 was not found in Windows PATH.
    pause
    exit /b 1
)

:: ============================================================================
:: 2. AUTO-DETECT BEPINEX / PRICONNERE-TL TARGET PATH
:: ============================================================================
set "TARGET_PATH="
if exist "%SCRIPT_DIR%BepInEx" set "TARGET_PATH=%SCRIPT_DIR%."
if "%TARGET_PATH%"=="" if exist "%SCRIPT_DIR%src\BepInEx" set "TARGET_PATH=%SCRIPT_DIR%."
if "%TARGET_PATH%"=="" if exist "%SCRIPT_DIR%..\BepInEx" set "TARGET_PATH=%SCRIPT_DIR%.."
if "%TARGET_PATH%"=="" if exist "%SCRIPT_DIR%..\src\BepInEx" set "TARGET_PATH=%SCRIPT_DIR%.."
if "%TARGET_PATH%"=="" if exist "%SCRIPT_DIR%..\PriconneRe-TL\src\BepInEx" set "TARGET_PATH=%SCRIPT_DIR%..\PriconneRe-TL"

if "%TARGET_PATH%"=="" (
    echo [INFO] BepInEx directory was not detected automatically.
    set /p "TARGET_PATH=Enter or drag-and-drop the PriconneRe-TL or src folder path: "
    set "TARGET_PATH=!TARGET_PATH:"=!"
)

if not exist "%OUT_DIR%" mkdir "%OUT_DIR%"

:: Pass-through direct CLI arguments if supplied
if not "%~1"=="" (
    %PY_CMD% "%PY_SCRIPT%" --repo "%TARGET_PATH%" %*
    exit /b %errorlevel%
)

:: ============================================================================
:: 3. INTERACTIVE BENCHMARK MENU
:: ============================================================================
:MENU
cls
echo ============================================================================
echo  PriconneRe-TL - XUAT Load ^& Regex Benchmark Runner
echo ============================================================================
echo  Target Path : %TARGET_PATH%
echo  Output Dir  : %OUT_DIR%
if exist "%BASELINE_JSON%" (
    echo  Baseline    : AVAILABLE ^(automatic delta comparison enabled^)
) else (
    echo  Baseline    : Not set ^(select [5] to save initial baseline^)
)
echo ============================================================================
echo.
echo   [1] Standard Benchmark ^(Client vs Master - Sample I/O + Regex Audit^)
echo   [2] Client Full I/O Benchmark ^(read, CRC32 ^& SHA1 check all Client PNGs^)
echo   [3] Master Full I/O Benchmark ^(read, CRC32 ^& SHA1 check all Master PNGs^)
echo   [4] Regex Syntax ^& Loop Audit Only ^(fast scan, display all errors^)
echo   [5] Save Current Standard Run as Baseline ^(baseline.json^)
echo   [0] Exit
echo.
set "CHOICE="
set /p "CHOICE=Select mode [1-5, default=1]: "
if "%CHOICE%"=="" set "CHOICE=1"

for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format 'yyyyMMdd_HHmmss'"') do set "TS=%%i"
set "RUN_JSON=%OUT_DIR%\bench_%TS%.json"

set "COMPARE_ARG="
if exist "%BASELINE_JSON%" set "COMPARE_ARG=--compare "%BASELINE_JSON%""

if "%CHOICE%"=="1" goto RUN_STANDARD
if "%CHOICE%"=="2" goto RUN_CLIENT_FULL
if "%CHOICE%"=="3" goto RUN_MASTER_FULL
if "%CHOICE%"=="4" goto RUN_LINT_ONLY
if "%CHOICE%"=="5" goto SET_BASELINE
if "%CHOICE%"=="0" exit /b 0
goto MENU

:RUN_STANDARD
echo.
%PY_CMD% "%PY_SCRIPT%" --repo "%TARGET_PATH%" --mode both --texture-io sample --lint-export "%LINT_REPORT%" --export "%RUN_JSON%" %COMPARE_ARG%
goto DONE

:RUN_CLIENT_FULL
echo.
%PY_CMD% "%PY_SCRIPT%" --repo "%TARGET_PATH%" --mode client --texture-io full --lint-export "%LINT_REPORT%" --export "%RUN_JSON%" %COMPARE_ARG%
goto DONE

:RUN_MASTER_FULL
echo.
echo [WARNING] Full Master I/O reads and hashes every datamined PNG in root Texture\.
%PY_CMD% "%PY_SCRIPT%" --repo "%TARGET_PATH%" --mode master --texture-io full --lint-export "%LINT_REPORT%" --export "%RUN_JSON%" %COMPARE_ARG%
goto DONE

:RUN_LINT_ONLY
echo.
%PY_CMD% "%PY_SCRIPT%" --repo "%TARGET_PATH%" --mode client --texture-io meta --no-profile-rules --show-all-lint --lint-export "%LINT_REPORT%"
goto DONE

:SET_BASELINE
echo.
echo Running standard benchmark to establish baseline.json...
%PY_CMD% "%PY_SCRIPT%" --repo "%TARGET_PATH%" --mode both --texture-io sample --lint-export "%LINT_REPORT%" --export "%BASELINE_JSON%"
echo.
echo [OK] Baseline saved: %BASELINE_JSON%
goto DONE

:DONE
echo.
echo ============================================================================
echo  Completed. Full regex audit report: %LINT_REPORT%
echo ============================================================================
pause
goto MENU