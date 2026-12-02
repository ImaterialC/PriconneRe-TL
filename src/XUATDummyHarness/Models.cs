using System.Text.RegularExpressions;

namespace ImaterialC.XUATDummyHarness;

internal sealed class BenchmarkOptions
{
    public string StartPath { get; set; } = Environment.CurrentDirectory;
    public string Language { get; set; } = "en";
    public string Mode { get; set; } = "both";
    public string TextureIo { get; set; } = "sample";
    public int TextureSamples { get; set; } = 400;
    public int RuntimeSamples { get; set; } = 250;
    public int RegexTimeoutMs { get; set; } = 50;
    public bool IncludeDump { get; set; }
    public bool ShowAllLint { get; set; }
    public bool ProfileRules { get; set; } = true;
    public bool SelfTest { get; set; }
    public string? ExportPath { get; set; }
    public string? ResolverPath { get; set; }
    public string? ComparePath { get; set; }
}

internal sealed class XuatConfig
{
    public string BepInExRoot { get; set; } = "";
    public string? IniPath { get; set; }
    public string Language { get; set; } = "en";
    public string TextDirectory { get; set; } = "";
    public string MainTranslationFile { get; set; } = "";
    public string SubstitutionFile { get; set; } = "";
    public string PreprocessorsFile { get; set; } = "";
    public string PostprocessorsFile { get; set; } = "";
    public string TextureDirectory { get; set; } = "";
    public int MaxTextParserRecursion { get; set; } = 1;
    public bool EnableTranslationScoping { get; set; }
    public bool CacheRegexLookups { get; set; }
    public bool CacheRegexPatternResults { get; set; }
    public bool CacheParsedTranslations { get; set; }
    public bool CacheWhitespaceDifferences { get; set; }
    public bool EnableTextureTranslation { get; set; } = true;
    public bool EnableTextureDumping { get; set; }
    public bool LoadUnmodifiedTextures { get; set; }
    public bool CacheTexturesInMemory { get; set; } = true;
    public string TextureHashGenerationStrategy { get; set; } = "FromImageName";
    public string TextureHashDataPattern { get; set; } = "";
    public string RawTextureDirectory { get; set; } = @"Translation\{Lang}\Texture";
    public Dictionary<string, string> Values { get; set; } = new(StringComparer.OrdinalIgnoreCase);
}

internal sealed class LintIssue
{
    public string Severity { get; set; } = "WARNING";
    public string Code { get; set; } = "";
    public string File { get; set; } = "";
    public int Line { get; set; }
    public string Message { get; set; } = "";
    public string Snippet { get; set; } = "";
    public string SuggestedFix { get; set; } = "";
    public int? PatternOffset { get; set; }
}

internal sealed class RegexRule
{
    public string Kind { get; set; } = "";
    public string Pattern { get; set; } = "";
    public string Replacement { get; set; } = "";
    public string SourceFile { get; set; } = "";
    public int LineNumber { get; set; }
    public string Scope { get; set; } = "";
    public bool WasQuoted { get; set; }
    public string NormalizedPattern { get; set; } = "";
    public Regex? Compiled { get; set; }
    public int CaptureGroupCount { get; set; }
    public string[] GroupNames { get; set; } = Array.Empty<string>();
    public List<string> RiskFlags { get; set; } = new();
    public string CompileStatus { get; set; } = "pending";
    public string CompileError { get; set; } = "";
    public bool MatchesEmpty { get; set; }
}

internal sealed class TextSource
{
    public string FilePath { get; set; } = "";
    public string EntryName { get; set; } = "";
    public bool IsZipEntry { get; set; }
    public long UncompressedBytes { get; set; }
    public long CompressedContainerBytes { get; set; }
    public string DisplayName => IsZipEntry ? $"{FilePath}!{EntryName}" : FilePath;
}

internal sealed class AuxiliaryTextSource
{
    public string Kind { get; set; } = "";
    public string FilePath { get; set; } = "";
    public string EntryName { get; set; } = "";
    public bool IsZipEntry { get; set; }
    public bool Exists { get; set; } = true;
    public long LineCount { get; set; }
    public long SizeBytes { get; set; }
    public string DisplayPath => IsZipEntry ? $"{FilePath}!{EntryName}" : FilePath;
}

