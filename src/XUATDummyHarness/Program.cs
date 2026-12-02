using System.Diagnostics;
using System.IO.Compression;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace ImaterialC.XUATDummyHarness;

internal static class Program
{
    private static readonly JsonSerializerOptions JsonOptions = new()
    {
        WriteIndented = true,
        DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull
    };

    private static int Main(string[] args)
    {
        try
        {
            BenchmarkOptions options = ParseArguments(args);
            return options.SelfTest ? RunSelfTest() : RunBenchmark(options);
        }
        catch (ArgumentException exception)
        {
            Console.Error.WriteLine("[ERROR] " + exception.Message);
            PrintUsage();
            return 2;
        }
        catch (Exception exception)
        {
            Console.Error.WriteLine("[FATAL] " + exception);
            return 1;
        }
    }

    private static int RunBenchmark(BenchmarkOptions options)
    {
        string? bepinexRoot = XuatConfigurationReader.DiscoverBepInExRoot(options.StartPath);
        if (bepinexRoot is null)
        {
            Console.Error.WriteLine("BepInEx could not be located from: " + Path.GetFullPath(options.StartPath));
            Console.Error.WriteLine("Pass --scan <BepInEx-root> or --repo <PriconneRe-TL-root-or-src>.");
            return 2;
        }

        XuatConfig config = XuatConfigurationReader.Load(bepinexRoot, options.Language);
        if (!Directory.Exists(config.TextDirectory))
        {
            Console.Error.WriteLine("Expected XUAT text directory was not found: " + config.TextDirectory);
            return 2;
        }

        Console.WriteLine("===============================================================");
        Console.WriteLine(" PriconneRe-TL - XUAT Offline Load & Runtime Benchmark");
        Console.WriteLine("===============================================================");
        Console.WriteLine("This tool does not launch the game, load Unity, or install a plugin.");
        Console.WriteLine("It measures file/regex workloads in a separate .NET 6 process.");
        Console.WriteLine();

        Console.WriteLine("[1/6] Reading XUAT configuration and scanning text assets...");
        long workingSetBefore = Process.GetCurrentProcess().WorkingSet64;
        long heapBefore = GC.GetTotalMemory(true);
        TextInventory textInventory = XuatTextScanner.Scan(config, options.RegexTimeoutMs);
        long heapAfter = GC.GetTotalMemory(false);
        long workingSetAfter = Process.GetCurrentProcess().WorkingSet64;

        Console.WriteLine("[2/6] Enumerating texture assets and archive entries...");
        TextureInventory textureInventory = TextureScanner.Scan(config.TextureDirectory);

        PrintConfiguration(config, options);
        PrintInventory(config, textInventory, textureInventory, options.IncludeDump);

        TextLoadReport textLoad = BuildTextLoadReport(
            textInventory,
            workingSetBefore,
            workingSetAfter,
            heapBefore,
            heapAfter);

        RegexRecursionReport recursion = RuntimeRegexSimulator.BuildTheoreticalReport(
            textInventory,
            config.MaxTextParserRecursion);

        Console.WriteLine("[3/6] Building regex recursion and lookup-cost model...");
        PrintRegexAudit(textInventory.Issues, options.ShowAllLint);
        PrintRecursionReport(recursion);

        Console.WriteLine("[4/6] Benchmarking text parsing, regex compilation, and retained data...");
        PrintTextLoadReport(textLoad);

        Console.WriteLine("[5/6] Benchmarking texture enumeration, SHA1, whole-file CRC32, IHDR CRC32, and memory retention...");
        var textureReports = new Dictionary<string, TextureBenchmarkReport>(StringComparer.OrdinalIgnoreCase);

        if (options.Mode is "both" or "client")
        {
            TextureProfile client = TextureScanner.BuildProfile(textureInventory, "Client", options.IncludeDump);
            TextureBenchmarkReport clientReport = TextureScanner.Benchmark(
                client, config, options.TextureIo, options.TextureSamples);
            clientReport.EnumerationMs = textureInventory.EnumerationMs;
            textureReports["client"] = clientReport;
        }

        if (options.Mode is "both" or "master")
        {
            TextureProfile master = TextureScanner.BuildProfile(textureInventory, "Master", options.IncludeDump);
            TextureBenchmarkReport masterReport = TextureScanner.Benchmark(
                master, config, options.TextureIo, options.TextureSamples);
            masterReport.EnumerationMs = textureInventory.EnumerationMs;
            textureReports["master"] = masterReport;
        }

        PrintTextureReports(textureReports, config, options, textLoad.TotalTextStartupMs);

        Console.WriteLine("[6/6] Simulating runtime cache misses and profiling the slowest rules...");
        RuntimeRegexReport runtime = RuntimeRegexSimulator.Benchmark(
            textInventory,
            config,
            options.RuntimeSamples,
            options.ProfileRules,
            options.RegexTimeoutMs);
        PrintRuntimeReport(runtime);

        List<LintIssue> textureIssues = textureReports.Values
            .SelectMany(report => report.Findings.Select(finding => new LintIssue
            {
                Severity = finding.Severity,
                Code = finding.Code,
                File = finding.File,
                Line = 0,
                Message = finding.Message,
                SuggestedFix = "Check the filename hash suffix and PNG data. No source image was modified."
            }))
            .ToList();

        var report = new BenchmarkReport
        {
            CapturedAt = DateTimeOffset.Now,
            Runtime = System.Runtime.InteropServices.RuntimeInformation.FrameworkDescription,
            RuntimeVersion = Environment.Version.ToString(),
            ProcessArchitecture = System.Runtime.InteropServices.RuntimeInformation.ProcessArchitecture.ToString(),
            OperatingSystem = System.Runtime.InteropServices.RuntimeInformation.OSDescription,
            BepInExRoot = bepinexRoot,
            TextDirectory = config.TextDirectory,
            TextureDirectory = config.TextureDirectory,
            Config = config,
            TextStartup = textLoad,
            TextureInventory = textureInventory,
            TextureStartup = textureReports,
            CombinedEstimatedAssetProcessingMs = textureReports.ToDictionary(
                pair => pair.Key,
                pair => textLoad.TotalTextStartupMs + pair.Value.EstimatedStartupMs,
                StringComparer.OrdinalIgnoreCase),
            RecursionTheory = recursion,
            RuntimeRegex = runtime,
            RegexIssues = textInventory.Issues,
            TextureIssues = textureIssues,
            Notes = new[]
            {
                "The source text is loaded into static dictionaries and regex rules are compiled during XUAT startup. The raw line count is not multiplied by every regex rule at startup.",
                "Regular and split regex matching occurs during runtime lookups when static translation lookup does not resolve a text. Split regex captures can be sent through recursive parsing until MaxTextParserRecursion is reached.",
                "The theoretical recursion table is an upper-bound model. Actual branch counts depend on which split regex matches and which captured fragments are already translated.",
                "Client profile excludes PNG files directly under the Texture root. Master profile includes those root datamine PNGs. ZIP-contained PNGs are reported separately and included when XUAT can discover the archive.",
                "XUAT checks the SHA1 digest truncated to 10 hexadecimal characters. The benchmark also verifies the PNG signature, calculates whole-file CRC32, checks IHDR CRC32, and records actual file sizes.",
                "XUAT itself does not compare image file size against a CDN manifest. File size, whole-file CRC32 and IHDR CRC32 are recorded as diagnostics; matching the filename original hash is what identifies an unmodified datamine image.",
                "Memory retention is estimated from XUAT CacheTexturesInMemory and LoadUnmodifiedTextures settings. It is not the Unity native texture/GPU allocation size.",
                "Settings sidecars, UI resize commands, and plugin-specific translation caches are inventoried separately. Plugin regex counts are not merged into the core cache recursion simulation because XUAT maintains separate plugin caches.",
                "This offline benchmark cannot measure Unity texture decoding, IL2CPP interop, GPU upload, Unity main-thread scheduling, or the live game's first-frame stall."
            }
        };

        string timestamp = DateTime.Now.ToString("yyyyMMdd-HHmmss");
        string exportPath = options.ExportPath ??
            Path.Combine(Environment.CurrentDirectory, "benchmark_results", "xuat-benchmark-" + timestamp + ".json");
        string resolverPath = options.ResolverPath ??
            Path.Combine(Environment.CurrentDirectory, "benchmark_results", "regex-resolver-latest.txt");

        WriteReport(report, exportPath);
        WriteResolver(textInventory.Issues, resolverPath);
        Console.WriteLine();
        Console.WriteLine("[OK] Benchmark JSON saved: " + Path.GetFullPath(exportPath));
        Console.WriteLine("[OK] Regex resolver saved: " + Path.GetFullPath(resolverPath));
        Console.WriteLine("[OK] Regex resolver JSON saved: " + Path.GetFullPath(Path.ChangeExtension(resolverPath, ".json")));

        if (!string.IsNullOrWhiteSpace(options.ComparePath))
            CompareAgainstBaseline(report, options.ComparePath);

        return 0;
    }

