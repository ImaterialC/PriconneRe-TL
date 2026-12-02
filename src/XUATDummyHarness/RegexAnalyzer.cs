using System.Text.RegularExpressions;

namespace ImaterialC.XUATDummyHarness;

internal static class RegexAnalyzer
{
    private static readonly Regex TypoPrefix = new(
        @"^(?:R:|SR:|Sr:|sR:|rs:|RS:|r\s+:|sr\s+:)",
        RegexOptions.Compiled | RegexOptions.CultureInvariant,
        TimeSpan.FromMilliseconds(100));

    private static readonly Regex NumericReplacement = new(
        @"(?<!\$)\$(?:\{(?<braced>\d+)\}|(?<plain>\d+))",
        RegexOptions.Compiled | RegexOptions.CultureInvariant,
        TimeSpan.FromMilliseconds(100));

    private static readonly Regex NamedReplacement = new(
        @"(?<!\$)\$\{(?<name>[A-Za-z_][A-Za-z0-9_]*)\}",
        RegexOptions.Compiled | RegexOptions.CultureInvariant,
        TimeSpan.FromMilliseconds(100));

    private static readonly Regex PythonBackReference = new(
        @"(?<!\\)\\(?<number>[1-9])",
        RegexOptions.Compiled | RegexOptions.CultureInvariant,
        TimeSpan.FromMilliseconds(100));

    private static readonly Regex NestedQuantifier = new(
        @"\([^)]*[*+][^)]*\)[*+{]",
        RegexOptions.Compiled | RegexOptions.CultureInvariant,
        TimeSpan.FromMilliseconds(100));

    public static bool IsMalformedRegexPrefix(string line) => TypoPrefix.IsMatch(line);

    public static bool LooksLikeUnescapedEqualsSplit(string line)
    {
        int prefixLength = line.StartsWith("sr:", StringComparison.Ordinal) ? 3 :
            line.StartsWith("r:", StringComparison.Ordinal) ? 2 : 0;
        if (prefixLength == 0 || (prefixLength < line.Length && line[prefixLength] == '"'))
            return false;

        bool escaped = false;
        int firstSeparator = -1;
        for (int index = prefixLength; index < line.Length; index++)
        {
            char current = line[index];
            if (escaped)
            {
                escaped = false;
                continue;
            }

            if (current == '\\')
            {
                escaped = true;
                continue;
            }

            if (current == '=')
            {
                firstSeparator = index;
                break;
            }
        }

        if (firstSeparator < 0)
            return false;

        string apparentPattern = line.Substring(prefixLength, firstSeparator - prefixLength);
        int lastOpenAngle = apparentPattern.LastIndexOf('<');
        if (lastOpenAngle < 0 ||
            apparentPattern.IndexOf('>', lastOpenAngle) >= 0)
            return false;

        string remaining = line[(firstSeparator + 1)..];
        return remaining.Contains('>', StringComparison.Ordinal) &&
               ContainsUnescapedEquals(remaining);
    }

    private static bool ContainsUnescapedEquals(string value)
    {
        bool escaped = false;
        foreach (char current in value)
        {
            if (escaped)
            {
                escaped = false;
                continue;
            }

            if (current == '\\')
            {
                escaped = true;
                continue;
            }

            if (current == '=')
                return true;
        }

        return false;
    }

    public static string NormalizePattern(string kind, string pattern)
    {
        if (!kind.Equals("sr", StringComparison.Ordinal))
            return pattern;

        string normalized = pattern;
        if (!normalized.StartsWith("^", StringComparison.Ordinal))
            normalized = "^" + normalized;
        if (!normalized.EndsWith("$", StringComparison.Ordinal))
            normalized += "$";

        return normalized;
    }

