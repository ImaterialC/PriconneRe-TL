using System.Diagnostics;
using System.Reflection;

namespace ImaterialC.XUATStartupProfiler;

internal static class MethodTimerPatch
{
    public static void Prefix(out long __state)
    {
        __state = Stopwatch.GetTimestamp();
    }

    public static void Postfix(MethodBase __originalMethod, long __state)
    {
        long end = Stopwatch.GetTimestamp();
        double elapsedMs = ProfilerState.TicksToMilliseconds(end - __state);
        ProfilerState.RecordMethod(__originalMethod, elapsedMs, Environment.CurrentManagedThreadId);
    }
}

internal static class ProfilerState
{
    private static readonly object Sync = new();
    private static readonly Dictionary<MethodBase, MutableMethodMetric> MethodMetrics = new();
    private static readonly List<double> FrameSamplesMs = new();

    private static int _mainThreadId;
    private static double? _startupToFirstUpdateMs;
    private static string _xuatCoreVersion = "not detected";
    private static bool _xuatCorePatched;
    private static bool _startupCaptureActive;
    private static int _patchedMethodCount;
    private static string[] _patchFailures = Array.Empty<string>();

    internal static long PluginLoadTicks { get; private set; }

    internal static void Begin(long loadTicks, int mainThreadId)
    {
        lock (Sync)
        {
            PluginLoadTicks = loadTicks;
            _mainThreadId = mainThreadId;
            _startupToFirstUpdateMs = null;
            _startupCaptureActive = true;
            MethodMetrics.Clear();
            FrameSamplesMs.Clear();
        }
    }

    internal static double TicksToMilliseconds(long ticks)
    {
        return ticks * 1000.0 / Stopwatch.Frequency;
    }

    internal static void SetXuatPatchInfo(
        string version,
        bool patched,
        int patchedMethodCount,
        IEnumerable<string> failures)
    {
        lock (Sync)
        {
            _xuatCoreVersion = version;
            _xuatCorePatched = patched;
            _patchedMethodCount = patchedMethodCount;
            _patchFailures = failures.ToArray();
        }
    }

    internal static void RecordFirstUnityUpdate(double startupGapMs)
    {
        lock (Sync)
            _startupToFirstUpdateMs = startupGapMs;
    }

    internal static void EndStartupCapture()
    {
        lock (Sync)
            _startupCaptureActive = false;
    }

    internal static void RecordMethod(MethodBase method, double elapsedMs, int threadId)
    {
        lock (Sync)
        {
            if (!_startupCaptureActive)
                return;

            if (!MethodMetrics.TryGetValue(method, out MutableMethodMetric? metric))
            {
                metric = new MutableMethodMetric();
                MethodMetrics[method] = metric;
            }

            metric.Count++;
            metric.TotalMs += elapsedMs;
            metric.MaxMs = Math.Max(metric.MaxMs, elapsedMs);

            if (threadId == _mainThreadId)
                metric.MainThreadCount++;
            else
                metric.OtherThreadCount++;

            // A bounded sample set keeps memory usage predictable even if a method
            // is called repeatedly during the monitoring window.
            if (metric.SamplesMs.Count < 10000)
                metric.SamplesMs.Add(elapsedMs);
        }
    }

    internal static void RecordFrame(double frameMs)
    {
        lock (Sync)
        {
            if (FrameSamplesMs.Count < 20000)
                FrameSamplesMs.Add(frameMs);
        }
    }

