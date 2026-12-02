using System.Diagnostics;
using System.IO.Compression;
using System.Text;

namespace ImaterialC.XUATDummyHarness;

internal static class XuatTextScanner
{
    public static TextInventory Scan(XuatConfig config, int regexTimeoutMs)
    {
        var inventory = new TextInventory();
        if (!Directory.Exists(config.TextDirectory))
        {
            inventory.Issues.Add(new LintIssue
            {
                Severity = "ERROR",
                Code = "TEXT_DIRECTORY_NOT_FOUND",
                File = config.TextDirectory,
                Message = "The configured XUAT text directory does not exist.",
                SuggestedFix = "Check Files.Directory in AutoTranslatorConfig.ini and verify that the language folder exists."
            });
            return inventory;
        }

        var timer = Stopwatch.StartNew();
        var seenRegexes = new HashSet<string>(StringComparer.Ordinal);
        var excluded = new HashSet<string>(
            new[] { config.MainTranslationFile, config.SubstitutionFile, config.PreprocessorsFile, config.PostprocessorsFile }
                .Select(Path.GetFullPath),
            StringComparer.OrdinalIgnoreCase);

        if (File.Exists(config.MainTranslationFile))
        {
            inventory.TextFiles.Add(config.MainTranslationFile);
            inventory.TotalSourceBytes += new FileInfo(config.MainTranslationFile).Length;
            ScanTextFile(config.MainTranslationFile, true, config, inventory, seenRegexes, regexTimeoutMs);
        }

        string[] files;
        try
        {
            files = Directory.GetFiles(config.TextDirectory, "*", SearchOption.AllDirectories);
        }
        catch (Exception exception)
        {
            inventory.Issues.Add(new LintIssue
            {
                Severity = "ERROR",
                Code = "TEXT_DIRECTORY_ENUMERATION_FAILED",
                File = config.TextDirectory,
                Message = exception.Message,
                SuggestedFix = "Check folder permissions and verify that the translation directory is not locked by another process."
            });
            return inventory;
        }

        string pluginsDirectory = Path.Combine(config.TextDirectory, "plugins");
        var translationFiles = files
            .Where(path =>
            {
                string extension = Path.GetExtension(path);
                return extension.Equals(".txt", StringComparison.OrdinalIgnoreCase) ||
                       extension.Equals(".zip", StringComparison.OrdinalIgnoreCase);
            })
            .Where(path => !Path.GetFileName(path).EndsWith("resizer.txt", StringComparison.OrdinalIgnoreCase))
            .Where(path => !excluded.Contains(Path.GetFullPath(path)))
            .Where(path => !IsWithinDirectory(path, pluginsDirectory))
            .Select(path => new FileInfo(path))
            .OrderByDescending(info => info.Extension.Equals(".zip", StringComparison.OrdinalIgnoreCase))
            .ThenByDescending(info => info.FullName, StringComparer.OrdinalIgnoreCase)
            .ToArray();

        foreach (FileInfo info in translationFiles)
        {
            inventory.TotalSourceBytes += info.Length;
            if (info.Extension.Equals(".zip", StringComparison.OrdinalIgnoreCase))
            {
                inventory.ZipFiles.Add(info.FullName);
                ScanZipFile(info.FullName, config, inventory, seenRegexes, regexTimeoutMs);
            }
            else
            {
                inventory.TextFiles.Add(info.FullName);
                ScanTextFile(info.FullName, false, config, inventory, seenRegexes, regexTimeoutMs);
            }
        }

        ScanAuxiliaryAndPluginAssets(files, config, inventory, regexTimeoutMs);

        timer.Stop();
        inventory.ReadParseCompileMs = timer.Elapsed.TotalMilliseconds;
        return inventory;
    }

