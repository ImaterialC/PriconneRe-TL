@echo off
setlocal
chcp 65001 >nul

title PriconneRe-TL - XUAT Startup Profiler Builder

set "SCRIPT_DIR=%~dp0"
set "PROJECT=%SCRIPT_DIR%XUATStartupProfiler\XUATStartupProfiler.csproj"
set "DLL_SOURCE=%SCRIPT_DIR%XUATStartupProfiler\bin\Release\net6.0\XUATStartupProfiler.dll"
set "PLUGIN_DIR=%SCRIPT_DIR%BepInEx\plugins"
set "DLL_DEST=%PLUGIN_DIR%\XUATStartupProfiler.dll"

echo ================================================================
echo  PriconneRe-TL - XUAT Startup Profiler (C# / BepInEx IL2CPP)
echo ================================================================
echo.

if not exist "%PROJECT%" (
    echo [ERROR] Profiler project not found:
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

if not exist "%SCRIPT_DIR%BepInEx\core\BepInEx.Unity.IL2CPP.dll" (
    echo [ERROR] BepInEx IL2CPP reference assemblies were not found in:
    echo         %SCRIPT_DIR%BepInEx\core
    pause
    exit /b 1
)

if not exist "%SCRIPT_DIR%BepInEx\interop\UnityEngine.CoreModule.dll" (
    echo [ERROR] Unity IL2CPP interop assemblies were not found in:
    echo         %SCRIPT_DIR%BepInEx\interop
    pause
    exit /b 1
)

echo [1/2] Building C# profiler...
dotnet build "%PROJECT%" --configuration Release
if errorlevel 1 (
    echo.
    echo [ERROR] Build failed. See the compiler output above.
    pause
    exit /b 1
)

if not exist "%DLL_SOURCE%" (
    echo [ERROR] Build succeeded but the profiler DLL was not produced:
    echo         %DLL_SOURCE%
    pause
    exit /b 1
)

if not exist "%PLUGIN_DIR%" mkdir "%PLUGIN_DIR%"

echo.
echo [2/2] Installing profiler...
copy /Y "%DLL_SOURCE%" "%DLL_DEST%" >nul
if errorlevel 1 (
    echo [ERROR] Could not copy the profiler to:
    echo         %DLL_DEST%
    pause
    exit /b 1
)

echo.
echo [OK] Profiler installed:
echo      %DLL_DEST%
echo.
echo Launch the game normally. Reports will be written to:
echo      %SCRIPT_DIR%BepInEx\XUATStartupProfiler
echo.
echo The profiler does not inject artificial delays. It times the real XUAT
echo startup calls and the gap before Unity's first Update.
pause
exit /b 0
