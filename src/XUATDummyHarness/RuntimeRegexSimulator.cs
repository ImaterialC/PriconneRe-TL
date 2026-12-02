using System.Diagnostics;
using System.Text.RegularExpressions;

namespace ImaterialC.XUATDummyHarness;

internal static class RuntimeRegexSimulator
{
    public static RegexRecursionReport BuildTheoreticalReport(
        TextInventory inventory,
        int maxRecursion)
    {
        int regularCount = inventory.RegularRules.Count(rule => rule.Compiled is not null);
        int splitCount = inventory.SplitRules.Count(rule => rule.Compiled is not null);

        var groupsByRule = inventory.SplitRules
            .Where(rule => rule.Compiled is not null)
            .Select(rule => CountTranslatableCaptureGroups(rule))
            .ToArray();

        int averageGroups = groupsByRule.Length == 0
            ? 0
            : (int)Math.Ceiling(groupsByRule.Average());

        int maxGroups = groupsByRule.Length == 0 ? 0 : groupsByRule.Max();
        var distribution = groupsByRule
            .GroupBy(value => value)
            .OrderBy(group => group.Key)
            .ToDictionary(group => group.Key, group => group.Count());

        var table = new List<RecursionLevelEstimate>();
        long partsAtDepth = 1;
        long totalChecks = 0;

        for (int depth = 0; depth <= maxRecursion; depth++)
        {
            bool splitAllowed = depth < maxRecursion;
            long regularChecks = SafeMultiply(partsAtDepth, regularCount);
            long splitChecks = splitAllowed ? SafeMultiply(partsAtDepth, splitCount) : 0;
            long checks = SafeAdd(regularChecks, splitChecks);

            table.Add(new RecursionLevelEstimate
            {
                ParserDepth = depth,
                TextPartsAtDepth = partsAtDepth,
                RegularRegexEvaluations = regularChecks,
                SplitRegexEvaluationsUpperBound = splitChecks,
                TotalRegexEvaluationsUpperBound = checks,
                SplitterLookupAllowed = splitAllowed
            });

            totalChecks = SafeAdd(totalChecks, checks);
            if (splitAllowed)
                partsAtDepth = SafeMultiply(partsAtDepth, Math.Max(1, maxGroups));
        }

        return new RegexRecursionReport
        {
            RegularRuleCount = regularCount,
            SplitRuleCount = splitCount,
            RegexEvaluationsPerUnresolvedPassUpperBound = regularCount + splitCount,
            MaxTextParserRecursion = maxRecursion,
            AverageTranslatableCaptureGroups = averageGroups,
            MaximumTranslatableCaptureGroups = maxGroups,
            SplitCaptureGroupDistribution = distribution,
            TheoreticalLevels = table,
            ModelNote =
                "The upper-bound model assumes every split regex pass matches and every non-ignored capture group creates another unresolved text part. XUAT first checks static translations and regular regex rules for each part. Splitter regex lookup is only attempted while parser depth is below MaxTextParserRecursion. These are theoretical lookup-evaluation counts, not startup scans of every source line."
        };
    }