    private static TextLoadReport BuildTextLoadReport(
        TextInventory inventory,
        long workingSetBefore,
        long workingSetAfter,
        long heapBefore,
        long heapAfter)
    {
        long estimatedHeapBytes = 0;
        foreach (var pair in inventory.StaticEntries)
        {
            estimatedHeapBytes += (pair.Key.Length + pair.Value.Length) * 2L + 112L;
        }

        estimatedHeapBytes += (inventory.RegularRules.Count + inventory.SplitRules.Count) * 4096L;
        estimatedHeapBytes += inventory.PluginCaches.Sum(cache => cache.EstimatedManagedHeapBytes);
        estimatedHeapBytes += inventory.AuxiliaryBytes * 2L + inventory.AuxiliarySources.Count(source => source.Exists) * 128L;

        long pluginCacheBytes = inventory.PluginCaches.Sum(cache => cache.TotalBytes);
        double pluginRegexCompileMs = inventory.PluginCaches.Sum(cache => cache.RegexCompileMs);

        return new TextLoadReport
        {
            TextFilesLoaded = inventory.TextFiles.Count,
            ZipFilesLoaded = inventory.ZipFiles.Count,
            TranslationSourceEntries = inventory.Sources.Count,
            LinesRead = inventory.RawLines,
            StaticEntries = inventory.StaticEntriesTotal,
            UniqueStaticEntries = inventory.StaticEntries.Count,
            DuplicateStaticEntries = inventory.StaticDuplicates,
            RegularRegexRules = inventory.RegularRules.Count,
            SplitRegexRules = inventory.SplitRules.Count,
            CoreTextBytes = inventory.TotalSourceBytes,
            PluginCacheBytes = pluginCacheBytes,
            AuxiliaryDiskSourceBytes = inventory.AuxiliarySources.Where(source => source.Exists && !source.IsZipEntry).Sum(source => source.SizeBytes),
            TotalTextBytes = inventory.TotalSourceBytes +
                inventory.AuxiliarySources.Where(source => source.Exists && !source.IsZipEntry).Sum(source => source.SizeBytes) +
                pluginCacheBytes,
            AuxiliarySourceCount = inventory.AuxiliarySources.Count(source => source.Exists),
            AuxiliaryLines = inventory.AuxiliaryLines,
            AuxiliaryBytes = inventory.AuxiliaryBytes,
            PluginCacheCount = inventory.PluginCaches.Count,
            PluginCacheLines = inventory.PluginCaches.Sum(cache => cache.RawLines),
            PluginCacheRegexRules = inventory.PluginCaches.Sum(cache => cache.RegularRegexRules + cache.SplitRegexRules),
            PluginRegexCompileMs = pluginRegexCompileMs,
            TotalRegexCompileMs = inventory.RegexCompileMs + pluginRegexCompileMs,
            DiskReadAndParseMs = Math.Max(0, inventory.ReadParseCompileMs - inventory.RegexCompileMs - pluginRegexCompileMs),
            RegexCompileMs = inventory.RegexCompileMs,
            TotalTextStartupMs = inventory.ReadParseCompileMs,
            ActualManagedHeapDeltaMb = Math.Max(0, heapAfter - heapBefore) / (1024.0 * 1024.0),
            ActualWorkingSetDeltaMb = Math.Max(0, workingSetAfter - workingSetBefore) / (1024.0 * 1024.0),
            EstimatedManagedHeapMb = estimatedHeapBytes / (1024.0 * 1024.0)
        };
    }

    private static void PrintConfiguration(XuatConfig config, BenchmarkOptions options)
    {
        PrintHeader("1. BEPINEX AND XUAT CONFIGURATION");
        PrintRow("BepInEx root", config.BepInExRoot);
        PrintRow("XUAT config", config.IniPath ?? "(not found; defaults are in effect)");
        PrintRow("Text directory", config.TextDirectory);
        PrintRow("Texture directory", config.TextureDirectory);
        PrintRow("Language", config.Language);
        PrintRow("MaxTextParserRecursion", config.MaxTextParserRecursion.ToString());
        PrintRow("EnableTranslationScoping", config.EnableTranslationScoping.ToString());
        PrintRow("CacheRegexLookups", config.CacheRegexLookups.ToString());
        PrintRow("CacheRegexPatternResults", config.CacheRegexPatternResults.ToString());
        PrintRow("CacheTexturesInMemory", config.CacheTexturesInMemory.ToString());
        PrintRow("LoadUnmodifiedTextures", config.LoadUnmodifiedTextures.ToString());
        PrintRow("TextureHashGenerationStrategy", config.TextureHashGenerationStrategy);
        PrintRow("TextureHashDataPattern", config.TextureHashDataPattern);
        PrintRow("Texture mode / IO", options.Mode + " / " + options.TextureIo);
        PrintRow("Regex timeout", options.RegexTimeoutMs + " ms");
    }