    internal static StartupReport CreateReport(
        string phase,
        string profilerVersion,
        string xuatVersion,
        bool xuatPatched,
        int patchedMethodCount,
        double hitchThresholdMs)
    {
        lock (Sync)
        {
            var methods = MethodMetrics
                .OrderByDescending(pair => pair.Value.TotalMs)
                .ToDictionary(
                    pair => FormatMethodName(pair.Key),
                    pair => pair.Value.ToSnapshot(),
                    StringComparer.Ordinal);

            double[] sortedFrames = FrameSamplesMs.OrderBy(value => value).ToArray();
            double frameP95 = Percentile(sortedFrames, 0.95);
            int hitchCount = FrameSamplesMs.Count(value => value >= hitchThresholdMs);

            return new StartupReport
            {
                Phase = phase,
                CapturedAt = DateTimeOffset.Now,
                ProfilerVersion = profilerVersion,
                XuatCoreVersion = xuatVersion,
                XuatCorePatched = xuatPatched,
                PatchedMethodCount = patchedMethodCount,
                MainThreadId = _mainThreadId,
                StartupToFirstUnityUpdateMs = _startupToFirstUpdateMs,
                FrameSampleCount = FrameSamplesMs.Count,
                HitchThresholdMs = hitchThresholdMs,
                HitchFrameCount = hitchCount,
                FrameMaxMs = sortedFrames.Length == 0 ? 0 : sortedFrames[^1],
                FrameP95Ms = frameP95,
                Methods = methods,
                PatchFailures = _patchFailures,
                Notes = new[]
                {
                    "StartupToFirstUnityUpdateMs spans this profiler's BepInEx Load() until the first Unity Update. It includes plugin Start/Awake work that blocks the first frame.",
                    "Harmony method timings are measured in the live game process. Nested method timings overlap; do not add parent and child totals together.",
                    "Frame samples begin after the first Unity Update. The first startup gap is reported separately.",
                    "The XUAT methods execute in the game's actual BepInEx IL2CPP process; no Python regex engine or external timing proxy is involved."
                }
            };
        }
    }

    private static string FormatMethodName(MethodBase method)
    {
        string declaringType = method.DeclaringType?.FullName ?? "(unknown)";
        string parameters = string.Join(
            ", ",
            method.GetParameters().Select(parameter =>
                parameter.ParameterType.FullName ?? parameter.ParameterType.Name));
        return $"{declaringType}.{method.Name}({parameters})";
    }

    private static double Percentile(double[] sorted, double percentile)
    {
        if (sorted.Length == 0)
            return 0;

        int index = (int)Math.Ceiling(percentile * sorted.Length) - 1;
        index = Math.Clamp(index, 0, sorted.Length - 1);
        return sorted[index];
    }

    private sealed class MutableMethodMetric
    {
        public long Count;
        public long MainThreadCount;
        public long OtherThreadCount;
        public double TotalMs;
        public double MaxMs;
        public List<double> SamplesMs { get; } = new();

        public MethodMetricSnapshot ToSnapshot()
        {
            double[] sorted = SamplesMs.OrderBy(value => value).ToArray();
            return new MethodMetricSnapshot
            {
                Count = Count,
                MainThreadCount = MainThreadCount,
                OtherThreadCount = OtherThreadCount,
                TotalMs = Math.Round(TotalMs, 3),
                AverageMs = Math.Round(Count == 0 ? 0 : TotalMs / Count, 3),
                MaxMs = Math.Round(MaxMs, 3),
                P95Ms = Math.Round(Percentile(sorted, 0.95), 3)
            };
        }
    }
}

internal sealed class StartupReport
{
    public string Phase { get; set; } = "";
    public DateTimeOffset CapturedAt { get; set; }
    public string ProfilerVersion { get; set; } = "";
    public string XuatCoreVersion { get; set; } = "";
    public bool XuatCorePatched { get; set; }
    public int PatchedMethodCount { get; set; }
    public int MainThreadId { get; set; }
    public double? StartupToFirstUnityUpdateMs { get; set; }
    public int FrameSampleCount { get; set; }
    public double HitchThresholdMs { get; set; }
    public int HitchFrameCount { get; set; }
    public double FrameMaxMs { get; set; }
    public double FrameP95Ms { get; set; }
    public Dictionary<string, MethodMetricSnapshot> Methods { get; set; } = new();
    public string[] PatchFailures { get; set; } = Array.Empty<string>();
    public string[] Notes { get; set; } = Array.Empty<string>();
}

internal sealed class MethodMetricSnapshot
{
    public long Count { get; set; }
    public long MainThreadCount { get; set; }
    public long OtherThreadCount { get; set; }
    public double TotalMs { get; set; }
    public double AverageMs { get; set; }
    public double MaxMs { get; set; }
    public double P95Ms { get; set; }
}
