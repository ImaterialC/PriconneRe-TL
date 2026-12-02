using System.Diagnostics;
using System.Reflection;
using System.Text.Json;
using BepInEx;
using BepInEx.Configuration;
using BepInEx.Unity.IL2CPP;
using HarmonyLib;
using UnityEngine;

namespace ImaterialC.XUATStartupProfiler;

[BepInPlugin(PluginGuid, PluginName, PluginVersion)]
[BepInDependency("gravydevsupreme.xunity.autotranslator", BepInDependency.DependencyFlags.SoftDependency)]
public sealed class XUATStartupProfilerPlugin : BasePlugin
{
    public const string PluginGuid = "imaterialc.priconnere.xuat-startup-profiler";
    public const string PluginName = "Priconne XUAT Startup Profiler";
    public const string PluginVersion = "1.0.0";

    private static readonly object PatchLock = new();

    private Harmony? _harmony;
    private string _reportDirectory = string.Empty;
    private string _reportTimestamp = string.Empty;
    private bool _corePatched;
    private Assembly? _coreAssemblySeen;
    private int _patchedMethodCount;
    private string _xuatCoreVersion = "not detected";
    private ConfigEntry<float>? _captureSeconds;
    private ConfigEntry<float>? _hitchThresholdMs;
    private ConfigEntry<bool>? _runRegexAudit;

    internal static XUATStartupProfilerPlugin? Instance { get; private set; }

    internal float CaptureSeconds => Math.Clamp(_captureSeconds?.Value ?? 30f, 5f, 600f);
    internal double HitchThresholdMs => Math.Clamp(_hitchThresholdMs?.Value ?? 33.3f, 5f, 1000f);
    internal bool RunRegexAudit => _runRegexAudit?.Value ?? true;

    public override void Load()
    {
        Instance = this;

        long loadTicks = Stopwatch.GetTimestamp();
        ProfilerState.Begin(loadTicks, Environment.CurrentManagedThreadId);

        _captureSeconds = Config.Bind(
            "Timing",
            "CaptureSeconds",
            30f,
            "How long to collect frame-time samples after the first Unity Update (5-600 seconds).");

        _hitchThresholdMs = Config.Bind(
            "Timing",
            "HitchThresholdMs",
            33.3f,
            "A frame taking longer than this value is counted as a hitch.");

        _runRegexAudit = Config.Bind(
            "RegexAudit",
            "RunAfterCapture",
            true,
            "Run the .NET regex syntax/risk audit on a worker thread after startup profiling ends.");

        _reportDirectory = Path.Combine(Paths.BepInExRootPath, "XUATStartupProfiler");
        _reportTimestamp = DateTime.Now.ToString("yyyyMMdd-HHmmss");

        _harmony = new Harmony(PluginGuid);

        // XUAT's IL2CPP plugin creates its proxy in BasePlugin.Load(), but the
        // expensive AutoTranslationPlugin.Start()/Initialize() work is deferred
        // to the Unity Start callback. A soft dependency orders this plugin
        // after XUAT's Load(), while leaving time to patch before that callback.
        AppDomain.CurrentDomain.AssemblyLoad += OnAssemblyLoad;
        foreach (Assembly assembly in AppDomain.CurrentDomain.GetAssemblies())
            TryPatchXuatCore(assembly);

        try
        {
            AddComponent<StartupFrameMonitor>();
        }
        catch (Exception exception)
        {
            Log.LogError($"Could not attach the Unity frame monitor: {exception}");
        }

        Log.LogInfo(
            $"Profiler armed. XUAT core patched={_corePatched}, methods={_patchedMethodCount}. " +
            "The first Unity Update will record the startup-to-first-frame stall.");
    }

    private void OnAssemblyLoad(object? sender, AssemblyLoadEventArgs args)
    {
        TryPatchXuatCore(args.LoadedAssembly);
    }