    private static void ScanAuxiliaryAndPluginAssets(
        string[] files,
        XuatConfig config,
        TextInventory inventory,
        int regexTimeoutMs)
    {
        ScanSettingsSidecar(config.SubstitutionFile, "Substitution", inventory);
        ScanSettingsSidecar(config.PreprocessorsFile, "Preprocessor", inventory);
        ScanSettingsSidecar(config.PostprocessorsFile, "Postprocessor", inventory);

        foreach (string resizeFile in files
                     .Where(path => Path.GetFileName(path).EndsWith("resizer.txt", StringComparison.OrdinalIgnoreCase))
                     .OrderBy(path => path, StringComparer.OrdinalIgnoreCase))
        {
            ScanAuxiliaryTextFile(resizeFile, "UIResize", inventory);
        }

        foreach (string zipFile in files
                     .Where(path => Path.GetExtension(path).Equals(".zip", StringComparison.OrdinalIgnoreCase))
                     .OrderBy(path => path, StringComparer.OrdinalIgnoreCase))
        {
            try
            {
                using ZipArchive archive = ZipFile.OpenRead(zipFile);
                foreach (ZipArchiveEntry entry in archive.Entries
                             .Where(entry => !string.IsNullOrEmpty(entry.Name))
                             .Where(entry => entry.Name.EndsWith("resizer.txt", StringComparison.OrdinalIgnoreCase))
                             .OrderBy(entry => entry.FullName, StringComparer.OrdinalIgnoreCase))
                {
                    using Stream stream = entry.Open();
                    using var reader = new StreamReader(stream, new UTF8Encoding(false, false), true);
                    ScanAuxiliaryReader(
                        reader,
                        "UIResize",
                        zipFile,
                        entry.FullName,
                        true,
                        entry.Length,
                        inventory);
                }
            }
            catch (Exception exception)
            {
                inventory.Issues.Add(new LintIssue
                {
                    Severity = "ERROR",
                    Code = "RESIZER_ZIP_READ_ERROR",
                    File = zipFile,
                    Message = exception.Message,
                    SuggestedFix = "Validate the ZIP archive and verify that its resizer.txt entry is readable."
                });
            }
        }

        string pluginDirectory = Path.Combine(config.TextDirectory, "plugins");
        if (!Directory.Exists(pluginDirectory))
            return;

        var pluginFiles = files
            .Where(path => IsWithinDirectory(path, pluginDirectory))
            .Where(path =>
            {
                string extension = Path.GetExtension(path);
                return extension.Equals(".txt", StringComparison.OrdinalIgnoreCase) ||
                       extension.Equals(".zip", StringComparison.OrdinalIgnoreCase);
            })
            .Where(path => !Path.GetFileName(path).EndsWith("resizer.txt", StringComparison.OrdinalIgnoreCase))
            .GroupBy(path => GetPluginCacheName(pluginDirectory, path), StringComparer.OrdinalIgnoreCase);

        foreach (var pluginGroup in pluginFiles.OrderBy(group => group.Key, StringComparer.OrdinalIgnoreCase))
        {
            var pluginInventory = new TextInventory();
            var pluginSeenRegexes = new HashSet<string>(StringComparer.Ordinal);

            var orderedFiles = pluginGroup
                .Select(path => new FileInfo(path))
                .OrderByDescending(info => info.Extension.Equals(".zip", StringComparison.OrdinalIgnoreCase))
                .ThenByDescending(info => info.FullName, StringComparer.OrdinalIgnoreCase)
                .ToArray();

            foreach (FileInfo info in orderedFiles)
            {
                pluginInventory.TotalSourceBytes += info.Length;
                if (info.Extension.Equals(".zip", StringComparison.OrdinalIgnoreCase))
                {
                    pluginInventory.ZipFiles.Add(info.FullName);
                    ScanZipFile(info.FullName, config, pluginInventory, pluginSeenRegexes, regexTimeoutMs);
                }
                else
                {
                    pluginInventory.TextFiles.Add(info.FullName);
                    ScanTextFile(info.FullName, false, config, pluginInventory, pluginSeenRegexes, regexTimeoutMs);
                }
            }

            long pluginHeapBytes = pluginInventory.StaticEntries.Sum(pair =>
                (pair.Key.Length + pair.Value.Length) * 2L + 112L) +
                (pluginInventory.RegularRules.Count + pluginInventory.SplitRules.Count) * 4096L;

            inventory.PluginCaches.Add(new PluginCacheSummary
            {
                Name = pluginGroup.Key,
                TextFiles = pluginInventory.TextFiles.Count,
                ZipFiles = pluginInventory.ZipFiles.Count,
                TranslationEntries = pluginInventory.Sources.Count,
                RawLines = pluginInventory.RawLines,
                StaticEntries = pluginInventory.StaticEntriesTotal,
                RegularRegexRules = pluginInventory.RegularRules.Count,
                SplitRegexRules = pluginInventory.SplitRules.Count,
                DuplicateRegexRules = pluginInventory.DuplicateRegexRules,
                TotalBytes = pluginInventory.TotalSourceBytes,
                RegexCompileMs = pluginInventory.RegexCompileMs,
                EstimatedManagedHeapBytes = pluginHeapBytes,
                ErrorCount = pluginInventory.Issues.Count(issue => issue.Severity == "ERROR")
            });

            inventory.Issues.AddRange(pluginInventory.Issues);
        }
    }