internal sealed class PluginCacheSummary
{
    public string Name { get; set; } = "";
    public long TextFiles { get; set; }
    public long ZipFiles { get; set; }
    public long TranslationEntries { get; set; }
    public long RawLines { get; set; }
    public long StaticEntries { get; set; }
    public long RegularRegexRules { get; set; }
    public long SplitRegexRules { get; set; }
    public long DuplicateRegexRules { get; set; }
    public long TotalBytes { get; set; }
    public double RegexCompileMs { get; set; }
    public long EstimatedManagedHeapBytes { get; set; }
    public long ErrorCount { get; set; }
}

internal sealed class TextInventory
{
    public List<TextSource> Sources { get; set; } = new();
    public List<string> TextFiles { get; set; } = new();
    public List<string> ZipFiles { get; set; } = new();
    public Dictionary<string, string> StaticEntries { get; set; } = new(StringComparer.Ordinal);
    public List<RegexRule> RegularRules { get; set; } = new();
    public List<RegexRule> SplitRules { get; set; } = new();
    public List<LintIssue> Issues { get; set; } = new();
    public List<AuxiliaryTextSource> AuxiliarySources { get; set; } = new();
    public List<PluginCacheSummary> PluginCaches { get; set; } = new();
    public long AuxiliaryLines { get; set; }
    public long AuxiliaryBytes { get; set; }
    public long TotalSourceBytes { get; set; }
    public long RawLines { get; set; }
    public long BlankLines { get; set; }
    public long CommentLines { get; set; }
    public long DirectiveLines { get; set; }
    public long MalformedLines { get; set; }
    public long StaticEntriesTotal { get; set; }
    public long StaticDuplicates { get; set; }
    public long RegexRulesFound { get; set; }
    public long DuplicateRegexRules { get; set; }
    public double ReadParseCompileMs { get; set; }
    public double RegexCompileMs { get; set; }
}

internal sealed class TextureFileMeta
{
    public string Path { get; set; } = "";
    public string ZipEntryName { get; set; } = "";
    public bool IsZipEntry { get; set; }
    public long SizeBytes { get; set; }
    public string Location { get; set; } = "";
    public string TopFolder { get; set; } = "";
    public string HashMode { get; set; } = "no-hash";
    public string LookupKey { get; set; } = "";
    public string? OriginalHash { get; set; }
    public string DisplayPath => IsZipEntry ? $"{Path}!{ZipEntryName}" : Path;
}

internal sealed class TextureInventory
{
    public List<TextureFileMeta> RootPngs { get; set; } = new();
    public List<TextureFileMeta> SubfolderPngs { get; set; } = new();
    public List<TextureFileMeta> DumpPngs { get; set; } = new();
    public List<string> ZipFiles { get; set; } = new();
    public Dictionary<string, FolderTextureSummary> FolderBreakdown { get; set; } = new(StringComparer.OrdinalIgnoreCase);
    public long OtherFilesRoot { get; set; }
    public long OtherFilesSubfolders { get; set; }
    public long ArchivePngEntries { get; set; }
    public long ArchivePngBytes { get; set; }
    public long TotalTextureBytes { get; set; }
    public double EnumerationMs { get; set; }
    public List<string> Errors { get; set; } = new();
}

internal sealed class FolderTextureSummary
{
    public long PngCount { get; set; }
    public long TotalBytes { get; set; }
}

internal sealed class TextureProfile
{
    public string Mode { get; set; } = "";
    public List<TextureFileMeta> Entries { get; set; } = new();
    public long RootDatamineExcludedCount { get; set; }
    public long RootDatamineExcludedBytes { get; set; }
}