    private void TryPatchXuatCore(Assembly assembly)
    {
        if (!string.Equals(
                assembly.GetName().Name,
                "XUnity.AutoTranslator.Plugin.Core",
                StringComparison.OrdinalIgnoreCase))
            return;

        lock (PatchLock)
        {
            if (_coreAssemblySeen == assembly || _harmony is null)
                return;

            _coreAssemblySeen = assembly;
            _xuatCoreVersion = assembly.GetName().Version?.ToString() ?? "unknown";

            var targets = new (string TypeName, string MethodName)[]
            {
                ("XUnity.AutoTranslator.Plugin.Core.AutoTranslationPlugin", "Start"),
                ("XUnity.AutoTranslator.Plugin.Core.AutoTranslationPlugin", "Awake"),
                ("XUnity.AutoTranslator.Plugin.Core.AutoTranslationPlugin", "Initialize"),
                ("XUnity.AutoTranslator.Plugin.Core.AutoTranslationPlugin", "LoadTranslations"),
                ("XUnity.AutoTranslator.Plugin.Core.AutoTranslationPlugin", "ManualHook"),

                ("XUnity.AutoTranslator.Plugin.Core.TextTranslationCache", "LoadTranslationFiles"),
                ("XUnity.AutoTranslator.Plugin.Core.TextTranslationCache", "LoadTranslationsInFile"),
                ("XUnity.AutoTranslator.Plugin.Core.TextTranslationCache", "LoadTranslationsInStream"),

                ("XUnity.AutoTranslator.Plugin.Core.TextureTranslationCache", "LoadTranslationFiles"),
                ("XUnity.AutoTranslator.Plugin.Core.TextureTranslationCache", "RegisterImageFromFile"),
                ("XUnity.AutoTranslator.Plugin.Core.TextureTranslationCache", "RegisterImageFromStream"),

                ("XUnity.AutoTranslator.Plugin.Core.Utilities.HashHelper", "Compute"),
                ("XUnity.AutoTranslator.Plugin.Core.SettingsTranslationsInitializer", "LoadTranslations"),
                ("XUnity.AutoTranslator.Plugin.Core.UIResize.UIResizeCache", "LoadResizeCommandsInFiles")
            };

            var failures = new List<string>();
            int patched = 0;

            foreach ((string typeName, string methodName) in targets)
            {
                Type? type = assembly.GetType(typeName, throwOnError: false, ignoreCase: false);
                if (type is null)
                {
                    failures.Add($"Type not found: {typeName}");
                    continue;
                }

                MethodInfo[] methods = type.GetMethods(
                        BindingFlags.Public |
                        BindingFlags.NonPublic |
                        BindingFlags.Instance |
                        BindingFlags.Static |
                        BindingFlags.DeclaredOnly)
                    .Where(method => method.Name == methodName)
                    .ToArray();

                if (methods.Length == 0)
                {
                    failures.Add($"Method not found: {typeName}.{methodName}");
                    continue;
                }

                foreach (MethodInfo method in methods)
                {
                    try
                    {
                        MethodInfo prefix = typeof(MethodTimerPatch).GetMethod(
                            nameof(MethodTimerPatch.Prefix),
                            BindingFlags.Public | BindingFlags.Static)!;
                        MethodInfo postfix = typeof(MethodTimerPatch).GetMethod(
                            nameof(MethodTimerPatch.Postfix),
                            BindingFlags.Public | BindingFlags.Static)!;

                        _harmony.Patch(
                            method,
                            prefix: new HarmonyMethod(prefix),
                            postfix: new HarmonyMethod(postfix));

                        patched++;
                    }
                    catch (Exception exception)
                    {
                        failures.Add($"{typeName}.{methodName}: {exception.GetType().Name}: {exception.Message}");
                    }
                }
            }

            _patchedMethodCount = patched;
            _corePatched = patched > 0;
            ProfilerState.SetXuatPatchInfo(_xuatCoreVersion, _corePatched, patched, failures);

            Log.LogInfo(
                $"XUAT core detected (version {_xuatCoreVersion}); patched {patched} method(s).");

            foreach (string failure in failures)
                Log.LogWarning(failure);
        }
    }