    private static void PrintInventory(
        XuatConfig config,
        TextInventory text,
        TextureInventory texture,
        bool includeDump)
    {
        PrintHeader("2. ASSET INVENTORY - TEXT AND TEXTURES");

        Console.WriteLine("  [TEXT - XUAT translation files]");
        PrintRow("TXT files", FormatNumber(text.TextFiles.Count));
        PrintRow("ZIP files", FormatNumber(text.ZipFiles.Count));
        PrintRow("Text entries inside ZIP", FormatNumber(text.Sources.Count(source => source.IsZipEntry)));
        PrintRow("Core TXT and ZIP source bytes", FormatBytes(text.TotalSourceBytes));
        PrintRow("Auxiliary decoded bytes (ZIP entries included)", FormatBytes(text.AuxiliaryBytes));
        PrintRow("Auxiliary loose source bytes", FormatBytes(text.AuxiliarySources.Where(source => source.Exists && !source.IsZipEntry).Sum(source => source.SizeBytes)));
        PrintRow("Plugin cache source bytes", FormatBytes(text.PluginCaches.Sum(cache => cache.TotalBytes)));
        PrintRow("Raw text lines", FormatNumber(text.RawLines));
        PrintRow("Blank / comment / directive lines",
            $"{FormatNumber(text.BlankLines)} / {FormatNumber(text.CommentLines)} / {FormatNumber(text.DirectiveLines)}");
        PrintRow("Static entries", $"{FormatNumber(text.StaticEntries.Count)} unique / {FormatNumber(text.StaticEntriesTotal)} total");
        PrintRow("Duplicate static keys", FormatNumber(text.StaticDuplicates));
        PrintRow("Regular regex (r:)", FormatNumber(text.RegularRules.Count));
        PrintRow("Split regex (sr:)", FormatNumber(text.SplitRules.Count));
        PrintRow("Regex rules before deduplication", FormatNumber(text.RegexRulesFound));
        PrintRow("Duplicate regex rules", FormatNumber(text.DuplicateRegexRules));

        Console.WriteLine();
        Console.WriteLine("  [AUXILIARY XUAT TEXT LOADERS]");
        var settingSources = text.AuxiliarySources
            .Where(source => source.Kind is "Substitution" or "Preprocessor" or "Postprocessor")
            .ToArray();
        PrintRow("Settings sidecars (existing / missing)",
            $"{settingSources.Count(source => source.Exists)} / {settingSources.Count(source => !source.Exists)}");
        PrintRow("Settings sidecar lines",
            FormatNumber(settingSources.Sum(source => source.LineCount)));
        var resizeSources = text.AuxiliarySources
            .Where(source => source.Kind == "UIResize")
            .ToArray();
        PrintRow("UI resize sources (loose / ZIP entries)",
            $"{resizeSources.Count(source => !source.IsZipEntry)} / {resizeSources.Count(source => source.IsZipEntry)}");
        PrintRow("UI resize lines", FormatNumber(resizeSources.Sum(source => source.LineCount)));
        PrintRow("Plugin translation caches", FormatNumber(text.PluginCaches.Count));
        PrintRow("Plugin cache lines", FormatNumber(text.PluginCaches.Sum(cache => cache.RawLines)));
        PrintRow("Plugin cache regex rules",
            $"{FormatNumber(text.PluginCaches.Sum(cache => cache.RegularRegexRules))} r: / " +
            $"{FormatNumber(text.PluginCaches.Sum(cache => cache.SplitRegexRules))} sr:");
        foreach (PluginCacheSummary plugin in text.PluginCaches.OrderBy(item => item.Name, StringComparer.OrdinalIgnoreCase))
        {
            Console.WriteLine(
                $"    {plugin.Name}: {plugin.TextFiles:N0} TXT / {plugin.ZipFiles:N0} ZIP, " +
                $"{plugin.RawLines:N0} lines, {plugin.RegularRegexRules:N0} r:, " +
                $"{plugin.SplitRegexRules:N0} sr:, {FormatBytes(plugin.TotalBytes)}");
        }

        Console.WriteLine();
        Console.WriteLine("  [TEXTURE - Texture directory layout]");
        PrintRow("Root PNGs (Master datamine)", $"{FormatNumber(texture.RootPngs.Count)} files / {FormatBytes(texture.RootPngs.Sum(item => item.SizeBytes))}");
        PrintRow("Subfolder PNGs (Client active)", $"{FormatNumber(texture.SubfolderPngs.Count(item => !item.Location.Contains("archive", StringComparison.OrdinalIgnoreCase)))} files / {FormatBytes(texture.SubfolderPngs.Where(item => !item.Location.Contains("archive", StringComparison.OrdinalIgnoreCase)).Sum(item => item.SizeBytes))}");
        PrintRow("PNG entries inside ZIP files", $"{FormatNumber(texture.ArchivePngEntries)} entries / {FormatBytes(texture.ArchivePngBytes)}");
        PrintRow("[Dump] PNGs", $"{FormatNumber(texture.DumpPngs.Count)} files / {FormatBytes(texture.DumpPngs.Sum(item => item.SizeBytes))}");
        PrintRow("ZIP archives", FormatNumber(texture.ZipFiles.Count));
        PrintRow("Other files (root / subfolders)",
            $"{FormatNumber(texture.OtherFilesRoot)} / {FormatNumber(texture.OtherFilesSubfolders)}");
        PrintRow("Metadata enumeration", $"{texture.EnumerationMs:F2} ms");

        TextureProfile client = TextureScanner.BuildProfile(texture, "Client", includeDump);
        TextureProfile master = TextureScanner.BuildProfile(texture, "Master", includeDump);
        Console.WriteLine();
        Console.WriteLine("  [CLIENT VS MASTER - PROFILE COUNTS]");
        PrintRow("Client active profile",
            $"{FormatNumber(client.Entries.Count)} PNG / {FormatBytes(client.Entries.Sum(item => item.SizeBytes))}");
        PrintRow("Client excluded root datamine",
            $"{FormatNumber(client.RootDatamineExcludedCount)} PNG / {FormatBytes(client.RootDatamineExcludedBytes)}");
        PrintRow("Master active profile",
            $"{FormatNumber(master.Entries.Count)} PNG / {FormatBytes(master.Entries.Sum(item => item.SizeBytes))}");
        PrintRow("Dump folders in Client", includeDump ? "Yes" : "No (Master always includes [Dump])");
        if (texture.Errors.Count > 0)
        {
            Console.WriteLine();
            Console.WriteLine("  [Texture enumeration errors]");
            foreach (string error in texture.Errors.Take(10))
                Console.WriteLine("    - " + error);
            if (texture.Errors.Count > 10)
                Console.WriteLine("    ... and " + (texture.Errors.Count - 10) + " more.");
        }
    }

