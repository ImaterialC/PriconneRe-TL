@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

title PriconneRe-TL - XUAT Offline Load Benchmark

set "PROJECT=%CD%\XUATDummyHarness\XUATDummyHarness.csproj"

echo ================================================================
echo  PriconneRe-TL - XUAT Offline Load Benchmark (.NET 6)
echo ================================================================
echo.
echo This benchmark does NOT launch the game, load Unity, or install a plugin.
echo It reads the existing BepInEx translation and texture folders only.
echo.
echo Default mode compares the Client and Master texture profiles.
echo Use --self-test to run synthetic fixture tests instead.
echo.

if not exist "%PROJECT%" (
    echo [ERROR] Benchmark project not found:
    echo         %PROJECT%
    pause
    exit /b 1
)

where dotnet >nul 2>&1
if errorlevel 1 (
    echo [ERROR] The .NET SDK is required.
    echo         Install the .NET 6 SDK or a newer SDK with the .NET 6 targeting pack.
    pause
    exit /b 1
)

if exist "%CD%\BepInEx\plugins\XUATStartupProfiler.dll" (
    echo [WARNING] The previous in-game profiler DLL is still installed:
    echo           BepInEx\plugins\XUATStartupProfiler.dll
    echo           Close the game and remove this profiler DLL manually before launching.
    echo           The offline benchmark does not install or remove game plugins.
    echo.
)

dotnet run --project "%PROJECT%" --configuration Release -- %*
set "RESULT=%errorlevel%"

echo.
if not "%RESULT%"=="0" (
    echo [FAILED] Benchmark returned exit code %RESULT%.
) else (
    echo [OK] Benchmark completed.
)
pause
exit /b %RESULT%