    internal void OnFirstUnityUpdate()
    {
        QueueStartupReport("first-update");
    }

    internal void OnCaptureCompleted()
    {
        QueueStartupReport("final");

        if (!RunRegexAudit)
            return;

        string reportDirectory = _reportDirectory;
        _ = Task.Run(() =>
        {
            try
            {
                RegexAuditReport audit = XuatRegexAuditor.Run(Paths.BepInExRootPath);
                Directory.CreateDirectory(reportDirectory);

                string path = Path.Combine(reportDirectory, "regex-audit-latest.json");
                string json = JsonSerializer.Serialize(
                    audit,
                    new JsonSerializerOptions
                    {
                        WriteIndented = true,
                        PropertyNamingPolicy = JsonNamingPolicy.CamelCase
                    });

                File.WriteAllText(path, json);
                Log.LogInfo(
                    $"Regex audit finished: {audit.ErrorCount} error(s), {audit.WarningCount} warning(s). " +
                    $"Report: {path}");
            }
            catch (Exception exception)
            {
                Log.LogError($"Regex audit failed: {exception}");
            }
        });
    }

    private void QueueStartupReport(string phase)
    {
        try
        {
            StartupReport report = ProfilerState.CreateReport(
                phase,
                PluginVersion,
                _xuatCoreVersion,
                _corePatched,
                _patchedMethodCount,
                HitchThresholdMs);

            string directory = _reportDirectory;
            string timestamp = _reportTimestamp;
            _ = Task.Run(() =>
            {
                try
                {
                    Directory.CreateDirectory(directory);
                    string fileName = phase == "final"
                        ? $"startup-final-{timestamp}.json"
                        : $"startup-first-update-{timestamp}.json";

                    string path = Path.Combine(directory, fileName);
                    string json = JsonSerializer.Serialize(
                        report,
                        new JsonSerializerOptions
                        {
                            WriteIndented = true,
                            PropertyNamingPolicy = JsonNamingPolicy.CamelCase
                        });

                    File.WriteAllText(path, json);
                    Log.LogInfo($"Startup report saved: {path}");
                }
                catch (Exception exception)
                {
                    Log.LogError($"Could not write startup report: {exception}");
                }
            });
        }
        catch (Exception exception)
        {
            Log.LogError($"Could not create startup report snapshot: {exception}");
        }
    }
}

public sealed class StartupFrameMonitor : MonoBehaviour
{
    private bool _firstUpdateRecorded;
    private bool _captureCompleted;
    private long _lastFrameTicks;
    private long _captureStartTicks;

    public StartupFrameMonitor(IntPtr pointer) : base(pointer)
    {
    }

    public void Update()
    {
        long now = Stopwatch.GetTimestamp();

        if (!_firstUpdateRecorded)
        {
            _firstUpdateRecorded = true;
            _lastFrameTicks = now;
            _captureStartTicks = now;

            double startupGapMs = ProfilerState.TicksToMilliseconds(
                now - ProfilerState.PluginLoadTicks);

            ProfilerState.RecordFirstUnityUpdate(startupGapMs);
            ProfilerState.EndStartupCapture();
            XUATStartupProfilerPlugin.Instance?.OnFirstUnityUpdate();
            return;
        }

        double frameMs = ProfilerState.TicksToMilliseconds(now - _lastFrameTicks);
        _lastFrameTicks = now;

        XUATStartupProfilerPlugin? plugin = XUATStartupProfilerPlugin.Instance;
        ProfilerState.RecordFrame(frameMs);

        if (_captureCompleted || plugin is null)
            return;

        double capturedSeconds = ProfilerState.TicksToMilliseconds(
            now - _captureStartTicks) / 1000.0;

        if (capturedSeconds >= plugin.CaptureSeconds)
        {
            _captureCompleted = true;
            plugin.OnCaptureCompleted();
        }
    }
}