    private static void PrintRegexAudit(List<LintIssue> issues, bool showAll)
    {
        PrintHeader("3. REGEX SYNTAX AUDIT AND RESOLVER");
        int errors = issues.Count(issue => issue.Severity == "ERROR");
        int warnings = issues.Count(issue => issue.Severity == "WARNING");
        int info = issues.Count(issue => issue.Severity == "INFO");
        Console.WriteLine($"  Findings: {errors} ERROR | {warnings} WARNING | {info} INFO");

        foreach (var group in issues.GroupBy(issue => (issue.Severity, issue.Code))
                     .OrderBy(group => SeverityOrder(group.Key.Severity))
                     .ThenByDescending(group => group.Count()))
        {
            Console.WriteLine($"    [{group.Key.Severity,-7}] {group.Key.Code,-38} {group.Count(),6:N0}");
        }

        int errorLimit = showAll ? errors : Math.Min(20, errors);
        int warningLimit = showAll ? warnings : Math.Min(15, warnings);
        foreach (string severity in new[] { "ERROR", "WARNING" })
        {
            List<LintIssue> selected = issues
                .Where(issue => issue.Severity == severity)
                .OrderBy(issue => issue.File, StringComparer.OrdinalIgnoreCase)
                .ThenBy(issue => issue.Line)
                .Take(severity == "ERROR" ? errorLimit : warningLimit)
                .ToList();

            if (selected.Count == 0)
                continue;

            Console.WriteLine();
            Console.WriteLine("  [" + severity + "]");
            foreach (LintIssue issue in selected)
            {
                Console.WriteLine($"    [{issue.Code}] {issue.File}:{issue.Line}");
                Console.WriteLine("      " + issue.Message);
                if (!string.IsNullOrWhiteSpace(issue.Snippet))
                    Console.WriteLine("      Pattern: " + issue.Snippet);
                if (!string.IsNullOrWhiteSpace(issue.SuggestedFix))
                    Console.WriteLine("      Suggested fix: " + issue.SuggestedFix);
                if (issue.PatternOffset.HasValue)
                    Console.WriteLine("      Pattern offset: " + issue.PatternOffset.Value);
            }

            int total = issues.Count(issue => issue.Severity == severity);
            if (selected.Count < total)
                Console.WriteLine("    ... " + (total - selected.Count) + " more. Use --show-all-lint or open the resolver report.");
        }
    }

    private static void PrintRecursionReport(RegexRecursionReport report)
    {
        PrintHeader("4. REGEX RECURSION AND THEORETICAL EVALUATION MODEL");
        PrintRow("Regular regex rules (r:)", FormatNumber(report.RegularRuleCount));
        PrintRow("Split regex rules (sr:)", FormatNumber(report.SplitRuleCount));
        PrintRow("Regex evaluations per unresolved pass",
            FormatNumber(report.RegexEvaluationsPerUnresolvedPassUpperBound));
        PrintRow("MaxTextParserRecursion", report.MaxTextParserRecursion.ToString());
        PrintRow("Average translatable sr: groups", report.AverageTranslatableCaptureGroups.ToString());
        PrintRow("Maximum translatable sr: groups", report.MaximumTranslatableCaptureGroups.ToString());
        PrintRow("Capture group distribution",
            report.SplitCaptureGroupDistribution.Count == 0
                ? "(none)"
                : string.Join(", ", report.SplitCaptureGroupDistribution.Select(pair => pair.Key + " groups: " + pair.Value + " rule(s)")));

        Console.WriteLine();
        long totalUpperBound = report.TheoreticalLevels.Aggregate(0L, (sum, level) =>
            sum > long.MaxValue - level.TotalRegexEvaluationsUpperBound
                ? long.MaxValue
                : sum + level.TotalRegexEvaluationsUpperBound);
        PrintRow("Total theoretical regex evaluations (upper bound)", FormatNumber(totalUpperBound));
        Console.WriteLine();
        Console.WriteLine("  Depth | Text parts (upper bound) | r: evaluations | sr: evaluations | Total evaluations");
        Console.WriteLine("  ------+--------------------------+----------------+-----------------+------------------");
        foreach (RecursionLevelEstimate level in report.TheoreticalLevels)
        {
            Console.WriteLine(
                $"  {level.ParserDepth,5} | {level.TextPartsAtDepth,24:N0} | " +
                $"{level.RegularRegexEvaluations,14:N0} | {level.SplitRegexEvaluationsUpperBound,15:N0} | " +
                $"{level.TotalRegexEvaluationsUpperBound,16:N0}");
        }

        Console.WriteLine();
        Console.WriteLine("  " + report.ModelNote);
    }

    private static void PrintTextLoadReport(TextLoadReport report)
    {
        PrintHeader("5. TEXT STARTUP AND IN-MEMORY ESTIMATE");
        PrintRow("Read + parse time", $"{report.DiskReadAndParseMs:F2} ms");
        PrintRow("Core regex compilation time", $"{report.RegexCompileMs:F2} ms");
        PrintRow("Plugin regex compilation time", $"{report.PluginRegexCompileMs:F2} ms");
        PrintRow("All regex compilation time", $"{report.TotalRegexCompileMs:F2} ms");
        PrintRow("Total text scan + compile", $"{report.TotalTextStartupMs:F2} ms");
        PrintRow("Estimated managed heap retained", $"{report.EstimatedManagedHeapMb:F2} MiB");
        PrintRow("Harness managed heap delta", $"{report.ActualManagedHeapDeltaMb:F2} MiB");
        PrintRow("Harness working-set delta", $"{report.ActualWorkingSetDeltaMb:F2} MiB");
        PrintRow("Loaded text sources", FormatNumber(report.TranslationSourceEntries));
        PrintRow("Total text + sidecar + plugin bytes", FormatBytes(report.TotalTextBytes));
        PrintRow("Settings + UI resize auxiliary sources", FormatNumber(report.AuxiliarySourceCount));
        PrintRow("Settings + UI resize auxiliary lines", FormatNumber(report.AuxiliaryLines));
        PrintRow("Plugin translation caches", FormatNumber(report.PluginCacheCount));
        PrintRow("Plugin cache lines / regex rules",
            $"{FormatNumber(report.PluginCacheLines)} / {FormatNumber(report.PluginCacheRegexRules)}");
    }