    public static void CompileAndLintRule(RegexRule rule, TextInventory inventory, int timeoutMs)
    {
        if (string.IsNullOrEmpty(rule.Pattern))
        {
            rule.CompileStatus = "invalid";
            AddIssue(inventory.Issues, "ERROR", "EMPTY_REGEX_PATTERN", rule,
                "The regex pattern is empty.",
                "Add a valid .NET regex pattern, or remove the empty rule.");
            return;
        }

        if (string.IsNullOrEmpty(rule.Replacement))
        {
            AddIssue(inventory.Issues, "WARNING", "EMPTY_REPLACEMENT", rule,
                "The regex replacement is empty. Every match will be replaced with an empty string.",
                "Set an intentional replacement. An empty value is valid only when deleting matched text is intended.");
        }

        int lastOpenAngle = rule.Pattern.LastIndexOf('<');
        if (!rule.WasQuoted &&
            lastOpenAngle >= 0 &&
            rule.Pattern.IndexOf('>', lastOpenAngle) < 0 &&
            rule.Replacement.IndexOf('=') >= 0)
        {
            AddIssue(inventory.Issues, "ERROR", "UNESCAPED_EQUALS_SPLIT", rule,
                "An unescaped '=' appears to have split an intended regex key early, for example inside a rich-text tag such as <color=#fff>.",
                "Escape the equals sign as '\\=' in the source line. XUAT uses the first unescaped '=' as the key/value separator.");
        }

        long compileStart = System.Diagnostics.Stopwatch.GetTimestamp();
        try
        {
            rule.Compiled = new Regex(
                rule.NormalizedPattern,
                RegexOptions.Compiled,
                TimeSpan.FromMilliseconds(Math.Clamp(timeoutMs, 1, 1000)));
            rule.CaptureGroupCount = rule.Compiled.GetGroupNumbers().Length - 1;
            rule.GroupNames = rule.Compiled.GetGroupNames();
            rule.CompileStatus = "ok";
        }
        catch (ArgumentException exception)
        {
            rule.CompileStatus = "invalid";
            rule.CompileError = exception.Message;
            (int? offset, string reason) = ParseRegexError(exception.Message);
            inventory.Issues.Add(new LintIssue
            {
                Severity = "ERROR",
                Code = "INVALID_REGEX_SYNTAX",
                File = rule.SourceFile,
                Line = rule.LineNumber,
                Message = "The .NET regex compiler rejected this pattern. " + reason,
                Snippet = $"{rule.Kind}:{rule.Pattern}",
                SuggestedFix = BuildSyntaxSuggestion(exception.Message),
                PatternOffset = offset
            });
            return;
        }
        finally
        {
            inventory.RegexCompileMs += RegexTextScannerTimer.ElapsedMilliseconds(compileStart);
        }

        rule.RiskFlags = AnalyzeRisks(rule.NormalizedPattern);

        try
        {
            if (rule.Compiled!.IsMatch(string.Empty))
            {
                rule.MatchesEmpty = true;
                AddIssue(inventory.Issues,
                    rule.Kind == "sr" ? "ERROR" : "WARNING",
                    "REGEX_MATCHES_EMPTY_STRING",
                    rule,
                    rule.Kind == "sr"
                        ? "The split regex matches an empty input. Recursive parsing can repeatedly produce empty or unchanged fragments."
                        : "The regular regex matches an empty string and may match unexpectedly broad inputs.",
                    "Make at least one meaningful character mandatory. For a splitter, ensure every required capture group consumes non-empty text.");
            }
        }
        catch (RegexMatchTimeoutException)
        {
            AddIssue(inventory.Issues, "WARNING", "REGEX_EMPTY_PROBE_TIMEOUT", rule,
                "The empty-string validation probe exceeded its timeout.",
                "Review nested quantifiers and broad wildcards. This probe was stopped at the configured timeout.");
        }

        ValidateReplacement(rule, inventory.Issues);

        if (rule.Kind == "sr")
        {
            if (rule.CaptureGroupCount == 0)
            {
                AddIssue(inventory.Issues, "WARNING", "SR_REGEX_WITHOUT_CAPTURE_GROUP", rule,
                    "The split regex has no capture groups. XUAT cannot extract separate translatable fragments from this match.",
                    "Add one or more capturing groups around the text fragments that should be translated, or change the prefix to r: if this is a replacement regex.");
            }
            else if (!ReplacementUsesCapture(rule.Replacement))
            {
                AddIssue(inventory.Issues, "WARNING", "SR_UNUSED_CAPTURE_GROUPS", rule,
                    "The split regex defines capture groups, but its replacement does not reference any captured value.",
                    "Reference the intended group using $1, $2, or a named group token such as " + "$" + "{groupName}.");
            }
        }

        if (rule.RiskFlags.Contains("nested_quantifier_backtracking"))
        {
            AddIssue(inventory.Issues, "WARNING", "NESTED_QUANTIFIER_BACKTRACKING_RISK", rule,
                "A quantified group contains another quantifier. Some near-miss strings can trigger excessive backtracking.",
                "Tighten character classes and anchors. Consider an atomic group (?>...) where semantics allow it, then validate against real cache-miss samples.");
        }

        if (rule.RiskFlags.Contains("unanchored_wildcard"))
        {
            AddIssue(inventory.Issues, "INFO", "UNANCHORED_WILDCARD", rule,
                "The pattern contains a broad wildcard and is not start-anchored. It may be evaluated against many unrelated cache misses.",
                "Anchor the expression with ^ and/or $ when the match is intended to describe the whole UI string.");
        }

        if (rule.RiskFlags.Contains("multiple_wildcards"))
        {
            AddIssue(inventory.Issues, "WARNING", "MULTIPLE_BROAD_WILDCARDS", rule,
                "The pattern contains several broad wildcards. This can increase backtracking work on long strings.",
                "Replace broad wildcards with narrower character classes and bound repetitions where practical.");
        }
    }