internal sealed class TextureHashValidation
{
    public string File { get; set; } = "";
    public string HashMode { get; set; } = "";
    public string LookupKey { get; set; } = "";
    public string? OriginalHash { get; set; }
    public string ComputedXuatHash { get; set; } = "";
    public long FileSizeBytes { get; set; }
    public string FileCrc32 { get; set; } = "";
    public string IhdrCrc32 { get; set; } = "";
    public int Width { get; set; }
    public int Height { get; set; }
    public bool IsUnmodified { get; set; }
    public bool IsPngValid { get; set; }
}

internal sealed class TextureBenchmarkReport
{
    public string Mode { get; set; } = "";
    public string IoMode { get; set; } = "";
    public long PngCount { get; set; }
    public long FileCount { get; set; }
    public long TotalBytes { get; set; }
    public long OneHashCount { get; set; }
    public long TwoHashCount { get; set; }
    public long NoHashCount { get; set; }
    public long InvalidHashFormatCount { get; set; }
    public long DuplicateLookupKeys { get; set; }
    public bool HashClassificationAvailable { get; set; }
    public long SampledFiles { get; set; }
    public long SampledBytes { get; set; }
    public long SampledCorruptPngs { get; set; }
    public long SampledHashMismatches { get; set; }
    public long SampledUnmodifiedFiles { get; set; }
    public long SampledModifiedFiles { get; set; }
    public long SampledUnmodifiedBytes { get; set; }
    public long SampledModifiedBytes { get; set; }
    public long OneHashFilesChecked { get; set; }
    public List<TextureHashValidation> HashValidations { get; set; } = new();
    public long OneHashMinSizeBytes { get; set; }
    public long OneHashMaxSizeBytes { get; set; }
    public double OneHashAverageSizeBytes { get; set; }
    public long EstimatedModifiedFiles { get; set; }
    public long EstimatedUnmodifiedFiles { get; set; }
    public long EstimatedModifiedBytes { get; set; }
    public long EstimatedUnmodifiedBytes { get; set; }
    public long EstimatedRetainedMemoryBytes { get; set; }
    public long PeakTemporaryFileBytes { get; set; }
    public double EnumerationMs { get; set; }
    public double FilenameIndexMs { get; set; }
    public double DiskReadCrcSha1SampleMs { get; set; }
    public double EstimatedDiskReadCrcSha1Ms { get; set; }
    public double EstimatedStartupMs { get; set; }
    public double ActualProcessWorkingSetDeltaMb { get; set; }
    public double SampledReadThroughputMbPerSec { get; set; }
    public List<string> Errors { get; set; } = new();
    public List<TextureSampleFinding> Findings { get; set; } = new();
}

internal sealed class TextureSampleFinding
{
    public string File { get; set; } = "";
    public string Severity { get; set; } = "";
    public string Code { get; set; } = "";
    public string Message { get; set; } = "";
}

internal sealed class RegexRecursionReport
{
    public int RegularRuleCount { get; set; }
    public int SplitRuleCount { get; set; }
    public int RegexEvaluationsPerUnresolvedPassUpperBound { get; set; }
    public int MaxTextParserRecursion { get; set; }
    public int AverageTranslatableCaptureGroups { get; set; }
    public int MaximumTranslatableCaptureGroups { get; set; }
    public Dictionary<int, int> SplitCaptureGroupDistribution { get; set; } = new();
    public List<RecursionLevelEstimate> TheoreticalLevels { get; set; } = new();
    public string ModelNote { get; set; } = "";
}

internal sealed class RecursionLevelEstimate
{
    public int ParserDepth { get; set; }
    public long TextPartsAtDepth { get; set; }
    public long RegularRegexEvaluations { get; set; }
    public long SplitRegexEvaluationsUpperBound { get; set; }
    public long TotalRegexEvaluationsUpperBound { get; set; }
    public bool SplitterLookupAllowed { get; set; }
}