    public static RuntimeRegexReport Benchmark(
        TextInventory inventory,
        XuatConfig config,
        int sampleCount,
        bool profileSlowestRules,
        int regexTimeoutMs)
    {
        var result = new RuntimeRegexReport();
        var validRegular = inventory.RegularRules
            .Where(rule => rule.Compiled is not null)
            .Reverse()
            .ToList();
        var validSplit = inventory.SplitRules
            .Where(rule => rule.Compiled is not null)
            .Reverse()
            .ToList();

        if (validRegular.Count == 0 && validSplit.Count == 0)
            return result;

        List<string> staticKeys = inventory.StaticEntries.Keys
            .Where(key => !string.IsNullOrWhiteSpace(key))
            .ToList();

        var random = new Random(20261202);
        int targetSamples = Math.Max(1, sampleCount);
        var missSamples = BuildMissSamples(staticKeys, targetSamples, random);
        var repositorySamples = staticKeys.Count == 0
            ? new List<string>()
            : staticKeys
                .OrderBy(_ => random.Next())
                .Take(Math.Min(targetSamples, staticKeys.Count))
                .ToList();

        var missTimes = new List<double>(missSamples.Count);
        foreach (string sample in missSamples)
        {
            long start = Stopwatch.GetTimestamp();
            RuntimeSampleResult measured = Translate(
                sample,
                0,
                inventory.StaticEntries,
                validRegular,
                validSplit,
                config.MaxTextParserRecursion);
            missTimes.Add(ElapsedMilliseconds(start));

            AddResult(result, measured, false);
        }

        foreach (string sample in repositorySamples)
        {
            RuntimeSampleResult measured = Translate(
                sample,
                0,
                inventory.StaticEntries,
                validRegular,
                validSplit,
                config.MaxTextParserRecursion,
                bypassRootStatic: true);
            AddResult(result, measured, true);
        }

        result.SamplesTested = missSamples.Count;
        result.RealRepositorySamplesTested = repositorySamples.Count;
        if (missTimes.Count > 0)
        {
            missTimes.Sort();
            result.AverageMissMs = missTimes.Average();
            result.P95MissMs = Percentile(missTimes, 0.95);
            result.MaxMissMs = missTimes[^1];
        }

        int totalMissChecks = 0;
        int totalMissR = 0;
        int totalMissSr = 0;
        int totalMissPasses = 0;
        foreach (string sample in missSamples)
        {
            RuntimeSampleResult measured = Translate(
                sample,
                0,
                inventory.StaticEntries,
                validRegular,
                validSplit,
                config.MaxTextParserRecursion);

            totalMissChecks += (int)measured.RegexChecks;
            totalMissR += (int)measured.RegularChecks;
            totalMissSr += (int)measured.SplitChecks;
            totalMissPasses += (int)measured.Passes;
        }

        if (missSamples.Count > 0)
        {
            result.AverageRegexEvaluationsPerMiss = totalMissChecks / (double)missSamples.Count;
            result.AverageRChecksPerMiss = totalMissR / (double)missSamples.Count;
            result.AverageSrChecksPerMiss = totalMissSr / (double)missSamples.Count;
            result.AveragePassesPerMiss = totalMissPasses / (double)missSamples.Count;
        }

        if (profileSlowestRules)
        {
            List<string> probes = missSamples.Take(Math.Min(40, missSamples.Count)).ToList();
            result.SlowestRules = ProfileRules(validRegular, validSplit, probes, regexTimeoutMs);
        }

        return result;
    }

    private static void AddResult(RuntimeRegexReport report, RuntimeSampleResult measured, bool repository)
    {
        Dictionary<int, int> histogram = repository
            ? report.RepositoryDepthHistogram
            : report.MissDepthHistogram;

        histogram[measured.MaxDepth] = histogram.TryGetValue(measured.MaxDepth, out int count)
            ? count + 1
            : 1;

        if (measured.HitRecursionGuard)
            report.MaxRecursionGuardHits++;
        if (measured.TimedOut)
            report.RegexTimeoutCount++;

        foreach (string chain in measured.SplitChain)
        {
            if (report.SampleRecursionChains.Count < 10 &&
                !report.SampleRecursionChains.Contains(chain, StringComparer.Ordinal))
                report.SampleRecursionChains.Add(chain);
        }
    }

    private static RuntimeSampleResult Translate(
        string text,
        int depth,
        Dictionary<string, string> staticEntries,
        List<RegexRule> regularRules,
        List<RegexRule> splitRules,
        int maxRecursion,
        bool bypassRootStatic = false,
        List<string>? chain = null)
    {
        chain ??= new List<string>();
        var stats = new RuntimeSampleResult
        {
            Passes = 1,
            MaxDepth = depth
        };

        if (string.IsNullOrEmpty(text))
            return stats;

        if (!(bypassRootStatic && depth == 0) && staticEntries.ContainsKey(text))
            return stats;

        foreach (RegexRule rule in regularRules)
        {
            stats.RegexChecks++;
            stats.RegularChecks++;
            try
            {
                Match match = rule.Compiled!.Match(text);
                if (match.Success)
                    return stats;
            }
            catch (RegexMatchTimeoutException)
            {
                stats.TimedOut = true;
            }
        }

        if (depth >= maxRecursion)
            return stats;

        foreach (RegexRule rule in splitRules)
        {
            stats.RegexChecks++;
            stats.SplitChecks++;

            Match match;
            try
            {
                match = rule.Compiled!.Match(text);
            }
            catch (RegexMatchTimeoutException)
            {
                stats.TimedOut = true;
                continue;
            }

            if (!match.Success)
                continue;

            string ruleTag = $"{rule.SourceFile}:{rule.LineNumber}";
            var nextChain = new List<string>(chain) { ruleTag };

            string[] groupNames = rule.Compiled.GetGroupNames();
            for (int index = groupNames.Length - 1; index > 0; index--)
            {
                string groupName = groupNames[index];
                if (groupName.EndsWith("_i", StringComparison.Ordinal))
                    continue;

                Group group = match.Groups[groupName];
                if (!group.Success || string.IsNullOrWhiteSpace(group.Value))
                    continue;

                RuntimeSampleResult child = Translate(
                    group.Value,
                    depth + 1,
                    staticEntries,
                    regularRules,
                    splitRules,
                    maxRecursion,
                    false,
                    nextChain);

                stats.RegexChecks += child.RegexChecks;
                stats.RegularChecks += child.RegularChecks;
                stats.SplitChecks += child.SplitChecks;
                stats.Passes += child.Passes;
                stats.MaxDepth = Math.Max(stats.MaxDepth, child.MaxDepth);
                stats.HitRecursionGuard |= child.HitRecursionGuard;
                stats.TimedOut |= child.TimedOut;
                stats.SplitChain.AddRange(child.SplitChain);
            }

            stats.SplitChain.Add(string.Join(" -> ", nextChain));
            return stats;
        }

        return stats;
    }

