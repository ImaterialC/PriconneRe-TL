@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

title PriconneRe-TL - XUAT Offline Benchmark

set "PROJECT=%CD%\XUATDummyHarness\XUATDummyHarness.csproj"

echo ================================================================
echo  PriconneRe-TL - XUAT Offline Load and Regex Benchmark
echo ================================================================
echo.
echo This is the offline asset simulator. It does NOT launch Unity or the game.
echo Use XUATBenchmarkLoad.bat for the existing in-game IL2CPP profiler.
echo.

if not exist "%PROJECT%" (
    echo [ERROR] Offline benchmark project not found:
    echo         %PROJECT%
    pause
    exit /b 1
)

where dotnet >nul 2>&1
if errorlevel 1 (
    echo [ERROR] The .NET 6 SDK is required.
    echo         Install the .NET 6 SDK or a newer SDK with the .NET 6 targeting pack.
    pause
    exit /b 1
)

dotnet run --project "%PROJECT%" --configuration Release -- %*
set "RESULT=%errorlevel%"

echo.
if not "%RESULT%"=="0" (
    echo [FAILED] Offline benchmark returned exit code %RESULT%.
) else (
    echo [OK] Offline benchmark completed.
)
pause
exit /b %RESULT%