    private static string GetPluginCacheName(string pluginDirectory, string path)
    {
        string relative = Path.GetRelativePath(pluginDirectory, path);
        string[] parts = relative.Split(
            new[] { Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar },
            StringSplitOptions.RemoveEmptyEntries);

        return parts.Length > 1 ? parts[0] : "(plugin root)";
    }

    private static void ScanSettingsSidecar(string path, string kind, TextInventory inventory)
    {
        if (!File.Exists(path))
        {
            inventory.AuxiliarySources.Add(new AuxiliaryTextSource
            {
                Kind = kind,
                FilePath = path,
                Exists = false
            });
            return;
        }

        ScanAuxiliaryTextFile(path, kind, inventory);
    }

    private static void ScanAuxiliaryTextFile(string path, string kind, TextInventory inventory)
    {
        try
        {
            var info = new FileInfo(path);
            using var reader = new StreamReader(path, new UTF8Encoding(false, false), true);
            ScanAuxiliaryReader(reader, kind, path, "", false, info.Length, inventory);
        }
        catch (Exception exception)
        {
            inventory.Issues.Add(new LintIssue
            {
                Severity = "ERROR",
                Code = "AUXILIARY_TEXT_READ_ERROR",
                File = path,
                Message = exception.Message,
                SuggestedFix = "Check the file path, encoding, and read permissions. The benchmark does not modify auxiliary files."
            });
        }
    }

    private static void ScanAuxiliaryReader(
        TextReader reader,
        string kind,
        string filePath,
        string entryName,
        bool isZipEntry,
        long sizeBytes,
        TextInventory inventory)
    {
        long lines = 0;
        while (reader.ReadLine() is not null)
            lines++;

        inventory.AuxiliarySources.Add(new AuxiliaryTextSource
        {
            Kind = kind,
            FilePath = filePath,
            EntryName = entryName,
            IsZipEntry = isZipEntry,
            LineCount = lines,
            SizeBytes = sizeBytes,
            Exists = true
        });

        inventory.AuxiliaryLines += lines;
        inventory.AuxiliaryBytes += sizeBytes;
    }