    private static void PrintTextureReports(
        Dictionary<string, TextureBenchmarkReport> reports,
        XuatConfig config,
        BenchmarkOptions options,
        double textScanMs)
    {
        PrintHeader("6. TEXTURE LOAD, HASH VALIDATION, AND MEMORY RETENTION");
        Console.WriteLine("  Mode   | PNG count | Total size | Enum ms | Index ms | CRC+SHA1 ms | Est. load ms");
        Console.WriteLine("  -------+-----------+------------+---------+----------+-------------+-------------");
        foreach (TextureBenchmarkReport report in reports.Values.OrderBy(item => item.Mode, StringComparer.OrdinalIgnoreCase))
        {
            Console.WriteLine(
                $"  {report.Mode,-6} | {report.PngCount,9:N0} | {FormatBytes(report.TotalBytes),10} | " +
                $"{report.EnumerationMs,7:F2} | {report.FilenameIndexMs,8:F2} | " +
                $"{report.EstimatedDiskReadCrcSha1Ms,11:F2} | {report.EstimatedStartupMs,11:F2}");
        }

        foreach (TextureBenchmarkReport report in reports.Values.OrderBy(item => item.Mode, StringComparer.OrdinalIgnoreCase))
        {
            Console.WriteLine();
            Console.WriteLine("  [" + report.Mode + " texture details]");
            PrintRow("Hash format 1 / 2 / no-hash / invalid",
                $"{report.OneHashCount:N0} / {report.TwoHashCount:N0} / {report.NoHashCount:N0} / {report.InvalidHashFormatCount:N0}");
            PrintRow("Duplicate lookup keys", FormatNumber(report.DuplicateLookupKeys));
            PrintRow("IO mode", report.IoMode);
            PrintRow("Sampled files / bytes", $"{report.SampledFiles:N0} / {FormatBytes(report.SampledBytes)}");
            PrintRow("Unmodified (original hash matches)",
                report.HashClassificationAvailable
                    ? $"{report.EstimatedUnmodifiedFiles:N0} files / {FormatBytes(report.EstimatedUnmodifiedBytes)}"
                    : "Not measured (SHA1 verification skipped)");
            PrintRow("Modified (original hash differs)",
                report.HashClassificationAvailable
                    ? $"{report.EstimatedModifiedFiles:N0} files / {FormatBytes(report.EstimatedModifiedBytes)}"
                    : "Not measured (SHA1 verification skipped)");
            PrintRow("PNG signature / IHDR CRC failures", FormatNumber(report.SampledCorruptPngs));
            PrintRow("SHA1 mismatch sample count", FormatNumber(report.SampledHashMismatches));
            PrintRow("1-hash size records checked", FormatNumber(report.OneHashFilesChecked));
            PrintRow("1-hash file size min / avg / max",
                $"{FormatBytes(report.OneHashMinSizeBytes)} / {FormatBytes((long)report.OneHashAverageSizeBytes)} / {FormatBytes(report.OneHashMaxSizeBytes)}");
            PrintRow("Per-file full CRC32 validations", FormatNumber(report.HashValidations.Count));
            PrintRow("Estimated retained memory",
                !report.HashClassificationAvailable
                    ? "Not measurable without image hash verification"
                    : config.CacheTexturesInMemory
                        ? FormatBytes(report.EstimatedRetainedMemoryBytes)
                        : "0 bytes (CacheTexturesInMemory=False; lazy source retention)");
            PrintRow("Largest temporary image sample", FormatBytes(report.PeakTemporaryFileBytes));
            PrintRow("Sample read throughput", $"{report.SampledReadThroughputMbPerSec:F2} MiB/s");
            PrintRow("Harness working-set delta", $"{report.ActualProcessWorkingSetDeltaMb:F2} MiB");

            if (report.Errors.Count > 0)
            {
                Console.WriteLine("  Read errors:");
                foreach (string error in report.Errors.Take(5))
                    Console.WriteLine("    - " + error);
            }

            foreach (TextureSampleFinding finding in report.Findings.Take(10))
                Console.WriteLine($"    [{finding.Severity}] {finding.Code}: {finding.File} - {finding.Message}");
        }

        Console.WriteLine();
        Console.WriteLine("  [Combined offline asset-processing estimates]");
        foreach (var pair in reports.OrderBy(pair => pair.Key, StringComparer.OrdinalIgnoreCase))
        {
            double combined = textScanMs + pair.Value.EstimatedStartupMs;
            Console.WriteLine($"    {pair.Key,-8}: {combined:F2} ms (text {textScanMs:F2} + texture {pair.Value.EstimatedStartupMs:F2})");
        }
        Console.WriteLine("  Notes: Master always includes [Dump]; Client excludes it unless --include-dump is used. CRC32 is recorded for the whole PNG file and for the IHDR chunk. File size is recorded; XUAT's unmodified-image decision is based on its original-hash comparison, not a CDN size lookup.");
    }

    private static void PrintRuntimeReport(RuntimeRegexReport report)
    {
        PrintHeader("7. RUNTIME LOOKUP MISS SIMULATION");
        PrintRow("Cache-miss samples", FormatNumber(report.SamplesTested));
        PrintRow("Repository JP samples (root static bypass)", FormatNumber(report.RealRepositorySamplesTested));
        PrintRow("Average / p95 / max miss time",
            $"{report.AverageMissMs:F4} / {report.P95MissMs:F4} / {report.MaxMissMs:F4} ms");
        PrintRow("Average regex evaluations per miss", report.AverageRegexEvaluationsPerMiss.ToString("F2"));
        PrintRow("Average r: checks per miss", report.AverageRChecksPerMiss.ToString("F2"));
        PrintRow("Average sr: checks per miss", report.AverageSrChecksPerMiss.ToString("F2"));
        PrintRow("Average recursive passes per miss", report.AveragePassesPerMiss.ToString("F2"));
        PrintRow("Samples reaching recursion limit", FormatNumber(report.MaxRecursionGuardHits));
        PrintRow("Regex timeout events", FormatNumber(report.RegexTimeoutCount));
        PrintRow("Simulation-truncated samples", FormatNumber(report.SimulationTruncatedCount));
        PrintRow("Slow rules profiled / skipped", FormatNumber(report.RulesProfiled) + " / " + FormatNumber(report.RulesSkipped));

        if (report.MissDepthHistogram.Count > 0)
            PrintRow("Cache miss depth histogram", FormatHistogram(report.MissDepthHistogram));
        if (report.RepositoryDepthHistogram.Count > 0)
            PrintRow("JP text depth histogram", FormatHistogram(report.RepositoryDepthHistogram));

        if (report.SampleRecursionChains.Count > 0)
        {
            Console.WriteLine("  Split chains:");
            foreach (string chain in report.SampleRecursionChains.Take(5))
                Console.WriteLine("    " + chain);
        }

        if (report.SlowestRules.Count > 0)
        {
            Console.WriteLine();
            Console.WriteLine("  [Top 10 slowest regex rules - milliseconds per 1,000 samples]");
            foreach (SlowRegexRule rule in report.SlowestRules)
            {
                Console.WriteLine(
                    $"    [{rule.Kind}:] {rule.MsPerThousandSamples,9:F3} ms | " +
                    $"{rule.File}:{rule.Line} | timeouts={rule.TimeoutCount}");
                Console.WriteLine("      " + rule.PatternPreview);
                if (rule.Risks.Count > 0)
                    Console.WriteLine("      Risks: " + string.Join(", ", rule.Risks));
            }
        }
    }