    private static void ValidateReplacement(RegexRule rule, List<LintIssue> issues)
    {
        if (rule.Compiled is null)
            return;

        var groupNames = new HashSet<string>(rule.GroupNames, StringComparer.Ordinal);
        string cleaned = rule.Replacement.Replace("$$", "", StringComparison.Ordinal);

        foreach (Match match in NumericReplacement.Matches(cleaned))
        {
            string digits = match.Groups["braced"].Success
                ? match.Groups["braced"].Value
                : match.Groups["plain"].Value;

            if (!int.TryParse(digits, out int groupNumber))
                continue;

            if (!groupNames.Contains(groupNumber.ToString(System.Globalization.CultureInfo.InvariantCulture)))
            {
                AddIssue(issues, "ERROR", "BACKREF_OUT_OF_BOUNDS", rule,
                    "The replacement references group " + "$" + groupNumber +
                    $", but the pattern defines only {rule.CaptureGroupCount} capture group(s).",
                    "Change the group reference to an existing capture such as $1, or add the missing capture group.");
            }
        }

        foreach (Match match in NamedReplacement.Matches(cleaned))
        {
            string name = match.Groups["name"].Value;
            if (!groupNames.Contains(name))
            {
                AddIssue(issues, "ERROR", "UNDEFINED_NAMED_BACKREF", rule,
                    "The replacement references named group " + "$" + "{" + name +
                    "}, but the pattern does not define that group.",
                    "Rename the replacement token to a group that exists, or add the named capture group to the pattern.");
            }
        }

        Match pythonBackReference = PythonBackReference.Match(cleaned);
        if (pythonBackReference.Success)
        {
            string number = pythonBackReference.Groups["number"].Value;
            AddIssue(issues, "WARNING", "PYTHON_STYLE_BACKREF", rule,
                "The replacement contains a backslash-number token. XUAT uses .NET replacement syntax such as " +
                "$" + number + ", not Python backreference syntax.",
                "Replace the backslash-number token with " + "$" + number + " if you intended to insert that capture group.");
        }

        if (rule.Kind == "sr")
        {
            if (rule.GroupNames.Any(name => name.EndsWith("_i", StringComparison.Ordinal)))
            {
                AddIssue(issues, "INFO", "SR_IGNORED_CAPTURE_GROUPS", rule,
                    "Groups whose names end in '_i' are passed through without translation by XUAT.",
                    "Use the '_i' suffix only for fragments that must be preserved verbatim.");
            }

            if (LooksLikeSelfLoop(rule))
            {
                AddIssue(issues, "ERROR", "SR_SELF_LOOP_RISK", rule,
                    "This split regex appears to capture the complete input and reinsert it unchanged. Recursive parsing can revisit the same text until the recursion guard is reached.",
                    "Capture a smaller fragment, or mark verbatim groups with a named suffix '_i'. Do not split and re-emit the complete input unchanged.");
            }
        }
    }

    private static bool ReplacementUsesCapture(string replacement)
    {
        return NumericReplacement.IsMatch(replacement) || NamedReplacement.IsMatch(replacement);
    }

