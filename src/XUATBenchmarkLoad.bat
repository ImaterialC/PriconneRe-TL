@echo off
setlocal
chcp 65001 >nul

title PriconneRe-TL - XUAT Offline Dummy Harness

set "SCRIPT_DIR=%~dp0"
set "PROJECT=%SCRIPT_DIR%XUATDummyHarness\XUATDummyHarness.csproj"

echo ================================================================
echo  PriconneRe-TL - XUAT Dummy Harness (.NET 6 / Offline)
echo ================================================================
echo.
echo This tool does NOT launch the game, load Unity, or install a plugin.
echo With no arguments it runs a synthetic self-test in a temporary folder.
echo Use --scan "path-to-BepInEx" to inspect real files read-only while the
echo game is closed.
echo.
if exist "%SCRIPT_DIR%BepInEx\\plugins\\XUATStartupProfiler.dll" (
    echo [WARNING] An old in-game profiler DLL is still present in BepInEx\\plugins.
    echo          Close the game and remove XUATStartupProfiler.dll manually before launching.
    echo          This offline tool does not remove files from the game folder.
    echo.
)

if not exist "%PROJECT%" (
    echo [ERROR] Dummy harness project not found:
    echo         %PROJECT%
    pause
    exit /b 1
)

where dotnet >nul 2>&1
if errorlevel 1 (
    echo [ERROR] .NET 6 SDK or a newer SDK with the .NET 6 targeting pack is required.
    echo         Install the .NET SDK, then run this script again.
    pause
    exit /b 1
)

dotnet run --project "%PROJECT%" --configuration Release -- %*
set "RESULT=%errorlevel%"

echo.
if not "%RESULT%"=="0" (
    echo [FAILED] Dummy harness returned exit code %RESULT%.
) else (
    echo [OK] Offline test completed.
)
pause
exit /b %RESULT%
