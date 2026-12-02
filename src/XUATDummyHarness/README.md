# XUAT Dummy Harness (.NET 6, offline)

This replaces the in-game profiler as the default benchmark path. It never injects a plugin, launches the game, or starts the BepInEx IL2CPP chainloader.

## Why it is not a standalone BepInEx IL2CPP host

BepInEx IL2CPP is not just a set of managed DLLs. Its chainloader resolves the game's native IL2CPP `GameAssembly`, hooks IL2CPP runtime invocation, and registers Unity components. A plain .NET console process cannot reproduce that lifecycle by loading `BepInEx.Unity.IL2CPP.dll` alone.

The dummy harness therefore uses the same .NET 6 runtime family targeted by this repository's BepInEx IL2CPP setup, but it deliberately does **not** load BepInEx or Unity assemblies. It tests the file and regex work that can be measured safely outside the game.

## Safe modes

Requirements: Windows, .NET 6 SDK (or a newer SDK with the .NET 6 targeting pack).

Run `XUATBenchmarkLoad.bat` with no arguments, or run:

```powershell
dotnet run --project XUATDummyHarness/XUATDummyHarness.csproj -- --self-test
```

This creates a temporary synthetic BepInEx-like folder with dummy translation text, a ZIP archive, and fake PNG byte files. It checks that the regex auditor reports invalid regex syntax, a splitter without a capture group, duplicate rules, empty-string matches, and a nested-quantifier heuristic. It hashes the dummy PNGs, then deletes the temporary fixture.

To scan an existing BepInEx data folder while the game is **closed**:

```powershell
dotnet run --project XUATDummyHarness/XUATDummyHarness.csproj -- --scan ".\\BepInEx"
```

You may pass an optional output JSON path as the third argument. The scanner reads `BepInEx/config/AutoTranslatorConfig.ini`, the configured text files and ZIPs, and the configured texture directory. It does not change those files. The JSON report is written separately under `benchmark_results/offline-benchmark-latest.json` by default.

## What the report measures

- .NET regex rule validation on the configured XUAT translation files, including TXT entries inside ZIP archives.
- Recursive texture-directory enumeration.
- SHA1 hashing of loose PNG files and PNG entries inside ZIP archives.
- Runtime version, elapsed time, file counts, bytes hashed, and read errors.

## What it does not measure

- The real BepInEx plugin-load lifecycle.
- Unity's first-frame stall or main-thread scheduling.
- IL2CPP interop, Unity texture decoding/allocation, or GPU upload.
- XUAT's actual live cache objects or Harmony hooks.

Those measurements cannot be truthfully obtained by a dummy process without a compatible Unity IL2CPP host. The harness is intended to identify expensive disk scanning, hashing, and risky regex rules without risking a game freeze.

## If the old profiler DLL was already installed

Close the game first. If `BepInEx/plugins/XUATStartupProfiler.dll` exists from the earlier in-game profiler, remove that one profiler DLL manually before the next game launch. The offline harness does not install or delete files in the BepInEx plugin folder.