    private static bool LooksLikeSelfLoop(RegexRule rule)
    {
        if (rule.Compiled is null)
            return false;

        string replacement = rule.Replacement.Trim();
        foreach (string groupName in rule.GroupNames.Where(name => name != "0"))
        {
            string token = int.TryParse(groupName, out int number) && number > 0
                ? "$" + number
                : "$" + "{" + groupName + "}";

            if (!string.Equals(replacement, token, StringComparison.Ordinal))
                continue;

            foreach (string probe in new[] { "LOOP_TEST_123", "Japanese text sample", "A B C 123" })
            {
                try
                {
                    Match match = rule.Compiled.Match(probe);
                    if (match.Success &&
                        match.Groups[groupName].Success &&
                        string.Equals(match.Groups[groupName].Value, probe, StringComparison.Ordinal))
                        return true;
                }
                catch (RegexMatchTimeoutException)
                {
                    return false;
                }
            }
        }

        return false;
    }

    private static List<string> AnalyzeRisks(string pattern)
    {
        var flags = new List<string>();

        if (!pattern.StartsWith("^", StringComparison.Ordinal) &&
            (pattern.Contains(".*", StringComparison.Ordinal) || pattern.Contains(".+", StringComparison.Ordinal)))
            flags.Add("unanchored_wildcard");

        if (NestedQuantifier.IsMatch(pattern))
            flags.Add("nested_quantifier_backtracking");

        if (CountOccurrences(pattern, ".*") + CountOccurrences(pattern, ".+") >= 3)
            flags.Add("multiple_wildcards");

        if (pattern.Contains("(?=", StringComparison.Ordinal) ||
            pattern.Contains("(?!", StringComparison.Ordinal) ||
            pattern.Contains("(?<=", StringComparison.Ordinal) ||
            pattern.Contains("(?<!", StringComparison.Ordinal))
            flags.Add("lookaround");

        if (pattern.Contains("(?>", StringComparison.Ordinal))
            flags.Add("atomic_group");

        return flags;
    }

    private static int CountOccurrences(string text, string value)
    {
        int count = 0;
        int offset = 0;
        while ((offset = text.IndexOf(value, offset, StringComparison.Ordinal)) >= 0)
        {
            count++;
            offset += value.Length;
        }
        return count;
    }

    private static (int? Offset, string Reason) ParseRegexError(string message)
    {
        Match match = Regex.Match(message, @"(?:offset|position)\s+(?<n>\d+)", RegexOptions.IgnoreCase);
        int? offset = match.Success && int.TryParse(match.Groups["n"].Value, out int parsed)
            ? parsed
            : null;

        return (offset, message);
    }

    private static string BuildSyntaxSuggestion(string message)
    {
        string lower = message.ToLowerInvariant();
        if (lower.Contains("unmatched") || lower.Contains("too many )") || lower.Contains("not enough )"))
            return "Check opening and closing parentheses. Escape literal parentheses as \\( and \\).";
        if (lower.Contains("character class") || lower.Contains("]"))
            return "Check the opening '[' and closing ']' of every character class.";
        if (lower.Contains("quantifier") || lower.Contains("nothing to repeat"))
            return "Place each quantifier after a valid atom, group, or character class.";
        if (lower.Contains("escape"))
            return "Check the backslash sequence. XUAT uses the .NET regular-expression dialect.";
        return "Review the .NET regex parser message. The original source file was not modified.";
    }

    private static void AddIssue(
        List<LintIssue> issues,
        string severity,
        string code,
        RegexRule rule,
        string message,
        string suggestedFix)
    {
        issues.Add(new LintIssue
        {
            Severity = severity,
            Code = code,
            File = rule.SourceFile,
            Line = rule.LineNumber,
            Message = message,
            Snippet = $"{rule.Kind}:{rule.Pattern}={rule.Replacement}",
            SuggestedFix = suggestedFix
        });
    }
}

internal static class RegexTextScannerTimer
{
    public static double ElapsedMilliseconds(long startTicks)
    {
        return (System.Diagnostics.Stopwatch.GetTimestamp() - startTicks) * 1000.0 /
               System.Diagnostics.Stopwatch.Frequency;
    }
}
