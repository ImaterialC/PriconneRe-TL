# XUAT Startup Profiler (IL2CPP)

This replaces the Python-based startup estimate with an in-game C# profiler for the PriconneRe-TL BepInEx 6 IL2CPP setup.

## Why this runs inside the game

An external script can measure how quickly another process reads files, but it cannot reproduce the game's Unity main thread, its IL2CPP/BepInEx .NET runtime, the actual XUAT cache objects, or Unity's first-frame stall. This plugin is loaded by BepInEx and instruments the real XUnity.AutoTranslator methods with Harmony.

The profiler has a soft dependency on XUAT. XUAT's IL2CPP plugin Load() creates its Unity proxy; its Start() callback calls the core plugin's Awake() and Initialize(). The profiler patches the managed XUAT core before Unity runs that first Start() callback.

The existing `XUATBenchmarkLoad.py` is retained unchanged as a legacy/standalone tool. The `XUATBenchmarkLoad.bat` launcher builds and installs this in-game C# profiler and does not invoke Python. A separate offline C# companion is available under `src/XUATDummyHarness` and is launched with `XUATOfflineBenchmark.bat`; it inventories assets and audits regex patterns without launching Unity. The offline benchmark complements this plugin and does not replace it.

## What it measures

- Time from this profiler's BepInEx Load() until the first Unity Update(). This is the startup-to-first-frame gap and includes synchronous plugin Start()/Awake() work that blocks the first frame.
- Actual execution time and call count for XUAT AutoTranslationPlugin.Start/Awake/Initialize/LoadTranslations/ManualHook.
- Actual text-loading methods, including TextTranslationCache.LoadTranslationFiles, file/stream parsing, and configured substitution/preprocessor loading.
- Actual texture registration, including TextureTranslationCache.LoadTranslationFiles, per-file/per-image registration, and HashHelper.Compute.
- Frame-time samples and hitch count during the configured capture window.
- A .NET regex audit of the configured XUAT text directory, including TXT entries inside ZIP packages. The audit runs on a worker thread after the timing capture finishes, so its own work does not pollute the startup measurement.

Nested method measurements overlap. For example, Initialize contains LoadTranslations, which contains the text and texture loaders. Do not sum all method totals as if they were separate stages.

## Build and install

Requirements: Windows, the .NET 6 SDK (or a newer SDK with the .NET 6 targeting pack), and the BepInEx IL2CPP files in this repository.

1. Run XUATBenchmarkLoad.bat from this folder (src).
2. The script builds XUATStartupProfiler.csproj and copies XUATStartupProfiler.dll to BepInEx/plugins.
3. Launch the game normally.
4. After the first Unity frame, a first-frame report is written. A final report and regex audit are written after the capture window (30 seconds by default).

Output files are written under:

- BepInEx/XUATStartupProfiler/startup-first-update-*.json
- BepInEx/XUATStartupProfiler/startup-final-*.json
- BepInEx/XUATStartupProfiler/regex-audit-latest.json

The plugin configuration is generated at BepInEx/config/imaterialc.priconnere.xuat-startup-profiler.cfg.

## Configuration

- Timing/CaptureSeconds: frame sampling window after the first Unity Update (5-600 seconds; default 30).
- Timing/HitchThresholdMs: frames at or above this duration are counted as hitches (default 33.3 ms).
- RegexAudit/RunAfterCapture: run the regex syntax/risk audit after timing capture (default true).

## Interpreting the report

- startupToFirstUnityUpdateMs is the most useful startup-freeze indicator. It measures the gap before Unity reaches its first Update after BepInEx has loaded the profiler.
- In methods, inspect AutoTranslationPlugin.Initialize, AutoTranslationPlugin.LoadTranslations, TextTranslationCache.LoadTranslationFiles, and TextureTranslationCache.LoadTranslationFiles.
- HashHelper.Compute and RegisterImageFromStream show how much time is spent hashing/registering individual texture payloads.
- frameP95Ms, frameMaxMs, and hitchFrameCount describe the frames after startup.
- xuatCorePatched=false means this XUAT build did not expose the expected internal methods. Check patchFailures and the BepInEx log before relying on those method timings.

## Scope and limitations

- This is an observer/profiler; it does not deliberately sleep, allocate huge buffers, or inject an artificial freeze.
- It measures the XUAT version installed with the game. Method names can change between XUAT versions; patch failures are included in the report.
- The first-frame gap includes any other plugins and Unity startup work between profiler load and first Update, not only XUAT. Use the per-method Harmony timings to identify XUAT's share.
- The regex audit uses the .NET regex engine in the game's BepInEx process. Its static nested-quantifier check is a heuristic warning, not proof that a pattern will backtrack catastrophically.
- The profiler does not add an XUAT hard dependency; it still measures the first-frame gap if XUAT is absent, but XUAT method timings will not be available.