    private static bool IsWithinDirectory(string path, string directory)
    {
        string fullPath = Path.GetFullPath(path);
        string fullDirectory = Path.GetFullPath(directory)
            .TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar)
            + Path.DirectorySeparatorChar;
        return fullPath.StartsWith(fullDirectory, StringComparison.OrdinalIgnoreCase);
    }

    private static void ScanZipFile(
        string zipPath,
        XuatConfig config,
        TextInventory inventory,
        HashSet<string> seenRegexes,
        int regexTimeoutMs)
    {
        try
        {
            using ZipArchive archive = ZipFile.OpenRead(zipPath);
            foreach (ZipArchiveEntry entry in archive.Entries
                         .Where(entry => !string.IsNullOrEmpty(entry.Name))
                         .Where(entry => entry.Name.EndsWith(".txt", StringComparison.OrdinalIgnoreCase))
                         .Where(entry => !entry.Name.EndsWith("resizer.txt", StringComparison.OrdinalIgnoreCase))
                         .OrderByDescending(entry => entry.Name, StringComparer.OrdinalIgnoreCase))
            {
                var source = new TextSource
                {
                    FilePath = zipPath,
                    EntryName = entry.FullName,
                    IsZipEntry = true,
                    UncompressedBytes = entry.Length,
                    CompressedContainerBytes = new FileInfo(zipPath).Length
                };
                inventory.Sources.Add(source);

                using Stream stream = entry.Open();
                using var reader = new StreamReader(stream, new UTF8Encoding(false, false), true);
                ScanLines(reader, source.DisplayName, false, config, inventory, seenRegexes, regexTimeoutMs);
            }
        }
        catch (Exception exception)
        {
            inventory.Issues.Add(new LintIssue
            {
                Severity = "ERROR",
                Code = "ZIP_READ_ERROR",
                File = zipPath,
                Message = exception.Message,
                SuggestedFix = "Validate the ZIP archive with an archive utility and rebuild it if any entries are corrupt."
            });
        }
    }

    private static void ScanTextFile(
        string path,
        bool isOutputFile,
        XuatConfig config,
        TextInventory inventory,
        HashSet<string> seenRegexes,
        int regexTimeoutMs)
    {
        try
        {
            var info = new FileInfo(path);
            inventory.Sources.Add(new TextSource
            {
                FilePath = path,
                UncompressedBytes = info.Length,
                CompressedContainerBytes = info.Length
            });

            using var reader = new StreamReader(path, new UTF8Encoding(false, false), true);
            ScanLines(reader, path, isOutputFile, config, inventory, seenRegexes, regexTimeoutMs);
        }
        catch (Exception exception)
        {
            inventory.Issues.Add(new LintIssue
            {
                Severity = "ERROR",
                Code = "TEXT_READ_ERROR",
                File = path,
                Message = exception.Message,
                SuggestedFix = "Check file permissions and encoding. XUAT reads translation files as UTF-8."
            });
        }
    }

    private static void ScanLines(
        TextReader reader,
        string sourceName,
        bool isOutputFile,
        XuatConfig config,
        TextInventory inventory,
        HashSet<string> seenRegexes,
        int regexTimeoutMs)
    {
        string currentScope = "";
        string? raw;
        int lineNumber = 0;

        while ((raw = reader.ReadLine()) is not null)
        {
            lineNumber++;
            inventory.RawLines++;
            string line = raw.TrimEnd('\r', '\n');

            if (string.IsNullOrWhiteSpace(line))
            {
                inventory.BlankLines++;
                continue;
            }

            if (line.TrimStart().StartsWith("//", StringComparison.Ordinal))
            {
                inventory.CommentLines++;
                continue;
            }

            string directiveLine = line.TrimStart();
            if (!isOutputFile &&
                (directiveLine.StartsWith("#set ", StringComparison.Ordinal) ||
                 directiveLine.StartsWith("#unset ", StringComparison.Ordinal)))
            {
                inventory.DirectiveLines++;
                if (config.EnableTranslationScoping)
                {
                    if (directiveLine.StartsWith("#set level", StringComparison.Ordinal))
                        currentScope = directiveLine;
                    else if (directiveLine.StartsWith("#unset level", StringComparison.Ordinal))
                        currentScope = "";
                }
                continue;
            }

            if (RegexAnalyzer.IsMalformedRegexPrefix(line))
            {
                inventory.Issues.Add(new LintIssue
                {
                    Severity = "ERROR",
                    Code = "INVALID_REGEX_PREFIX",
                    File = sourceName,
                    Line = lineNumber,
                    Message = "XUAT regex prefixes are case-sensitive and must be exactly 'r:' or 'sr:'.",
                    Snippet = line.Length > 180 ? line[..180] : line,
                    SuggestedFix = "Change the prefix to 'r:' or 'sr:' and remove any whitespace after the prefix."
                });
            }

            if (RegexAnalyzer.LooksLikeUnescapedEqualsSplit(line))
            {
                inventory.Issues.Add(new LintIssue
                {
                    Severity = "ERROR",
                    Code = "UNESCAPED_EQUALS_SPLIT",
                    File = sourceName,
                    Line = lineNumber,
                    Message = "An unescaped '=' inside a rich-text-style pattern appears before the real key/value separator.",
                    Snippet = line.Length > 180 ? line[..180] : line,
                    SuggestedFix = "Escape the equals sign inside the regex key as '\\='. XUAT treats the first unescaped '=' as the key/value separator."
                });
            }

            if (!TryReadTranslationLineAndDecode(line, out string key, out string value, out string? parseError))
            {
                inventory.MalformedLines++;
                if (line.StartsWith("r:", StringComparison.Ordinal) ||
                    line.StartsWith("sr:", StringComparison.Ordinal))
                {
                    inventory.Issues.Add(new LintIssue
                    {
                        Severity = "ERROR",
                        Code = parseError == "INLINE_COMMENT_BEFORE_SEPARATOR"
                            ? "REGEX_COMMENT_BEFORE_SEPARATOR"
                            : "MALFORMED_REGEX_LINE",
                        File = sourceName,
                        Line = lineNumber,
                        Message = parseError == "INLINE_COMMENT_BEFORE_SEPARATOR"
                            ? "An unescaped '//' comment begins before the key/value separator."
                            : "The regex translation line has no valid unescaped '=' key/value separator.",
                        Snippet = line.Length > 180 ? line[..180] : line,
                        SuggestedFix = "Use the form r:pattern=replacement or sr:pattern=replacement. Escape literal equals signs as '\\='."
                    });
                }
                else if (parseError == "INVALID_UNICODE_ESCAPE")
                {
                    inventory.Issues.Add(new LintIssue
                    {
                        Severity = "ERROR",
                        Code = "INVALID_UNICODE_ESCAPE",
                        File = sourceName,
                        Line = lineNumber,
                        Message = "The line contains an incomplete or invalid \\uXXXX escape.",
                        Snippet = line.Length > 180 ? line[..180] : line,
                        SuggestedFix = "Use exactly four hexadecimal digits after \\u, or remove the malformed escape."
                    });
                }
                continue;
            }

            bool isSplit = key.StartsWith("sr:", StringComparison.Ordinal);
            bool isRegex = isSplit || key.StartsWith("r:", StringComparison.Ordinal);
            if (isRegex)
            {
                string kind = isSplit ? "sr" : "r";
                string rawPattern = key[(isSplit ? 3 : 2)..];
                var (pattern, wasQuoted, quoteValid) = StripOptionalQuotes(rawPattern);
                string rawReplacement = value;
                if (isSplit && rawReplacement.StartsWith("sr:", StringComparison.Ordinal))
                    rawReplacement = rawReplacement[3..];
                else if (!isSplit && rawReplacement.StartsWith("r:", StringComparison.Ordinal))
                    rawReplacement = rawReplacement[2..];
                var (replacement, _, replacementQuoteValid) = StripOptionalQuotes(rawReplacement);

                if (!quoteValid || !replacementQuoteValid)
                {
                    inventory.Issues.Add(new LintIssue
                    {
                        Severity = "ERROR",
                        Code = !quoteValid ? "UNCLOSED_REGEX_QUOTE" : "UNCLOSED_REPLACEMENT_QUOTE",
                        File = sourceName,
                        Line = lineNumber,
                        Message = !quoteValid
                            ? "The regex key opens a quote but has no matching closing quote."
                            : "The regex replacement opens a quote but has no matching closing quote.",
                        Snippet = line.Length > 180 ? line[..180] : line,
                        SuggestedFix = "Add the missing closing double quote, or remove the opening quote. The source line was not changed."
                    });
                    continue;
                }

                string scope = config.EnableTranslationScoping ? currentScope : "";
                var rule = new RegexRule
                {
                    Kind = kind,
                    Pattern = pattern,
                    Replacement = replacement,
                    SourceFile = sourceName,
                    LineNumber = lineNumber,
                    Scope = scope,
                    WasQuoted = wasQuoted,
                    NormalizedPattern = RegexAnalyzer.NormalizePattern(kind, pattern)
                };

                inventory.RegexRulesFound++;
                string dedupeKey = kind + "\0" + scope + "\0" + rule.NormalizedPattern;
                if (!seenRegexes.Add(dedupeKey))
                {
                    inventory.DuplicateRegexRules++;
                    inventory.Issues.Add(new LintIssue
                    {
                        Severity = "WARNING",
                        Code = "DUPLICATE_REGEX_PATTERN",
                        File = sourceName,
                        Line = rule.LineNumber,
                        Message = "This regex duplicates an earlier rule in the same scope. XUAT keeps the first registered copy.",
                        Snippet = line.Length > 180 ? line[..180] : line,
                        SuggestedFix = "Remove the duplicate rule, or place it in a deliberately different translation scope."
                    });
                    continue;
                }

                RegexAnalyzer.CompileAndLintRule(rule, inventory, regexTimeoutMs);
                if (isSplit)
                    inventory.SplitRules.Add(rule);
                else
                    inventory.RegularRules.Add(rule);
            }
            else
            {
                inventory.StaticEntriesTotal++;
                if (inventory.StaticEntries.ContainsKey(key))
                    inventory.StaticDuplicates++;
                inventory.StaticEntries[key] = value;
            }
        }
    }

    // Mirrors TextHelper.ReadTranslationLineAndDecode from XUnity.AutoTranslator.
    private static bool TryReadTranslationLineAndDecode(
        string line,
        out string key,
        out string value,
        out string? error)
    {
        key = "";
        value = "";
        error = null;

        if (string.IsNullOrEmpty(line))
            return false;

        int partIndex = 0;
        bool escapeNext = false;
        var builder = new StringBuilder(Math.Max(16, line.Length));

        for (int index = 0; index < line.Length; index++)
        {
            char current = line[index];

            if (escapeNext)
            {
                switch (current)
                {
                    case '=':
                    case '\\':
                        builder.Append(current);
                        break;
                    case 'n':
                        builder.Append('\n');
                        break;
                    case 'r':
                        builder.Append('\r');
                        break;
                    case 'u':
                        if (index + 4 < line.Length &&
                            ushort.TryParse(
                                line.AsSpan(index + 1, 4),
                                System.Globalization.NumberStyles.HexNumber,
                                System.Globalization.CultureInfo.InvariantCulture,
                                out ushort code))
                        {
                            builder.Append((char)code);
                            index += 4;
                        }
                        else
                        {
                            error = "INVALID_UNICODE_ESCAPE";
                            return false;
                        }
                        break;
                    default:
                        builder.Append('\\').Append(current);
                        break;
                }

                escapeNext = false;
            }
            else if (current == '\\')
            {
                escapeNext = true;
            }
            else if (current == '=')
            {
                if (partIndex > 0)
                    return false;

                key = builder.ToString();
                builder.Clear();
                partIndex++;
            }
            else if (current == '%')
            {
                if (index + 2 < line.Length && line[index + 1] == '3' && line[index + 2] == 'D')
                {
                    builder.Append('=');
                    index += 2;
                }
                else
                {
                    builder.Append(current);
                }
            }
            else if (current == '/')
            {
                if (index + 1 < line.Length && line[index + 1] == '/')
                {
                    if (partIndex == 1)
                    {
                        value = builder.ToString();
                        return true;
                    }

                    error = "INLINE_COMMENT_BEFORE_SEPARATOR";
                    return false;
                }

                builder.Append(current);
            }
            else
            {
                builder.Append(current);
            }
        }

        if (partIndex != 1)
            return false;

        value = builder.ToString();
        return true;
    }

    private static (string Value, bool WasQuoted, bool IsValid) StripOptionalQuotes(string input)
    {
        if (input.Length == 0 || input[0] != '"')
            return (input, false, true);

        int startQuote = input.IndexOf('"');
        if (startQuote < 0)
            return (input, false, true);

        int endQuote = input.LastIndexOf('"');
        if (endQuote == startQuote)
            return (input, true, false);

        return (input.Substring(startQuote + 1, endQuote - startQuote - 1), true, true);
    }
}