    private static void WriteResolver(List<LintIssue> issues, string requestedPath)
    {
        string txtPath = Path.GetExtension(requestedPath).Equals(".json", StringComparison.OrdinalIgnoreCase)
            ? Path.ChangeExtension(requestedPath, ".txt")
            : requestedPath;
        string jsonPath = Path.ChangeExtension(txtPath, ".json");

        Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(txtPath))!);
        List<LintIssue> ordered = issues
            .OrderBy(issue => SeverityOrder(issue.Severity))
            .ThenBy(issue => issue.File, StringComparer.OrdinalIgnoreCase)
            .ThenBy(issue => issue.Line)
            .ToList();

        var lines = new List<string>
        {
            "XUAT REGEX RESOLVER",
            "==================",
            "This report is diagnostic only. It never edits translation source files.",
            $"Generated: {DateTimeOffset.Now:O}",
            $"Findings: {ordered.Count} total | {ordered.Count(issue => issue.Severity == "ERROR")} errors | " +
            $"{ordered.Count(issue => issue.Severity == "WARNING")} warnings | " +
            $"{ordered.Count(issue => issue.Severity == "INFO")} info",
            ""
        };

        foreach (LintIssue issue in ordered)
        {
            lines.Add($"[{issue.Severity}] [{issue.Code}] {issue.File}:{issue.Line}");
            lines.Add("  " + issue.Message);
            if (!string.IsNullOrWhiteSpace(issue.Snippet))
                lines.Add("  Source: " + issue.Snippet);
            if (!string.IsNullOrWhiteSpace(issue.SuggestedFix))
                lines.Add("  Suggested fix: " + issue.SuggestedFix);
            if (issue.PatternOffset.HasValue)
                lines.Add("  Pattern offset: " + issue.PatternOffset.Value);
            lines.Add("");
        }

        File.WriteAllLines(txtPath, lines, new UTF8Encoding(false));
        File.WriteAllText(jsonPath, JsonSerializer.Serialize(ordered, JsonOptions), new UTF8Encoding(false));
    }

    private static void WriteReport(BenchmarkReport report, string path)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(path))!);
        File.WriteAllText(path, JsonSerializer.Serialize(report, JsonOptions), new UTF8Encoding(false));
    }

    private static void CompareAgainstBaseline(BenchmarkReport report, string baselinePath)
    {
        if (!File.Exists(baselinePath))
        {
            Console.WriteLine("[WARNING] Baseline JSON not found: " + baselinePath);
            return;
        }

        BenchmarkReport? baseline = JsonSerializer.Deserialize<BenchmarkReport>(
            File.ReadAllText(baselinePath),
            JsonOptions);

        if (baseline is null)
        {
            Console.WriteLine("[WARNING] Baseline JSON could not be parsed.");
            return;
        }

        PrintHeader("8. COMPARISON AGAINST BASELINE");
        PrintDelta("Text scan + compile", report.TextStartup.TotalTextStartupMs, baseline.TextStartup.TotalTextStartupMs, "ms");

        foreach (string mode in report.TextureStartup.Keys)
        {
            if (baseline.TextureStartup.TryGetValue(mode, out TextureBenchmarkReport? previous))
                PrintDelta(mode + " texture estimate", report.TextureStartup[mode].EstimatedStartupMs, previous.EstimatedStartupMs, "ms");
        }
    }

    private static void PrintDelta(string label, double current, double previous, string unit)
    {
        double delta = current - previous;
        double percent = previous == 0 ? 0 : delta / previous * 100.0;
        string sign = delta >= 0 ? "+" : "";
        Console.WriteLine($"  {label,-28}: {previous,10:F2} -> {current,10:F2} {unit} ({sign}{delta:F2}, {sign}{percent:F1}%)");
    }

    private static int RunSelfTest()
    {
        string temporaryRoot = Path.Combine(Path.GetTempPath(), "XUAT-Dummy-" + Guid.NewGuid().ToString("N"));
        string bepinexRoot = Path.Combine(temporaryRoot, "BepInEx");
        string textDir = Path.Combine(bepinexRoot, "Translation", "en", "Text");
        string textureDir = Path.Combine(bepinexRoot, "Translation", "en", "Texture");

        try
        {
            Directory.CreateDirectory(Path.Combine(bepinexRoot, "config"));
            Directory.CreateDirectory(textDir);
            Directory.CreateDirectory(Path.Combine(textureDir, "Client"));
            Directory.CreateDirectory(Path.Combine(textureDir, "[Dump]"));

            string ini = string.Join(Environment.NewLine, new[]
            {
                "[General]",
                "Language=en",
                "",
                "[Files]",
                @"Directory=Translation\{Lang}\Text",
                @"OutputFile=Translation\{Lang}\Text\_AutoGeneratedTranslations.txt",
                "",
                "[Behaviour]",
                "MaxTextParserRecursion=3",
                "",
                "[Texture]",
                @"TextureDirectory=Translation\{Lang}\Texture",
                "EnableTextureTranslation=True",
                "LoadUnmodifiedTextures=False",
                "CacheTexturesInMemory=True"
            });
            File.WriteAllText(Path.Combine(bepinexRoot, "config", "AutoTranslatorConfig.ini"), ini);

            string mainText = string.Join(Environment.NewLine, new[]
            {
                "r:(a+)+$=nested",
                "sr:(left)(right)=$1$2",
                "sr:plain=value",
                "r:[a-z=invalid",
                "r:^$=empty",
                "r:duplicate=first",
                "r:duplicate=second"
            });
            File.WriteAllText(Path.Combine(textDir, "_AutoGeneratedTranslations.txt"), mainText);
            File.WriteAllText(Path.Combine(textDir, "extra.txt"), "r:extra=value");
            File.WriteAllText(Path.Combine(textDir, "_Substitutions.txt"), "source-a=target-a\nsource-b=target-b");
            File.WriteAllText(Path.Combine(textDir, "_Preprocessors.txt"), "preprocessor-key=preprocessor-value");
            File.WriteAllText(Path.Combine(textDir, "_Postprocessors.txt"), "postprocessor-key=postprocessor-value");
            File.WriteAllText(Path.Combine(textDir, "resizer.txt"), "resize-key=resize-value");

            string pluginDirectory = Path.Combine(textDir, "plugins", "plugin-dummy");
            Directory.CreateDirectory(pluginDirectory);
            File.WriteAllText(Path.Combine(pluginDirectory, "plugin-translations.txt"), "r:plugin-pattern=plugin-value");

            string textZip = Path.Combine(textDir, "rules.zip");
            using (ZipArchive archive = ZipFile.Open(textZip, ZipArchiveMode.Create))
            {
                ZipArchiveEntry entry = archive.CreateEntry("nested/zip-rules.txt");
                using (var writer = new StreamWriter(entry.Open(), new UTF8Encoding(false)))
                {
                    writer.WriteLine("r:zip-pattern=value");
                }

                ZipArchiveEntry resizeEntry = archive.CreateEntry("nested/resizer.txt");
                using (var resizeWriter = new StreamWriter(resizeEntry.Open(), new UTF8Encoding(false)))
                {
                    resizeWriter.WriteLine("resize-zip-a=value");
                    resizeWriter.WriteLine("resize-zip-b=value");
                }
            }

            byte[] rootPng = CreateMinimalPng(64, 64);
            string rootHash = ComputeXuatHash(rootPng);
            File.WriteAllBytes(Path.Combine(textureDir, "datamine [" + rootHash + "].png"), rootPng);

            byte[] activePng = CreateMinimalPng(96, 64);
            File.WriteAllBytes(
                Path.Combine(textureDir, "Client", "portrait [123456789A-0000000000].png"),
                activePng);

            byte[] dumpPng = CreateMinimalPng(32, 32);
            string dumpHash = ComputeXuatHash(dumpPng);
            File.WriteAllBytes(Path.Combine(textureDir, "[Dump]", "dumped [" + dumpHash + "].png"), dumpPng);

            string pngZip = Path.Combine(textureDir, "bundle.zip");
            using (ZipArchive archive = ZipFile.Open(pngZip, ZipArchiveMode.Create))
            {
                ZipArchiveEntry entry = archive.CreateEntry("bundle [ABCDEF1234-0000000000].png");
                using Stream stream = entry.Open();
                stream.Write(activePng, 0, activePng.Length);
            }

            XuatConfig config = XuatConfigurationReader.Load(bepinexRoot, "en");
            TextInventory textInventory = XuatTextScanner.Scan(config, 50);
            TextureInventory textureInventory = TextureScanner.Scan(textureDir);
            TextureProfile client = TextureScanner.BuildProfile(textureInventory, "Client", false);
            TextureProfile master = TextureScanner.BuildProfile(textureInventory, "Master", false);
            TextureBenchmarkReport clientReport = TextureScanner.Benchmark(client, config, "full", 10);
            TextureBenchmarkReport masterReport = TextureScanner.Benchmark(master, config, "full", 10);
            TextureBenchmarkReport metaReport = TextureScanner.Benchmark(master, config, "meta", 10);
            RegexRecursionReport recursion = RuntimeRegexSimulator.BuildTheoreticalReport(
                textInventory,
                config.MaxTextParserRecursion);
            RuntimeRegexReport runtime = RuntimeRegexSimulator.Benchmark(textInventory, config, 25, true, 50);

            string[] requiredIssues =
            {
                "INVALID_REGEX_SYNTAX",
                "SR_REGEX_WITHOUT_CAPTURE_GROUP",
                "NESTED_QUANTIFIER_BACKTRACKING_RISK",
                "REGEX_MATCHES_EMPTY_STRING",
                "DUPLICATE_REGEX_PATTERN",
                "UNESCAPED_EQUALS_SPLIT"
            };

            var missingIssues = requiredIssues
                .Where(code => !textInventory.Issues.Any(issue => issue.Code == code))
                .ToArray();

            bool regexPass = missingIssues.Length == 0 &&
                             textInventory.RegularRules.Count >= 4 &&
                             textInventory.SplitRules.Count >= 1;

            bool profilePass = textureInventory.RootPngs.Count == 1 &&
                               textureInventory.DumpPngs.Count == 1 &&
                               textureInventory.ArchivePngEntries == 1 &&
                               client.Entries.Count == 2 &&
                               client.RootDatamineExcludedCount == 1 &&
                               master.Entries.Count == 4;

            bool hashPass = clientReport.SampledFiles == 2 &&
                            clientReport.SampledModifiedFiles == 2 &&
                            masterReport.SampledUnmodifiedFiles == 2 &&
                            masterReport.SampledCorruptPngs == 0 &&
                            masterReport.OneHashFilesChecked == 2 &&
                            masterReport.HashValidations.Count == 4 &&
                            masterReport.HashValidations.All(item => item.FileCrc32.Length == 8);

            bool metaModePass = !metaReport.HashClassificationAvailable &&
                                metaReport.EstimatedRetainedMemoryBytes == -1;

            bool recursionPass = recursion.MaxTextParserRecursion == 3 &&
                                 recursion.TheoreticalLevels.Count == 4;

            bool runtimePass = runtime.SamplesTested == 25;

            bool auxiliaryPass =
                textInventory.AuxiliarySources.Count(source => source.Kind is "Substitution" or "Preprocessor" or "Postprocessor") == 3 &&
                textInventory.AuxiliarySources.Count(source => source.Kind == "UIResize") == 2 &&
                textInventory.AuxiliaryLines == 7 &&
                textInventory.PluginCaches.Count == 1 &&
                textInventory.PluginCaches[0].RegularRegexRules == 1;

            Console.WriteLine("XUAT comprehensive offline self-test");
            Console.WriteLine("No game process, Unity runtime, or BepInEx chainloader is started.");
            Console.WriteLine();
            Console.WriteLine("Regex rules scanned : " + textInventory.RegexRulesFound);
            Console.WriteLine("Regex errors        : " + textInventory.Issues.Count(issue => issue.Severity == "ERROR"));
            Console.WriteLine("Regex warnings      : " + textInventory.Issues.Count(issue => issue.Severity == "WARNING"));
            Console.WriteLine("Root datamine PNGs  : " + textureInventory.RootPngs.Count);
            Console.WriteLine("Client PNG profile  : " + client.Entries.Count);
            Console.WriteLine("Master PNG profile  : " + master.Entries.Count);
            Console.WriteLine("ZIP PNG entries     : " + textureInventory.ArchivePngEntries);
            Console.WriteLine("Runtime samples     : " + runtime.SamplesTested);
            Console.WriteLine("Auxiliary lines     : " + textInventory.AuxiliaryLines);
            Console.WriteLine("Plugin cache rules  : " + textInventory.PluginCaches.Sum(cache => cache.RegularRegexRules + cache.SplitRegexRules));
            Console.WriteLine();
            if (missingIssues.Length > 0)
                Console.WriteLine("Missing regex findings: " + string.Join(", ", missingIssues));

            PrintTest("Regex resolver checks", regexPass);
            PrintTest("Client/Master profile separation", profilePass);
            PrintTest("PNG hash and full-file CRC verification", hashPass);
            PrintTest("Meta-only hash status remains unmeasured", metaModePass);
            PrintTest("Recursion model", recursionPass);
            PrintTest("Runtime regex simulation", runtimePass);
            PrintTest("Sidecar, resizer, and plugin-cache inventory", auxiliaryPass);

            return regexPass && profilePass && hashPass && metaModePass && recursionPass && runtimePass && auxiliaryPass ? 0 : 1;
        }
        finally
        {
            try
            {
                if (Directory.Exists(temporaryRoot))
                    Directory.Delete(temporaryRoot, true);
            }
            catch
            {
                // Fixture cleanup errors must not mask the test result.
            }
        }
    }

    private static byte[] CreateMinimalPng(int width, int height)
    {
        byte[] png = new byte[33];
        byte[] signature = { 137, 80, 78, 71, 13, 10, 26, 10 };
        Buffer.BlockCopy(signature, 0, png, 0, signature.Length);
        WriteUInt32(png, 8, 13);
        png[12] = (byte)'I';
        png[13] = (byte)'H';
        png[14] = (byte)'D';
        png[15] = (byte)'R';
        WriteUInt32(png, 16, (uint)width);
        WriteUInt32(png, 20, (uint)height);
        png[24] = 8;
        png[25] = 6;
        png[26] = 0;
        png[27] = 0;
        png[28] = 0;
        WriteUInt32(png, 29, ComputeCrc32(png.AsSpan(12, 17)));
        return png;
    }

    private static void WriteUInt32(byte[] target, int offset, uint value)
    {
        target[offset] = (byte)(value >> 24);
        target[offset + 1] = (byte)(value >> 16);
        target[offset + 2] = (byte)(value >> 8);
        target[offset + 3] = (byte)value;
    }

    private static uint ComputeCrc32(ReadOnlySpan<byte> data)
    {
        uint crc = 0xFFFFFFFF;
        foreach (byte value in data)
        {
            crc ^= value;
            for (int bit = 0; bit < 8; bit++)
            {
                uint mask = (uint)-(int)(crc & 1);
                crc = (crc >> 1) ^ (0xEDB88320 & mask);
            }
        }
        return ~crc;
    }

    private static string ComputeXuatHash(byte[] bytes)
    {
        return Convert.ToHexString(SHA1.HashData(bytes).AsSpan(0, 5));
    }

    private static BenchmarkOptions ParseArguments(string[] args)
    {
        var options = new BenchmarkOptions();
        for (int index = 0; index < args.Length; index++)
        {
            string argument = args[index];
            string NextValue()
            {
                if (index + 1 >= args.Length)
                    throw new ArgumentException("Missing value after " + argument);
                return args[++index];
            }

            switch (argument.ToLowerInvariant())
            {
                case "--self-test":
                    options.SelfTest = true;
                    break;
                case "--scan":
                case "--repo":
                case "--bepinex":
                    options.StartPath = NextValue();
                    break;
                case "--lang":
                    options.Language = NextValue();
                    break;
                case "--mode":
                    options.Mode = NextValue().ToLowerInvariant();
                    break;
                case "--texture-io":
                    options.TextureIo = NextValue().ToLowerInvariant();
                    break;
                case "--texture-samples":
                    options.TextureSamples = ParsePositiveInt(NextValue(), argument);
                    break;
                case "--runtime-samples":
                    options.RuntimeSamples = ParsePositiveInt(NextValue(), argument);
                    break;
                case "--regex-timeout-ms":
                    options.RegexTimeoutMs = ParsePositiveInt(NextValue(), argument);
                    break;
                case "--include-dump":
                    options.IncludeDump = true;
                    break;
                case "--show-all-lint":
                    options.ShowAllLint = true;
                    break;
                case "--no-profile-rules":
                    options.ProfileRules = false;
                    break;
                case "--export":
                    options.ExportPath = NextValue();
                    break;
                case "--resolver":
                case "--lint-export":
                    options.ResolverPath = NextValue();
                    break;
                case "--compare":
                    options.ComparePath = NextValue();
                    break;
                case "--help":
                case "-h":
                case "/?":
                    PrintUsage();
                    Environment.Exit(0);
                    break;
                default:
                    throw new ArgumentException("Unknown argument: " + argument);
            }
        }

        if (options.Mode is not ("both" or "client" or "master"))
            throw new ArgumentException("--mode must be both, client, or master.");
        if (options.TextureIo is not ("meta" or "sample" or "full"))
            throw new ArgumentException("--texture-io must be meta, sample, or full.");

        return options;
    }

    private static int ParsePositiveInt(string value, string argument)
    {
        if (!int.TryParse(value, out int parsed) || parsed < 1)
            throw new ArgumentException(argument + " requires a positive integer.");
        return parsed;
    }

    private static void PrintTest(string name, bool passed)
    {
        Console.WriteLine($"{name,-39}: {(passed ? "PASS" : "FAIL")}");
    }

    private static void PrintHeader(string title)
    {
        Console.WriteLine();
        Console.WriteLine("================================================================");
        Console.WriteLine(" " + title);
        Console.WriteLine("================================================================");
    }

    private static void PrintRow(string label, string value)
    {
        Console.WriteLine($"  {label,-34}: {value}");
    }

    private static string FormatNumber(long value) => value.ToString("N0");
    private static string FormatBytes(long value) => value.ToString("N0") + " bytes (" + (value / (1024.0 * 1024.0)).ToString("F2") + " MiB)";
    private static int SeverityOrder(string severity) => severity switch { "ERROR" => 0, "WARNING" => 1, _ => 2 };

    private static string FormatHistogram(Dictionary<int, int> histogram)
    {
        return string.Join(" | ", histogram.OrderBy(pair => pair.Key)
            .Select(pair => pair.Key + " split(s): " + pair.Value + " sample(s)"));
    }

    private static void PrintUsage()
    {
        Console.WriteLine("XUAT Offline Benchmark (.NET 6)");
        Console.WriteLine();
        Console.WriteLine("Usage:");
        Console.WriteLine("  XUATBenchmarkLoad.bat [options]");
        Console.WriteLine();
        Console.WriteLine("Options:");
        Console.WriteLine("  --repo <path>             PriconneRe-TL root or src directory.");
        Console.WriteLine("  --scan <path>             BepInEx root or parent directory (read-only).");
        Console.WriteLine("  --lang <language>         Translation language folder (default: en).");
        Console.WriteLine("  --mode both|client|master Texture comparison profile (default: both).");
        Console.WriteLine("  --texture-io meta|sample|full  Hash mode (default: sample).");
        Console.WriteLine("  --texture-samples <count> Number of PNGs to sample per profile (default: 400).");
        Console.WriteLine("  --runtime-samples <count> Number of synthetic cache misses (default: 250).");
        Console.WriteLine("  --regex-timeout-ms <ms>   Per-pattern safety timeout (default: 50).");
        Console.WriteLine("  --include-dump            Include the [Dump] folder in Client and Master profiles.");
        Console.WriteLine("  --show-all-lint           Print every regex finding to the console.");
        Console.WriteLine("  --no-profile-rules        Skip per-rule runtime timing.");
        Console.WriteLine("  --export <path>           Benchmark JSON output path.");
        Console.WriteLine("  --resolver <path>         Regex resolver text report path.");
        Console.WriteLine("  --compare <path>          Compare against a previous benchmark JSON.");
        Console.WriteLine("  --self-test               Run synthetic tests without scanning repository assets.");
        Console.WriteLine();
        Console.WriteLine("The benchmark never launches the game, loads Unity, or installs a BepInEx plugin.");
    }
}