    private static List<SlowRegexRule> ProfileRules(
        List<RegexRule> regularRules,
        List<RegexRule> splitRules,
        List<string> probes,
        int regexTimeoutMs)
    {
        var timings = new List<SlowRegexRule>();
        foreach (RegexRule rule in regularRules.Concat(splitRules))
        {
            if (rule.Compiled is null)
                continue;

            int timeouts = 0;
            long start = Stopwatch.GetTimestamp();
            foreach (string probe in probes)
            {
                try
                {
                    _ = rule.Compiled.IsMatch(probe);
                }
                catch (RegexMatchTimeoutException)
                {
                    timeouts++;
                }
            }

            double elapsed = ElapsedMilliseconds(start);
            timings.Add(new SlowRegexRule
            {
                Kind = rule.Kind,
                File = rule.SourceFile,
                Line = rule.LineNumber,
                MsPerThousandSamples = probes.Count == 0 ? 0 : elapsed * 1000.0 / probes.Count,
                Risks = rule.RiskFlags,
                PatternPreview = rule.Pattern.Length > 100 ? rule.Pattern[..100] + "..." : rule.Pattern,
                TimeoutCount = timeouts
            });
        }

        return timings
            .OrderByDescending(item => item.TimeoutCount)
            .ThenByDescending(item => item.MsPerThousandSamples)
            .Take(10)
            .ToList();
    }

    private static int CountTranslatableCaptureGroups(RegexRule rule)
    {
        if (rule.Compiled is null)
            return 0;

        return rule.Compiled.GetGroupNames()
            .Where(name => name != "0")
            .Count(name => !name.EndsWith("_i", StringComparison.Ordinal));
    }

    private static List<string> BuildMissSamples(
        List<string> staticKeys,
        int count,
        Random random)
    {
        var samples = new List<string>(count);
        if (staticKeys.Count > 0)
        {
            List<string> selected = staticKeys
                .OrderBy(_ => random.Next())
                .Take(Math.Min(count, staticKeys.Count))
                .ToList();

            for (int index = 0; index < selected.Count; index++)
                samples.Add(selected[index] + " [XUAT-BENCH-MISS-" + index + "]");
        }

        while (samples.Count < count)
        {
            int index = samples.Count;
            samples.Add("Benchmark cache miss text " + index + " with token " + (index * 17));
        }

        return samples;
    }

    private static long SafeMultiply(long left, long right)
    {
        if (left == 0 || right == 0)
            return 0;

        if (left > long.MaxValue / right)
            return long.MaxValue;

        return left * right;
    }

    private static long SafeAdd(long left, long right)
    {
        if (left > long.MaxValue - right)
            return long.MaxValue;

        return left + right;
    }

    private static double Percentile(List<double> sorted, double percentile)
    {
        if (sorted.Count == 0)
            return 0;

        int index = Math.Clamp((int)Math.Ceiling(percentile * sorted.Count) - 1, 0, sorted.Count - 1);
        return sorted[index];
    }

    private static double ElapsedMilliseconds(long startTicks)
    {
        return (Stopwatch.GetTimestamp() - startTicks) * 1000.0 / Stopwatch.Frequency;
    }
}