internal sealed class RuntimeRegexReport
{
    public int SamplesTested { get; set; }
    public int RealRepositorySamplesTested { get; set; }
    public double AverageMissMs { get; set; }
    public double P95MissMs { get; set; }
    public double MaxMissMs { get; set; }
    public double AverageRegexEvaluationsPerMiss { get; set; }
    public double AverageRChecksPerMiss { get; set; }
    public double AverageSrChecksPerMiss { get; set; }
    public double AveragePassesPerMiss { get; set; }
    public Dictionary<int, int> MissDepthHistogram { get; set; } = new();
    public Dictionary<int, int> RepositoryDepthHistogram { get; set; } = new();
    public int MaxRecursionGuardHits { get; set; }
    public int RegexTimeoutCount { get; set; }
    public int SimulationTruncatedCount { get; set; }
    public int RulesProfiled { get; set; }
    public int RulesSkipped { get; set; }
    public List<string> SampleRecursionChains { get; set; } = new();
    public List<SlowRegexRule> SlowestRules { get; set; } = new();
}

internal sealed class SlowRegexRule
{
    public string Kind { get; set; } = "";
    public string File { get; set; } = "";
    public int Line { get; set; }
    public double MsPerThousandSamples { get; set; }
    public List<string> Risks { get; set; } = new();
    public string PatternPreview { get; set; } = "";
    public int TimeoutCount { get; set; }
}

internal sealed class TextLoadReport
{
    public long TextFilesLoaded { get; set; }
    public long ZipFilesLoaded { get; set; }
    public long TranslationSourceEntries { get; set; }
    public long LinesRead { get; set; }
    public long StaticEntries { get; set; }
    public long UniqueStaticEntries { get; set; }
    public long DuplicateStaticEntries { get; set; }
    public long RegularRegexRules { get; set; }
    public long SplitRegexRules { get; set; }
    public long CoreTextBytes { get; set; }
    public long PluginCacheBytes { get; set; }
    public long TotalTextBytes { get; set; }
    public long AuxiliarySourceCount { get; set; }
    public long AuxiliaryLines { get; set; }
    public long AuxiliaryBytes { get; set; }
    public long AuxiliaryDiskSourceBytes { get; set; }
    public long PluginCacheCount { get; set; }
    public long PluginCacheLines { get; set; }
    public long PluginCacheRegexRules { get; set; }
    public double PluginRegexCompileMs { get; set; }
    public double TotalRegexCompileMs { get; set; }
    public double DiskReadAndParseMs { get; set; }
    public double RegexCompileMs { get; set; }
    public double TotalTextStartupMs { get; set; }
    public double ActualManagedHeapDeltaMb { get; set; }
    public double ActualWorkingSetDeltaMb { get; set; }
    public double EstimatedManagedHeapMb { get; set; }
}

internal sealed class BenchmarkReport
{
    public DateTimeOffset CapturedAt { get; set; }
    public string ToolVersion { get; set; } = "2.0.0";
    public string Runtime { get; set; } = "";
    public string RuntimeVersion { get; set; } = "";
    public string ProcessArchitecture { get; set; } = "";
    public string OperatingSystem { get; set; } = "";
    public string BepInExRoot { get; set; } = "";
    public string TextDirectory { get; set; } = "";
    public string TextureDirectory { get; set; } = "";
    public XuatConfig Config { get; set; } = new();
    public TextLoadReport TextStartup { get; set; } = new();
    public TextureInventory TextureInventory { get; set; } = new();
    public Dictionary<string, TextureBenchmarkReport> TextureStartup { get; set; } = new();
    public Dictionary<string, double> CombinedEstimatedAssetProcessingMs { get; set; } = new(StringComparer.OrdinalIgnoreCase);
    public RegexRecursionReport RecursionTheory { get; set; } = new();
    public RuntimeRegexReport RuntimeRegex { get; set; } = new();
    public List<LintIssue> RegexIssues { get; set; } = new();
    public List<LintIssue> TextureIssues { get; set; } = new();
    public string[] Notes { get; set; } = Array.Empty<string>();
}

internal sealed class RuntimeSampleResult
{
    public long RegexChecks { get; set; }
    public long RegularChecks { get; set; }
    public long SplitChecks { get; set; }
    public long Passes { get; set; }
    public int MaxDepth { get; set; }
    public bool HitRecursionGuard { get; set; }
    public bool TimedOut { get; set; }
    public bool SimulationTruncated { get; set; }
    public List<string> SplitChain { get; set; } = new();
}
