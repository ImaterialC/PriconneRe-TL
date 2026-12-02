#!/usr/bin/env python3
"""
PriconneRe-TL XUnity.AutoTranslator (XUAT) Load & Runtime Benchmark Tool
- Automatically locates BepInEx and parses AutoTranslatorConfig.ini
- Scans the configured XUAT text directory, including TXT files and TXT entries in ZIP packages
- Audits all r: and sr: regex rules for syntax errors, invalid backreferences, and recursion loops
- Models progressive recursion scan depth (1x, 2x, ..., up to MaxTextParserRecursion guardrail)
- Replays XUAT recursive PNG/ZIP texture loading, filename hash checks, XUAT 10-hex SHA1,
  and in-memory retention of modified images.
- Estimates synchronous startup blocking time and optionally calibrates it from Unity/BepInEx logs.
"""

from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes
import hashlib
import json
import os
import random
import statistics
import struct
import sys
import time
import zipfile
import zlib
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

try:
    import regex as re_engine  # Optional: supports full .NET syntax (\p{...}, variable lookbehind)
    REGEX_BACKEND = "regex (full .NET-compatible)"
except ImportError:
    import re as re_engine
    REGEX_BACKEND = "re (Python stdlib)"


# =============================================================================
# 1. PROCESS MEMORY MEASUREMENT (WINDOWS NATIVE + CROSS-PLATFORM FALLBACK)
# =============================================================================

class _PROCESS_MEMORY_COUNTERS_EX(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.wintypes.DWORD),
        ("PageFaultCount", ctypes.wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
        ("PrivateUsage", ctypes.c_size_t),
    ]


def get_process_rss_mb() -> float:
    """Returns current process working-set / private memory usage in MiB."""
    if os.name == "nt":
        try:
            psapi = ctypes.WinDLL("psapi")
            kernel32 = ctypes.WinDLL("kernel32")
            GetCurrentProcess = kernel32.GetCurrentProcess
            GetCurrentProcess.restype = ctypes.wintypes.HANDLE
            GetProcessMemoryInfo = psapi.GetProcessMemoryInfo
            GetProcessMemoryInfo.argtypes = [
                ctypes.wintypes.HANDLE,
                ctypes.POINTER(_PROCESS_MEMORY_COUNTERS_EX),
                ctypes.wintypes.DWORD,
            ]
            GetProcessMemoryInfo.restype = ctypes.wintypes.BOOL

            counters = _PROCESS_MEMORY_COUNTERS_EX()
            counters.cb = ctypes.sizeof(_PROCESS_MEMORY_COUNTERS_EX)
            if GetProcessMemoryInfo(GetCurrentProcess(), ctypes.byref(counters), counters.cb):
                return counters.WorkingSetSize / (1024 * 1024)
        except Exception:
            pass
    try:
        import resource  # type: ignore
        rss_kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return rss_kb / 1024.0
    except Exception:
        return 0.0


# =============================================================================
# 2. DATA STRUCTURES & XUAT CONFIGURATION
# =============================================================================

@dataclass
class XUATConfig:
    bepinex_dir: Path
    ini_path: Optional[Path] = None
    max_text_parser_recursion: int = 1
    cache_regex_lookups: bool = False
    cache_regex_pattern_results: bool = False
    cache_parsed_translations: bool = False
    cache_whitespace_differences: bool = False
    enable_texture_translation: bool = True
    load_unmodified_textures: bool = False
    cache_textures_in_memory: bool = True
    texture_hash_strategy: str = "FromImageName"
    texture_hash_data_pattern: str = ""
    text_directory: str = r"Translation\{Lang}\Text"
    texture_directory: str = r"Translation\{Lang}\Texture"


@dataclass
class LintIssue:
    severity: str  # "ERROR", "WARNING", "INFO"
    code: str
    file: str
    line: int
    message: str
    snippet: str = ""


@dataclass
class RegexRule:
    kind: str  # "r" or "sr"
    pattern: str
    replacement: str
    source_file: str
    line_no: int
    quoted_key: bool = False
    scope: Optional[str] = None
    compiled: Any = None
    capture_groups: int = 0
    named_groups: Set[str] = field(default_factory=set)
    compile_status: str = "ok"  # "ok", "dotnet_only", "invalid"
    compile_error: str = ""
    matches_empty: bool = False
    risk_flags: List[str] = field(default_factory=list)


@dataclass
class TextInventory:
    txt_files: List[Path] = field(default_factory=list)
    zip_files: List[Path] = field(default_factory=list)
    ignored_files: List[Path] = field(default_factory=list)
    total_text_bytes: int = 0
    raw_lines: int = 0
    blank_lines: int = 0
    comment_lines: int = 0
    directive_lines: int = 0
    malformed_lines: int = 0
    static_entries_total: int = 0
    static_entries_unique: int = 0
    static_duplicates: int = 0
    static_dict: Dict[str, str] = field(default_factory=dict)
    r_rules: List[RegexRule] = field(default_factory=list)
    sr_rules: List[RegexRule] = field(default_factory=list)
    lint_issues: List[LintIssue] = field(default_factory=list)


@dataclass
class TextureFileMeta:
    path: Path
    size_bytes: int
    location: str  # "root" (Master datamine), "subfolder" (Client active), or "dump"
    subfolder: str
    hash_mode: str  # "1-hash", "2-hash", or "unhashed"
    lookup_key: str
    original_hash: Optional[str]


@dataclass
class TextureInventory:
    root_pngs: List[TextureFileMeta] = field(default_factory=list)       # Master-only (Texture\*.png)
    subfolder_pngs: List[TextureFileMeta] = field(default_factory=list)  # Client active (Texture\<sub\>\*.png)
    dump_pngs: List[TextureFileMeta] = field(default_factory=list)       # Texture\[Dump]\*.png
    other_files_root: int = 0
    other_files_sub: int = 0
    subfolder_breakdown: Dict[str, Tuple[int, int]] = field(default_factory=dict)


# =============================================================================
# 3. BEPINEX DISCOVERY & INI PARSER
# =============================================================================

def discover_bepinex_dir(start_path: Path) -> Optional[Path]:
    """
    Locates the BepInEx directory starting from start_path:
    Checks start_path itself, start_path/BepInEx, start_path/src/BepInEx, and parent levels.
    """
    p = start_path.resolve()
    candidates = [
        p if p.name.lower() == "bepinex" else None,
        p / "BepInEx",
        p / "src" / "BepInEx",
        p.parent / "BepInEx",
        p.parent / "src" / "BepInEx",
        p.parent / "PriconneRe-TL" / "src" / "BepInEx",
    ]
    for c in candidates:
        if c is not None and c.is_dir():
            return c.resolve()
    return None


def parse_bool(val: str, default: bool = False) -> bool:
    v = val.strip().lower()
    if v in ("true", "1", "yes"):
        return True
    if v in ("false", "0", "no"):
        return False
    return default


def load_xuat_config(bepinex_dir: Path) -> XUATConfig:
    cfg = XUATConfig(bepinex_dir=bepinex_dir)
    ini_path = bepinex_dir / "config" / "AutoTranslatorConfig.ini"
    if not ini_path.exists():
        return cfg

    cfg.ini_path = ini_path
    with ini_path.open("r", encoding="utf-8-sig", errors="replace") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith(";") or line.startswith("#") or line.startswith("["):
                continue
            if "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            if ";" in val and key not in ("DuplicateTextureNames", "RomajiPostProcessing", "TranslationPostProcessing"):
                val = val.split(";", 1)[0]
            val = val.strip()

            kl = key.lower()
            if kl == "maxtextparserrecursion":
                try:
                    cfg.max_text_parser_recursion = max(1, int(val))
                except ValueError:
                    pass
            elif kl == "cacheregexlookups":
                cfg.cache_regex_lookups = parse_bool(val)
            elif kl == "cacheregexpatternresults":
                cfg.cache_regex_pattern_results = parse_bool(val)
            elif kl == "cacheparsedtranslations":
                cfg.cache_parsed_translations = parse_bool(val)
            elif kl == "cachewhitespacedifferences":
                cfg.cache_whitespace_differences = parse_bool(val)
            elif kl == "enabletexturetranslation":
                cfg.enable_texture_translation = parse_bool(val, True)
            elif kl == "loadunmodifiedtextures":
                cfg.load_unmodified_textures = parse_bool(val, False)
            elif kl == "cachetexturesinmemory":
                cfg.cache_textures_in_memory = parse_bool(val, True)
            elif kl == "directory":
                cfg.text_directory = val
            elif kl == "texturehashgenerationstrategy":
                cfg.texture_hash_strategy = val
            elif kl == "texturehashdatapattern":
                cfg.texture_hash_data_pattern = val
            elif kl == "texturedirectory":
                cfg.texture_directory = val
    return cfg


# =============================================================================
# 4. XUAT TEXT SYNTAX PARSER & REGEX LINTER
# =============================================================================

TYPO_PREFIX_RE = re_engine.compile(r"^(?:R:|SR:|Sr:|sR:|rs:|RS:|r\s+:|sr\s+:)")


def split_xuat_key_value(line: str) -> Tuple[Optional[Tuple[str, str]], Optional[str]]:
    """
    Splits an XUAT translation line into (key, value) following XUnity.AutoTranslator rules:
    - Ignores escaped '=' ('\\=').
    - Supports quoted regex keys r:"pattern"=replacement and sr:"pattern"=replacement.
    """
    in_quotes = False
    is_regex_prefix = line.startswith("r:") or line.startswith("sr:")
    start_idx = 0

    if is_regex_prefix:
        prefix_end = 3 if line.startswith("sr:") else 2
        if len(line) > prefix_end and line[prefix_end] == '"':
            in_quotes = True
            start_idx = prefix_end + 1

    i = start_idx
    n = len(line)
    while i < n:
        ch = line[i]
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if in_quotes:
            if ch == '"':
                in_quotes = False
            i += 1
            continue
        if ch == "=":
            return (line[:i], line[i + 1:]), None
        i += 1

    if in_quotes:
        return None, "UNCLOSED_QUOTE_IN_REGEX"
    return None, "MISSING_EQUALS_SEPARATOR"


def strip_optional_quotes(s: str) -> Tuple[str, bool]:
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        return s[1:-1], True
    return s, False


def check_structural_regex_balance(pattern: str) -> Optional[str]:
    """Validates structural bracket/parenthesis balance and trailing backslashes."""
    in_char_class = False
    paren_depth = 0
    i = 0
    n = len(pattern)

    while i < n:
        ch = pattern[i]
        if ch == "\\":
            if i + 1 >= n:
                return "Trailing unescaped backslash '\\' at end of pattern."
            i += 2
            continue
        if in_char_class:
            if ch == "]":
                in_char_class = False
        else:
            if ch == "[":
                in_char_class = True
                if i + 1 < n and pattern[i + 1] == "]":
                    i += 1
                elif i + 2 < n and pattern[i + 1] == "^" and pattern[i + 2] == "]":
                    i += 2
            elif ch == "(":
                paren_depth += 1
            elif ch == ")":
                paren_depth -= 1
                if paren_depth < 0:
                    return "Unmatched closing parenthesis ')'."
        i += 1

    if in_char_class:
        return "Unclosed character class '['."
    if paren_depth > 0:
        return f"Unclosed opening parenthesis '(' ({paren_depth} unclosed)."
    return None


def convert_dotnet_regex_for_python(pattern: str) -> str:
    """Converts .NET named groups (?<name>...) and backreferences \\k<name> to Python syntax."""
    p = re_engine.sub(r"\(\?<([A-Za-z_][A-Za-z0-9_]*)>", r"(?P<\1>", pattern)
    p = re_engine.sub(r"\\k<([A-Za-z_][A-Za-z0-9_]*)>", r"(?P=\1)", p)
    return p


def analyze_regex_risks(pattern: str) -> List[str]:
    flags = []
    if not pattern.startswith("^") and (".*" in pattern or ".+" in pattern):
        flags.append("unanchored_wildcard")
    if re_engine.search(r"\([^)]*[+*][^)]*\)[+*]", pattern):
        flags.append("nested_quantifier_backtracking")
    if pattern.count(".*") + pattern.count(".+") >= 3:
        flags.append("multi_wildcard_3+")
    if "(?=" in pattern or "(?!" in pattern or "(?<=" in pattern or "(?<!" in pattern:
        flags.append("lookaround")
    return flags


DOTNET_ONLY_HINTS = (
    "look-behind",
    "fixed width",
    "bad escape \\p",
    "bad escape \\P",
    "character property",
    "unknown unicode property",
    "atomic group",
)

DOTNET_SYNTAX_MARKERS = re_engine.compile(r"\\[pP]\{|\(\?>|\(\?<[^!=]")
DOTNET_NAMED_GROUP_RE = re_engine.compile(r"\(\?<([A-Za-z_][A-Za-z0-9_]*)>")
DOTNET_NUM_BACKREF_RE = re_engine.compile(r"(?<!\$)\$(?:\{(\d+)\}|(\d+))")
DOTNET_NAMED_BACKREF_RE = re_engine.compile(r"(?<!\$)\$\{([A-Za-z_][A-Za-z0-9_]*)\}")
PYTHON_BACKREF_RE = re_engine.compile(r"(?<!\\)\\([1-9])")
SELF_LOOP_FULL_CAPTURE_RE = re_engine.compile(r"^\^?\((?:\?<[^>]+>)?(?:\.\*|\.\+|\[\\s\\S\][+*])\)\$?$")


def compile_and_lint_regex_rule(rule: RegexRule, issues: List[LintIssue]) -> None:
    rule.risk_flags = analyze_regex_risks(rule.pattern)
    rule.named_groups = set(DOTNET_NAMED_GROUP_RE.findall(rule.pattern))
    snippet = f"{rule.kind}:{rule.pattern[:60]}={rule.replacement[:40]}"

    if not rule.pattern:
        rule.compile_status = "invalid"
        issues.append(LintIssue(
            "ERROR", "EMPTY_REGEX_PATTERN", rule.source_file, rule.line_no,
            f"Empty pattern on {rule.kind}: rule.", snippet
        ))
        return

    if rule.replacement == "":
        issues.append(LintIssue(
            "WARNING", "EMPTY_REPLACEMENT", rule.source_file, rule.line_no,
            f"Empty replacement on {rule.kind}: rule (matched text will be stripped to empty string).", snippet
        ))

    if not rule.quoted_key and ("<" in rule.pattern and ">" not in rule.pattern.split("<")[-1]) and "=" in rule.replacement:
        issues.append(LintIssue(
            "ERROR", "UNESCAPED_EQUALS_SPLIT", rule.source_file, rule.line_no,
            "Unescaped '=' detected inside unquoted pattern (e.g. <color=#fff>); key likely split prematurely.",
            snippet,
        ))

    struct_err = check_structural_regex_balance(rule.pattern)
    if struct_err:
        rule.compile_status = "invalid"
        rule.compile_error = struct_err
        issues.append(LintIssue(
            "ERROR", "INVALID_REGEX_SYNTAX", rule.source_file, rule.line_no,
            f"Regex syntax error: {struct_err}", snippet
        ))
        return

    py_pattern = convert_dotnet_regex_for_python(rule.pattern)
    try:
        compiled = re_engine.compile(py_pattern)
        rule.compiled = compiled
        rule.capture_groups = compiled.groups
        rule.compile_status = "ok"
    except Exception as exc:
        msg = str(exc)
        msg_l = msg.lower()
        is_dotnet_only = any(h in msg_l for h in DOTNET_ONLY_HINTS) or bool(DOTNET_SYNTAX_MARKERS.search(rule.pattern))
        if is_dotnet_only:
            rule.compile_status = "dotnet_only"
            rule.compile_error = msg
            rule.capture_groups = len(re_engine.findall(r"(?<!\\)\((?!\?(?:[:=!]|<[=!]))", rule.pattern))
            issues.append(LintIssue(
                "INFO", "DOTNET_ONLY_REGEX", rule.source_file, rule.line_no,
                f"Uses .NET-specific regex feature ({msg}); valid in XUAT/Mono, skipped in Python runtime simulation.",
                snippet,
            ))
        else:
            rule.compile_status = "invalid"
            rule.compile_error = msg
            issues.append(LintIssue(
                "ERROR", "INVALID_REGEX_SYNTAX", rule.source_file, rule.line_no,
                f"Regex compilation failed: {msg}", snippet
            ))
            return

    if rule.compiled is not None:
        try:
            if rule.compiled.search("") is not None:
                rule.matches_empty = True
                sev = "ERROR" if rule.kind == "sr" else "WARNING"
                issues.append(LintIssue(
                    sev, "MATCHES_EMPTY_STRING", rule.source_file, rule.line_no,
                    f"Rule {rule.kind}: matches empty string \"\"! "
                    f"{'High risk of infinite recursion up to MaxTextParserRecursion.' if rule.kind == 'sr' else 'Will match almost every cache-miss string.'}",
                    snippet,
                ))
        except Exception:
            pass

    rep_clean = rule.replacement.replace("$$", "")

    py_brefs = PYTHON_BACKREF_RE.findall(rep_clean)
    if py_brefs:
        issues.append(LintIssue(
            "ERROR", "PYTHON_STYLE_BACKREF", rule.source_file, rule.line_no,
            f"Replacement uses '\\{py_brefs[0]}' (Python syntax). .NET/XUAT requires '${py_brefs[0]}'.",
            snippet,
        ))

    used_num_groups: Set[int] = set()
    for m in DOTNET_NUM_BACKREF_RE.finditer(rep_clean):
        num = int(m.group(1) or m.group(2))
        if num == 0:
            continue
        used_num_groups.add(num)
        if rule.compile_status == "ok" and num > rule.capture_groups:
            issues.append(LintIssue(
                "ERROR", "BACKREF_OUT_OF_BOUNDS", rule.source_file, rule.line_no,
                f"Replacement references '${num}', but pattern only defines {rule.capture_groups} capture group(s).",
                snippet,
            ))

    used_named_groups: Set[str] = set()
    for m in DOTNET_NAMED_BACKREF_RE.finditer(rep_clean):
        gname = m.group(1)
        used_named_groups.add(gname)
        if rule.compile_status == "ok" and gname not in rule.named_groups:
            issues.append(LintIssue(
                "ERROR", "UNDEFINED_NAMED_BACKREF", rule.source_file, rule.line_no,
                f"Replacement references '${{{gname}}}', but named group '(?<{gname}>...)' is not defined in pattern.",
                snippet,
            ))

    if rule.kind == "sr":
        if rule.capture_groups == 0 and rule.compile_status == "ok":
            issues.append(LintIssue(
                "WARNING", "SR_NO_CAPTURE_GROUP", rule.source_file, rule.line_no,
                "Split regex (sr:) defines zero capture groups (...). Nothing is split; use r: or a static entry instead.",
                snippet,
            ))
        elif not used_num_groups and not used_named_groups and rule.compile_status == "ok":
            issues.append(LintIssue(
                "WARNING", "SR_UNUSED_CAPTURE_GROUPS", rule.source_file, rule.line_no,
                "Split regex (sr:) defines capture group(s), but replacement does not reference $1/${...}.",
                snippet,
            ))

        if SELF_LOOP_FULL_CAPTURE_RE.match(rule.pattern.strip()) and rep_clean.strip() in ("$1", "${1}"):
            issues.append(LintIssue(
                "ERROR", "SR_SELF_LOOP_FULL_CAPTURE", rule.source_file, rule.line_no,
                "Split regex (sr:) captures the entire input and re-emits it ($1), causing a self-loop up to MaxTextParserRecursion.",
                snippet,
            ))

    if "nested_quantifier_backtracking" in rule.risk_flags:
        issues.append(LintIssue(
            "WARNING", "CATASTROPHIC_BACKTRACKING_RISK", rule.source_file, rule.line_no,
            "Nested quantifier (e.g. (.+)+ or (.*)*) detected; risks severe CPU backtracking stalls on cache misses.",
            snippet,
        ))



def iter_xuat_text_sources(file_path: Path):
    """
    Yields (source_label, decoded_text) in the order used by XUAT:
    ZIP archives are handled by the caller before loose TXT files; entries
    inside an archive are sorted by name descending. resizer.txt is excluded.
    """
    if file_path.suffix.lower() == ".zip":
        with zipfile.ZipFile(file_path, "r") as archive:
            members = sorted(
                (item for item in archive.infolist()
                 if not item.is_dir()
                 and item.filename.lower().endswith(".txt")
                 and not item.filename.lower().endswith("resizer.txt")),
                key=lambda item: item.filename.casefold(),
                reverse=True,
            )
            for item in members:
                content = archive.read(item).decode("utf-8-sig", errors="replace")
                yield f"{file_path}!{item.filename}", content
    elif file_path.suffix.lower() == ".txt" and not file_path.name.lower().endswith("resizer.txt"):
        yield str(file_path), file_path.read_text(encoding="utf-8-sig", errors="replace")


def scan_zip_translation_inventory(
    inv: TextInventory,
    text_dir: Path,
    seen_regex: Dict[Tuple[str, str, Optional[str]], Tuple[str, int]],
) -> None:
    """Lint and inventory TXT entries stored inside XUAT-supported ZIP packages."""
    for archive_path in sorted(inv.zip_files, key=lambda p: str(p).casefold(), reverse=True):
        try:
            for source_name, content in iter_xuat_text_sources(archive_path):
                rel = source_name
                current_scope: Optional[str] = None
                for line_no, raw in enumerate(content.splitlines(), 1):
                    inv.raw_lines += 1
                    line = raw.rstrip("\r\n")
                    stripped = line.strip()

                    if not stripped:
                        inv.blank_lines += 1
                        continue
                    if stripped.startswith("//"):
                        inv.comment_lines += 1
                        continue
                    if stripped.startswith("#set ") or stripped.startswith("#unset "):
                        inv.directive_lines += 1
                        if stripped.startswith("#set level"):
                            current_scope = stripped
                        elif stripped.startswith("#unset level"):
                            current_scope = None
                        continue

                    if TYPO_PREFIX_RE.match(line):
                        inv.lint_issues.append(LintIssue(
                            "ERROR", "INVALID_REGEX_PREFIX", rel, line_no,
                            "Malformed regex prefix (XUAT is case-sensitive and forbids spaces: must be 'r:' or 'sr:'). "
                            "This line is treated as a literal static key.",
                            line[:90],
                        ))

                    pair, split_err = split_xuat_key_value(line)
                    if pair is None:
                        inv.malformed_lines += 1
                        if split_err == "UNCLOSED_QUOTE_IN_REGEX":
                            inv.lint_issues.append(LintIssue(
                                "ERROR", "UNCLOSED_QUOTE_IN_REGEX", rel, line_no,
                                "Opening quote '\"' after r:/sr: was never closed before '='.",
                                line[:90],
                            ))
                        elif line.startswith("r:") or line.startswith("sr:"):
                            inv.lint_issues.append(LintIssue(
                                "ERROR", "MALFORMED_REGEX_LINE", rel, line_no,
                                "Regex line r:/sr: has no '=' key-value delimiter.",
                                line[:90],
                            ))
                        continue

                    key, val = pair
                    if key.startswith("sr:") or key.startswith("r:"):
                        kind = "sr" if key.startswith("sr:") else "r"
                        raw_pat = key[len(kind) + 1:]
                        pat, was_quoted = strip_optional_quotes(raw_pat)
                        rep, _ = strip_optional_quotes(val)
                        dedup_key = (kind, pat, current_scope)
                        if dedup_key in seen_regex:
                            prev_f, prev_l = seen_regex[dedup_key]
                            inv.lint_issues.append(LintIssue(
                                "WARNING", "DUPLICATE_REGEX_PATTERN", rel, line_no,
                                f"Duplicate {kind}: pattern already defined at {prev_f}:{prev_l} (wastes linear scan slot).",
                                f"{kind}:{pat[:65]}",
                            ))
                        else:
                            seen_regex[dedup_key] = (rel, line_no)

                        rule = RegexRule(kind, pat, rep, rel, line_no, was_quoted, current_scope)
                        compile_and_lint_regex_rule(rule, inv.lint_issues)
                        if kind == "sr":
                            inv.sr_rules.append(rule)
                        else:
                            inv.r_rules.append(rule)
                    else:
                        inv.static_entries_total += 1
                        norm_key = key.replace(r"\=", "=")
                        if norm_key in inv.static_dict:
                            inv.static_duplicates += 1
                        inv.static_dict[norm_key] = val
        except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
            inv.lint_issues.append(LintIssue(
                "ERROR", "INVALID_TRANSLATION_ZIP", str(archive_path.relative_to(text_dir)), 0,
                f"Could not read ZIP translation package: {exc}",
                str(archive_path.name),
            ))


def scan_text_inventory(text_dir: Path) -> TextInventory:
    """
    Strictly scans ONLY BepInEx\\Translation\\<lang>\\Text.
    Other directories (e.g. RedirectedResources, Proxy, Other) are excluded.
    """
    inv = TextInventory()
    if not text_dir.exists():
        return inv

    for root, _, files in os.walk(text_dir):
        root_p = Path(root)
        for fname in sorted(files):
            fpath = root_p / fname
            ext = fpath.suffix.lower()
            if ext == ".txt" and not fname.lower().endswith("resizer.txt"):
                inv.txt_files.append(fpath)
                inv.total_text_bytes += fpath.stat().st_size
            elif ext == ".zip":
                inv.zip_files.append(fpath)
                inv.total_text_bytes += fpath.stat().st_size
            else:
                inv.ignored_files.append(fpath)

    seen_regex: Dict[Tuple[str, str, Optional[str]], Tuple[str, int]] = {}
    # XUAT loads ZIP packages before loose TXT files; preserve that precedence.
    scan_zip_translation_inventory(inv, text_dir, seen_regex)

    for fpath in sorted(inv.txt_files, key=lambda p: str(p).casefold(), reverse=True):
        rel = str(fpath.relative_to(text_dir))
        current_scope: Optional[str] = None
        with fpath.open("r", encoding="utf-8-sig", errors="replace") as f:
            for line_no, raw in enumerate(f, 1):
                inv.raw_lines += 1
                line = raw.rstrip("\r\n")
                stripped = line.strip()

                if not stripped:
                    inv.blank_lines += 1
                    continue
                if stripped.startswith("//"):
                    inv.comment_lines += 1
                    continue
                if stripped.startswith("#set ") or stripped.startswith("#unset "):
                    inv.directive_lines += 1
                    if stripped.startswith("#set level"):
                        current_scope = stripped
                    elif stripped.startswith("#unset level"):
                        current_scope = None
                    continue

                if TYPO_PREFIX_RE.match(line):
                    inv.lint_issues.append(LintIssue(
                        "ERROR", "INVALID_REGEX_PREFIX", rel, line_no,
                        "Malformed regex prefix (XUAT is case-sensitive and forbids spaces: must be 'r:' or 'sr:'). "
                        "This line is treated as a literal static key.",
                        line[:90],
                    ))

                pair, split_err = split_xuat_key_value(line)
                if pair is None:
                    inv.malformed_lines += 1
                    if split_err == "UNCLOSED_QUOTE_IN_REGEX":
                        inv.lint_issues.append(LintIssue(
                            "ERROR", "UNCLOSED_QUOTE_IN_REGEX", rel, line_no,
                            "Opening quote '\"' after r:/sr: was never closed before '='.",
                            line[:90],
                        ))
                    elif line.startswith("r:") or line.startswith("sr:"):
                        inv.lint_issues.append(LintIssue(
                            "ERROR", "MALFORMED_REGEX_LINE", rel, line_no,
                            "Regex line r:/sr: has no '=' key-value delimiter.",
                            line[:90],
                        ))
                    continue

                key, val = pair

                if key.startswith("sr:") or key.startswith("r:"):
                    kind = "sr" if key.startswith("sr:") else "r"
                    raw_pat = key[len(kind) + 1:]
                    pat, was_quoted = strip_optional_quotes(raw_pat)
                    rep, _ = strip_optional_quotes(val)

                    dedup_key = (kind, pat, current_scope)
                    if dedup_key in seen_regex:
                        prev_f, prev_l = seen_regex[dedup_key]
                        inv.lint_issues.append(LintIssue(
                            "WARNING", "DUPLICATE_REGEX_PATTERN", rel, line_no,
                            f"Duplicate {kind}: pattern already defined at {prev_f}:{prev_l} (wastes linear scan slot).",
                            f"{kind}:{pat[:65]}",
                        ))
                    else:
                        seen_regex[dedup_key] = (rel, line_no)

                    rule = RegexRule(kind, pat, rep, rel, line_no, was_quoted, current_scope)
                    compile_and_lint_regex_rule(rule, inv.lint_issues)
                    if kind == "sr":
                        inv.sr_rules.append(rule)
                    else:
                        inv.r_rules.append(rule)
                else:
                    inv.static_entries_total += 1
                    norm_key = key.replace(r"\=", "=")
                    if norm_key in inv.static_dict:
                        inv.static_duplicates += 1
                    inv.static_dict[norm_key] = val

    inv.static_entries_unique = len(inv.static_dict)
    return inv


# =============================================================================
# 5. TEXTURE INVENTORY, HASH/CRC/SIZE CHECKS & CLIENT VS MASTER DIFFERENTIATION
# =============================================================================

# Matches XUAT bracketed hash format: [HASH1] or [KEY-ORIG_HASH]
def parse_texture_filename_hashes(stem: str) -> Tuple[str, str, Optional[str]]:
    """
    Mirrors TextureTranslationCache.RegisterImageFromStream:
    - [HASH] => key=HASH, originalHash=HASH
    - [KEY-ORIGINAL_HASH] => key=KEY, originalHash=ORIGINAL_HASH
    - no brackets or more than one '-' separator => rejected by XUAT.
    The key is not required to be hexadecimal; only the computed content hash is.
    """
    start_hash = stem.rfind("[")
    end_hash = stem.rfind("]")
    if start_hash < 0 or end_hash <= start_hash:
        return "unhashed", stem, None

    parts = stem[start_hash + 1:end_hash].split("-")
    if len(parts) == 1 and parts[0]:
        return "1-hash", parts[0], parts[0]
    if len(parts) == 2 and parts[0] and parts[1]:
        return "2-hash", parts[0], parts[1]
    return "invalid", stem, None


def compute_xuat_sha1_hash(data: bytes) -> str:
    """XUAT HashHelper.Compute: uppercase SHA1 truncated to ten hex characters."""
    return hashlib.sha1(data).hexdigest()[:10].upper()


def inspect_png_header_and_crc(data: bytes) -> Tuple[bool, int, int, int]:
    """
    Optional PNG diagnostic retained for compatibility. XUAT's startup texture
    loader does not validate IHDR CRC; its load decision is based on filename
    hash versus SHA1(data).
    """
    if len(data) < 33 or not data.startswith(PNG_SIGNATURE):
        return False, 0, 0, 0
    chunk_len, chunk_type = struct.unpack(">I4s", data[8:16])
    if chunk_type != b"IHDR" or chunk_len != 13:
        return False, 0, 0, 0
    ihdr_body = data[16:29]
    expected_crc = struct.unpack(">I", data[29:33])[0]
    actual_crc = zlib.crc32(b"IHDR" + ihdr_body) & 0xFFFFFFFF
    width, height = struct.unpack(">II", ihdr_body[:8])
    return (expected_crc == actual_crc), width, height, actual_crc


def scan_texture_inventory(texture_dir: Path) -> TextureInventory:
    """
    Mirrors XUAT GetTextureFiles(): recursively discovers every .png and .zip
    under TextureDirectory. Root files and every subfolder (including [Dump])
    are in scope; ZIP member PNGs are indexed during the benchmark phase.
    """
    inv = TextureInventory()
    if not texture_dir.is_dir():
        return inv

    sub_counts: Dict[str, int] = defaultdict(int)
    sub_bytes: Dict[str, int] = defaultdict(int)

    for dirpath, dirnames, filenames in os.walk(texture_dir):
        dirnames.sort(key=str.casefold)
        current = Path(dirpath)
        try:
            relative = current.relative_to(texture_dir)
        except ValueError:
            continue

        if not relative.parts:
            location = "root"
            top_folder = "(root)"
        else:
            top_folder = relative.parts[0]
            location = "dump" if top_folder.casefold() == "[dump]" else "subfolder"

        for filename in sorted(filenames, key=str.casefold):
            path = current / filename
            extension = path.suffix.lower()
            if extension not in (".png", ".zip"):
                if location == "root":
                    inv.other_files_root += 1
                else:
                    inv.other_files_sub += 1
                continue
            try:
                size = path.stat().st_size
            except OSError:
                continue

            if extension == ".png":
                hash_mode, lookup_key, original_hash = parse_texture_filename_hashes(path.stem)
            else:
                # The archive itself has no texture key; its PNG member names do.
                hash_mode, lookup_key, original_hash = "archive", path.stem, None

            meta = TextureFileMeta(
                path, size, location, top_folder, hash_mode, lookup_key, original_hash
            )
            if location == "root":
                inv.root_pngs.append(meta)
            elif location == "dump":
                inv.dump_pngs.append(meta)
            else:
                inv.subfolder_pngs.append(meta)

            sub_counts[top_folder] += 1
            sub_bytes[top_folder] += size

    for folder in sorted(sub_counts.keys(), key=str.casefold):
        inv.subfolder_breakdown[folder] = (sub_counts[folder], sub_bytes[folder])
    return inv


# =============================================================================
# 6. PROGRESSIVE RECURSION ESCALATION MODEL
# =============================================================================

def geometric_sum(branch: float, levels: int) -> float:
    if levels <= 0:
        return 0.0
    if abs(branch - 1.0) < 1e-9:
        return float(levels)
    return (branch ** levels - 1.0) / (branch - 1.0)


def compute_recursion_analysis(inv: TextInventory, max_recursion: int) -> Dict[str, Any]:
    n_r = len(inv.r_rules)
    n_sr = len(inv.sr_rules)
    single_pass_ops = n_r + n_sr

    sr_groups = [r.capture_groups for r in inv.sr_rules if r.capture_groups > 0]
    min_g = min(sr_groups) if sr_groups else 0
    avg_g = statistics.mean(sr_groups) if sr_groups else 0.0
    max_g = max(sr_groups) if sr_groups else 0
    group_dist = dict(sorted(Counter(r.capture_groups for r in inv.sr_rules).items()))

    step_table = []
    max_splits = max_recursion if n_sr > 0 else 0
    for splits in range(0, max_splits + 1):
        scan_levels = splits + 1
        linear_passes = scan_levels
        avg_passes = geometric_sum(max(1.0, avg_g), scan_levels) if splits > 0 else 1.0
        step_table.append({
            "sr_matches": splits,
            "scan_levels": scan_levels,
            "linear_passes_k1": linear_passes,
            "linear_regex_evals": linear_passes * single_pass_ops,
            "avg_branch_passes": round(avg_passes, 2),
            "avg_branch_regex_evals": round(avg_passes * single_pass_ops, 1),
            "is_max_guardrail": (splits == max_recursion and n_sr > 0),
        })

    return {
        "n_r": n_r,
        "n_sr": n_sr,
        "single_pass_regex_ops": single_pass_ops,
        "max_recursion": max_recursion,
        "sr_capture_groups": {
            "min": min_g,
            "avg": round(avg_g, 2),
            "max": max_g,
            "distribution": group_dist,
        },
        "step_table": step_table,
    }


# =============================================================================
# 7. STARTUP BENCHMARK (IN-MEMORY TEXT & TEXTURE LOADING WITH HASH/CRC/SIZE)
# =============================================================================

def benchmark_text_startup(
    txt_files: List[Path],
    inv: TextInventory,
    retained_memory_store: Dict[str, Any],
    zip_files: Optional[List[Path]] = None,
) -> Dict[str, Any]:
    """
    Replays XUAT's text-file loading pass. XUAT considers recursive TXT and ZIP
    files, decompresses TXT entries from ZIP packages, and compiles r:/sr: rules.
    """
    rss_before = get_process_rss_mb()
    t0 = time.perf_counter()

    loaded_dict: Dict[str, str] = {}
    raw_r: List[str] = []
    raw_sr: List[str] = []
    total_chars = 0
    lines_read = 0
    zip_text_entries = 0
    source_count = 0

    ordered_sources = (
        sorted(zip_files or [], key=lambda p: str(p).casefold(), reverse=True)
        + sorted(txt_files, key=lambda p: str(p).casefold(), reverse=True)
    )

    for file_path in ordered_sources:
        try:
            for source_name, content in iter_xuat_text_sources(file_path):
                source_count += 1
                if file_path.suffix.lower() == ".zip":
                    zip_text_entries += 1
                for raw in content.splitlines():
                    lines_read += 1
                    line = raw.rstrip("\r\n")
                    if not line or line.startswith("//") or line.startswith("#"):
                        continue
                    pair, _ = split_xuat_key_value(line)
                    if pair is None:
                        continue
                    key, value = pair
                    total_chars += len(key) + len(value)
                    if key.startswith("sr:"):
                        raw_sr.append(strip_optional_quotes(key[3:])[0])
                    elif key.startswith("r:"):
                        raw_r.append(strip_optional_quotes(key[2:])[0])
                    else:
                        loaded_dict[key] = value
        except (OSError, zipfile.BadZipFile, RuntimeError):
            # The inventory/linter reports the invalid archive; keep benchmarking
            # the remaining files instead of aborting the entire run.
            continue

    t_parse = (time.perf_counter() - t0) * 1000.0

    t1 = time.perf_counter()
    compiled_regexes: List[Any] = []
    for pattern in raw_r + raw_sr:
        try:
            compiled_regexes.append(re_engine.compile(convert_dotnet_regex_for_python(pattern)))
        except Exception:
            pass
    t_compile = (time.perf_counter() - t1) * 1000.0

    retained_memory_store["text_dict"] = loaded_dict
    retained_memory_store["compiled_regexes"] = compiled_regexes
    rss_after = get_process_rss_mb()

    est_dotnet_ram_mb = (
        (total_chars * 2) + (len(loaded_dict) * 140) + (len(compiled_regexes) * 4096)
    ) / (1024 * 1024)
    return {
        "disk_read_and_parse_ms": round(t_parse, 2),
        "regex_compile_ms": round(t_compile, 2),
        "total_text_startup_ms": round(t_parse + t_compile, 2),
        "lines_per_sec": round(lines_read / max((t_parse / 1000.0), 1e-6), 0),
        "lines_read": lines_read,
        "source_files_read": source_count,
        "zip_files_read": len(zip_files or []),
        "zip_text_entries_read": zip_text_entries,
        "regex_patterns_compiled": len(compiled_regexes),
        "actual_rss_delta_mb": round(max(0.0, rss_after - rss_before), 2),
        "est_dotnet_ram_mb": round(est_dotnet_ram_mb, 2),
    }


def benchmark_texture_startup(
    texture_dir: Path,
    entries: List[TextureFileMeta],
    mode_label: str,
    include_root: bool,
    exclude_dump: bool,
    io_mode: str,
    sample_n: int,
    cfg: XUATConfig,
    retained_memory_store: Dict[str, Any],
    enumeration_ms: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Replays XUAT's synchronous texture registration:
    1. Directory discovery is measured by scan_texture_inventory (not a no-op loop).
    2. PNG files and PNG members inside ZIP archives are considered.
    3. Only bracket-hashed images are read; each payload is SHA1-hashed to 10 hex chars.
    4. Unmodified entries are skipped unless LoadUnmodifiedTextures is enabled.
    """
    rss_before = get_process_rss_mb()
    t_enum_ms = float(enumeration_ms or 0.0)

    # Phase 2: enumerate archive members and reproduce the filename key parsing.
    t_index_start = time.perf_counter()
    archive_members: Dict[Path, List[zipfile.ZipInfo]] = {}
    seen_keys: Set[str] = set()
    duplicate_keys = 0
    count_1hash = 0
    count_2hash = 0
    count_unhashed = 0
    count_invalid = 0
    total_png_entries = 0
    total_hashable_assets = 0
    total_hashable_bytes = 0
    png_file_count = 0
    zip_file_count = 0

    def register_index(name: str, byte_size: int) -> bool:
        nonlocal duplicate_keys, count_1hash, count_2hash
        nonlocal count_unhashed, count_invalid, total_png_entries
        nonlocal total_hashable_assets, total_hashable_bytes
        total_png_entries += 1
        hash_mode, key, _ = parse_texture_filename_hashes(Path(name).stem)
        if hash_mode == "unhashed":
            count_unhashed += 1
            return False
        if hash_mode == "invalid":
            count_invalid += 1
            return False
        if hash_mode == "1-hash":
            count_1hash += 1
        else:
            count_2hash += 1
        if key in seen_keys:
            duplicate_keys += 1
        else:
            seen_keys.add(key)
        total_hashable_assets += 1
        total_hashable_bytes += byte_size
        return True

    for meta in entries:
        suffix = meta.path.suffix.lower()
        if suffix == ".png":
            png_file_count += 1
            register_index(meta.path.name, meta.size_bytes)
        elif suffix == ".zip":
            zip_file_count += 1
            members: List[zipfile.ZipInfo] = []
            try:
                with zipfile.ZipFile(meta.path, "r") as archive:
                    for item in archive.infolist():
                        if item.is_dir() or not item.filename.lower().endswith(".png"):
                            continue
                        # XUAT checks the member filename before reading its bytes.
                        if register_index(item.filename, item.file_size):
                            members.append(item)
            except (OSError, zipfile.BadZipFile, RuntimeError):
                pass
            archive_members[meta.path] = members
    t_index_ms = (time.perf_counter() - t_index_start) * 1000.0

    # Phase 3: read and hash all selected PNG payloads (including ZIP members).
    targets = list(entries)
    io_extrapolated = False
    if io_mode == "sample" and len(entries) > max(1, sample_n):
        rng = random.Random(42)
        targets = rng.sample(entries, max(1, sample_n))
        io_extrapolated = True

    sampled_modified_count = 0
    sampled_modified_bytes = 0
    sampled_unmodified_count = 0
    sampled_unmodified_bytes = 0
    sampled_1hash_size_records = 0
    sampled_hashable_count = 0
    sampled_hashable_bytes = 0
    in_memory_textures: Dict[str, bytes] = {}
    one_hash_size_table: Dict[str, Tuple[int, int]] = {}

    def process_image(image_name: str, data: bytes) -> None:
        nonlocal sampled_modified_count, sampled_modified_bytes
        nonlocal sampled_unmodified_count, sampled_unmodified_bytes
        nonlocal sampled_1hash_size_records, sampled_hashable_count, sampled_hashable_bytes
        hash_mode, key, original_hash = parse_texture_filename_hashes(Path(image_name).stem)
        if hash_mode not in ("1-hash", "2-hash") or original_hash is None:
            return

        actual_size = len(data)
        sampled_hashable_count += 1
        sampled_hashable_bytes += actual_size
        current_hash = compute_xuat_sha1_hash(data)
        if hash_mode == "1-hash":
            sampled_1hash_size_records += 1
            one_hash_size_table[key] = (actual_size, 0)

        is_modified = current_hash.casefold() != original_hash.casefold()
        if cfg.load_unmodified_textures or is_modified:
            sampled_modified_count += 1
            sampled_modified_bytes += actual_size
            if cfg.cache_textures_in_memory:
                in_memory_textures[key] = data
        else:
            sampled_unmodified_count += 1
            sampled_unmodified_bytes += actual_size

    t_io_ms = 0.0
    if io_mode != "meta" and cfg.enable_texture_translation:
        t_io_start = time.perf_counter()
        for meta in targets:
            suffix = meta.path.suffix.lower()
            try:
                if suffix == ".png":
                    if meta.hash_mode not in ("1-hash", "2-hash"):
                        continue
                    process_image(meta.path.name, meta.path.read_bytes())
                elif suffix == ".zip":
                    members = archive_members.get(meta.path, [])
                    if not members:
                        continue
                    with zipfile.ZipFile(meta.path, "r") as archive:
                        for item in members:
                            process_image(item.filename, archive.read(item))
            except (OSError, zipfile.BadZipFile, RuntimeError, KeyError):
                continue
        elapsed_io_ms = (time.perf_counter() - t_io_start) * 1000.0

        if io_extrapolated and sampled_hashable_count > 0:
            asset_ratio = total_hashable_assets / sampled_hashable_count
            byte_ratio = total_hashable_bytes / max(sampled_hashable_bytes, 1)
            t_io_ms = elapsed_io_ms * ((asset_ratio * 0.4) + (byte_ratio * 0.6))
            est_modified_count = round(sampled_modified_count * asset_ratio)
            est_modified_bytes = round(sampled_modified_bytes * byte_ratio)
            est_unmodified_count = max(0, total_hashable_assets - est_modified_count)
            est_unmodified_bytes = max(0, total_hashable_bytes - est_modified_bytes)
        else:
            t_io_ms = elapsed_io_ms
            est_modified_count = sampled_modified_count
            est_modified_bytes = sampled_modified_bytes
            est_unmodified_count = sampled_unmodified_count
            est_unmodified_bytes = sampled_unmodified_bytes
        verification_performed = True
    else:
        est_modified_count = 0
        est_modified_bytes = 0
        est_unmodified_count = 0
        est_unmodified_bytes = 0
        verification_performed = False

    retained_memory_store[f"textures_{mode_label.lower()}"] = in_memory_textures
    retained_memory_store[f"one_hash_meta_{mode_label.lower()}"] = one_hash_size_table
    rss_after = get_process_rss_mb()
    total_file_bytes = sum(meta.size_bytes for meta in entries)
    total_startup_ms = t_enum_ms + t_index_ms + t_io_ms

    return {
        "mode": mode_label,
        "file_count": len(entries),
        "png_count": total_png_entries,
        "png_files": png_file_count,
        "zip_files": zip_file_count,
        "hashable_png_entries": total_hashable_assets,
        "total_size_mb": round(total_file_bytes / (1024 * 1024), 2),
        "hashable_image_data_mb": round(total_hashable_bytes / (1024 * 1024), 2),
        "hash_format_breakdown": {
            "one_hash_count": count_1hash,
            "two_hash_count": count_2hash,
            "unhashed_count": count_unhashed,
            "invalid_hash_count": count_invalid,
            "duplicate_keys": duplicate_keys,
        },
        "verification_summary": {
            "verification_performed": verification_performed,
            "modified_loaded_count": est_modified_count,
            "modified_loaded_mb": round(est_modified_bytes / (1024 * 1024), 2),
            "unmodified_skipped_count": est_unmodified_count,
            "unmodified_skipped_mb": round(est_unmodified_bytes / (1024 * 1024), 2),
            "corrupt_png_in_sample": 0,
            "one_hash_size_checked": sampled_1hash_size_records,
        },
        "dir_enumeration_ms": round(t_enum_ms, 2),
        "filename_index_ms": round(t_index_ms, 2),
        "disk_read_sha1_ms": round(t_io_ms, 2),
        "disk_read_crc_hash_ms": round(t_io_ms, 2),  # Backwards-compatible JSON key.
        "io_mode_used": f"{io_mode}{' (extrapolated)' if io_extrapolated else ''}",
        "startup_total_ms": round(total_startup_ms, 2),
        "actual_rss_delta_mb": round(max(0.0, rss_after - rss_before), 2),
        "est_ram_retained_mb": (
            round(est_modified_bytes / (1024 * 1024), 2)
            if cfg.cache_textures_in_memory else 0.0
        ),
    }


# =============================================================================
# 8. RUNTIME LOOKUP & RECURSION DEPTH BENCHMARK
# =============================================================================

class XUATRuntimeSimulator:
    """
    Replicates XUAT runtime translation lookup:
    Static Dict O(1) -> r: linear scan (reverse order) -> sr: linear scan + recursion
    up to MaxTextParserRecursion (guardrail ceiling).
    """

    def __init__(
        self,
        static_dict: Dict[str, str],
        r_rules: List[RegexRule],
        sr_rules: List[RegexRule],
        max_recursion: int,
        cache_regex_lookups: bool,
    ):
        self.static_dict = static_dict
        self.r_rules = [r for r in reversed(r_rules) if r.compiled is not None]
        self.sr_rules = [r for r in reversed(sr_rules) if r.compiled is not None]
        self.max_recursion = max_recursion
        self.cache_regex_lookups = cache_regex_lookups
        self.runtime_cache: Dict[str, str] = {}

    def translate(
        self,
        text: str,
        depth: int = 0,
        bypass_static_at_root: bool = False,
        chain: Optional[List[str]] = None,
    ) -> Tuple[Optional[str], Dict[str, Any]]:
        if chain is None:
            chain = []

        stats: Dict[str, Any] = {
            "dict_checks": 0,
            "r_checks": 0,
            "sr_checks": 0,
            "max_depth": depth,
            "total_passes": 1,
            "hit_max_guard": False,
            "self_loop_rules": [],
            "max_guard_chains": [],
        }

        if not text:
            return text, stats

        if not (bypass_static_at_root and depth == 0):
            stats["dict_checks"] += 1
            if text in self.static_dict:
                return self.static_dict[text], stats
            if self.cache_regex_lookups and text in self.runtime_cache:
                return self.runtime_cache[text], stats

        for rule in self.r_rules:
            stats["r_checks"] += 1
            if rule.compiled.search(text):
                res = rule.replacement
                if self.cache_regex_lookups:
                    self.runtime_cache[text] = res
                return res, stats

        if depth < self.max_recursion:
            for rule in self.sr_rules:
                stats["sr_checks"] += 1
                m = rule.compiled.search(text)
                if m:
                    rule_tag = f"{rule.source_file}:{rule.line_no}"
                    new_chain = chain + [rule_tag]
                    groups = [g for g in m.groups() if g]
                    for g in groups:
                        if g == text:
                            stats["self_loop_rules"].append(rule_tag)
                        _, sub = self.translate(g, depth + 1, False, new_chain)
                        stats["dict_checks"] += sub["dict_checks"]
                        stats["r_checks"] += sub["r_checks"]
                        stats["sr_checks"] += sub["sr_checks"]
                        stats["total_passes"] += sub["total_passes"]
                        stats["self_loop_rules"].extend(sub["self_loop_rules"])
                        stats["max_guard_chains"].extend(sub["max_guard_chains"])
                        if sub["max_depth"] > stats["max_depth"]:
                            stats["max_depth"] = sub["max_depth"]
                        if sub["hit_max_guard"]:
                            stats["hit_max_guard"] = True
                    return rule.replacement, stats
        else:
            for rule in self.sr_rules:
                if rule.compiled.search(text):
                    stats["hit_max_guard"] = True
                    stats["max_guard_chains"].append(" -> ".join(chain + [f"{rule.source_file}:{rule.line_no}"]))
                    break

        return None, stats


def build_synthetic_miss_samples(inv: TextInventory, count: int) -> List[str]:
    rng = random.Random(1337)
    keys = [k for k in inv.static_dict.keys() if 6 <= len(k) <= 60]
    samples: List[str] = []
    if keys:
        chosen = rng.sample(keys, min(count, len(keys)))
        for idx, k in enumerate(chosen):
            samples.append(f"{k}【未翻訳テスト{idx + 99100}】")
    while len(samples) < count:
        i = len(samples)
        samples.append(f"イベント限定ミッション：{i + 500}回クリアしてジュエル{i * 50}個を獲得しよう！")
    return samples


def benchmark_runtime(
    inv: TextInventory,
    cfg: XUATConfig,
    sample_count: int,
    profile_slowest: bool = True,
) -> Dict[str, Any]:
    sim = XUATRuntimeSimulator(
        inv.static_dict,
        inv.r_rules,
        inv.sr_rules,
        cfg.max_text_parser_recursion,
        cfg.cache_regex_lookups,
    )
    rng = random.Random(2026)

    all_keys = list(inv.static_dict.keys())
    hit_samples = rng.sample(all_keys, min(sample_count * 5, len(all_keys))) if all_keys else []
    hit_times_us: List[float] = []
    for s in hit_samples:
        t0 = time.perf_counter()
        sim.translate(s)
        hit_times_us.append((time.perf_counter() - t0) * 1_000_000.0)

    miss_samples = build_synthetic_miss_samples(inv, sample_count)
    miss_times_ms: List[float] = []
    depth_hist: Counter = Counter()
    total_passes_list: List[int] = []
    total_r_checks = 0
    total_sr_checks = 0
    hit_max_guard_count = 0
    loop_suspect_rules: Counter = Counter()
    sample_loop_chains: List[str] = []

    for s in miss_samples:
        t0 = time.perf_counter()
        _, st = sim.translate(s)
        miss_times_ms.append((time.perf_counter() - t0) * 1000.0)
        depth_hist[st["max_depth"]] += 1
        total_passes_list.append(st["total_passes"])
        total_r_checks += st["r_checks"]
        total_sr_checks += st["sr_checks"]
        if st["hit_max_guard"]:
            hit_max_guard_count += 1
            for ch in st["max_guard_chains"][:2]:
                if len(sample_loop_chains) < 10 and ch not in sample_loop_chains:
                    sample_loop_chains.append(ch)
        for rtag in st["self_loop_rules"]:
            loop_suspect_rules[rtag] += 1

    real_jp_samples = rng.sample(all_keys, min(sample_count, len(all_keys))) if all_keys else []
    real_depth_hist: Counter = Counter()
    real_hit_max_guard = 0
    for s in real_jp_samples:
        _, st = sim.translate(s, bypass_static_at_root=True)
        real_depth_hist[st["max_depth"]] += 1
        if st["hit_max_guard"]:
            real_hit_max_guard += 1
            for ch in st["max_guard_chains"][:2]:
                if len(sample_loop_chains) < 10 and ch not in sample_loop_chains:
                    sample_loop_chains.append(ch)
        for rtag in st["self_loop_rules"]:
            loop_suspect_rules[rtag] += 1

    for rtag, hits in loop_suspect_rules.most_common():
        f_name, l_no = rtag.rsplit(":", 1)
        inv.lint_issues.append(LintIssue(
            "ERROR", "RUNTIME_SELF_LOOP_DETECTED", f_name, int(l_no),
            f"Confirmed self-loop during simulation ({hits} occurrence(s): capture group identical to input).",
            f"Stopped by guardrail MaxTextParserRecursion={cfg.max_text_parser_recursion}",
        ))

    slowest_rules: List[Dict[str, Any]] = []
    if profile_slowest and (sim.r_rules or sim.sr_rules):
        probe_batch = miss_samples[: min(40, len(miss_samples))]
        rule_timings: List[Tuple[float, RegexRule]] = []
        for rule in sim.r_rules + sim.sr_rules:
            t0 = time.perf_counter()
            for s in probe_batch:
                rule.compiled.search(s)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            per_1000_ms = (elapsed_ms / max(len(probe_batch), 1)) * 1000.0
            rule_timings.append((per_1000_ms, rule))
        rule_timings.sort(key=lambda x: x[0], reverse=True)
        for per_1k, rule in rule_timings[:10]:
            slowest_rules.append({
                "kind": rule.kind,
                "file": rule.source_file,
                "line": rule.line_no,
                "ms_per_1000_misses": round(per_1k, 3),
                "risks": rule.risk_flags,
                "pattern_preview": rule.pattern[:70] + ("..." if len(rule.pattern) > 70 else ""),
            })

    avg_miss_ms = statistics.mean(miss_times_ms) if miss_times_ms else 0.0
    sorted_miss = sorted(miss_times_ms)
    p95_miss_ms = sorted_miss[int(0.95 * (len(sorted_miss) - 1))] if sorted_miss else 0.0
    max_miss_ms = max(miss_times_ms) if miss_times_ms else 0.0

    return {
        "samples_tested": len(miss_samples),
        "static_hit_avg_us": round(statistics.mean(hit_times_us), 3) if hit_times_us else 0.0,
        "miss_avg_ms": round(avg_miss_ms, 4),
        "miss_p95_ms": round(p95_miss_ms, 4),
        "miss_max_ms": round(max_miss_ms, 4),
        "avg_passes_per_miss": round(statistics.mean(total_passes_list), 2) if total_passes_list else 1.0,
        "avg_r_checks_per_miss": round(total_r_checks / max(len(miss_samples), 1), 1),
        "avg_sr_checks_per_miss": round(total_sr_checks / max(len(miss_samples), 1), 1),
        "actual_depth_histogram_miss": dict(sorted(depth_hist.items())),
        "actual_depth_histogram_real_jp": dict(sorted(real_depth_hist.items())),
        "hit_max_guard_miss_count": hit_max_guard_count,
        "hit_max_guard_real_jp_count": real_hit_max_guard,
        "loop_suspect_rules": dict(loop_suspect_rules),
        "sample_max_guard_chains": sample_loop_chains,
        "ui_burst_30_misses_ms": round(avg_miss_ms * 30, 2),
        "ui_burst_60_misses_ms": round(avg_miss_ms * 60, 2),
        "slowest_rules": slowest_rules,
    }


# =============================================================================
# 9. REPORT FORMATTER & LINT EXPORTER (ENGLISH ONLY)
# =============================================================================

def fmt_num(n: float | int) -> str:
    if isinstance(n, float):
        return f"{n:,.2f}"
    return f"{n:,}"


def print_header(title: str) -> None:
    print("\n" + "=" * 86)
    print(f" {title}")
    print("=" * 86)


def print_report(
    report: Dict[str, Any],
    issues: List[LintIssue],
    show_all_lint: bool = False,
    prev_report: Optional[Dict[str, Any]] = None,
) -> None:
    cfg = report["config"]
    ti = report["inventory"]["text"]
    tx = report["inventory"]["texture"]
    rec = report["recursion_theory"]
    b_txt = report["benchmark"]["text_startup"]
    b_tex = report["benchmark"]["texture_startup"]
    b_run = report["benchmark"]["runtime_regex"]

    print_header("1. BEPINEX & XUAT CONFIGURATION")
    print(f"  BepInEx Directory         : {cfg['bepinex_dir']}")
    print(f"  Text Scan Scope           : {cfg['text_dir']} (strictly isolated)")
    print(f"  Texture Scan Scope        : {cfg['texture_dir']}")
    print(f"  Config INI                : {cfg['ini_path'] or '(not found, using defaults)'}")
    print(f"  Regex Engine              : {report['regex_backend']}")
    print(f"  MaxTextParserRecursion    : {cfg['max_text_parser_recursion']} (maximum ceiling / loop guardrail)")
    print(f"  CacheRegexLookups         : {cfg['cache_regex_lookups']} | CacheRegexPatternResults: {cfg['cache_regex_pattern_results']}")
    print(f"  CacheTexturesInMemory     : {cfg['cache_textures_in_memory']} | LoadUnmodifiedTextures: {cfg['load_unmodified_textures']}")
    print(f"  TextureHashStrategy       : {cfg['texture_hash_strategy']} (DataPattern: '{cfg['texture_hash_data_pattern']}')")

    print_header("2. ASSET INVENTORY: TEXT & TEXTURE (CLIENT vs MASTER)")
    print("  [TEXT FILES - Translation\\en\\Text]")
    print(f"    .txt files (XUAT loaded): {fmt_num(ti['txt_files'])} files ({ti['total_text_mb']} MB)")
    print(f"    .zip / ignored files    : {fmt_num(ti['zip_files'])} zip | {fmt_num(ti['ignored_files'])} ignored (.bak etc.)")
    print(f"    Total raw lines         : {fmt_num(ti['raw_lines'])} lines")
    print(f"      - Static entries      : {fmt_num(ti['static_entries_unique'])} unique "
          f"(total {fmt_num(ti['static_entries_total'])}, duplicate overrides: {fmt_num(ti['static_duplicates'])})")
    print(f"      - Regular Regex (r:)  : {fmt_num(ti['r_count'])} rules "
          f"(ok={ti['r_ok']}, dotnet_only={ti['r_dotnet_only']}, invalid={ti['r_invalid']})")
    print(f"      - Split Regex (sr:)   : {fmt_num(ti['sr_count'])} rules "
          f"(ok={ti['sr_ok']}, dotnet_only={ti['sr_dotnet_only']}, invalid={ti['sr_invalid']})")

    print("\n  [TEXTURE FILES - XUAT RECURSIVE TextureDirectory]")
    print(f"    Recursive physical files: {fmt_num(tx['xuat_recursive_files'])} "
          f"({fmt_num(tx['xuat_png_files'])} loose PNG + {fmt_num(tx['xuat_zip_files'])} ZIP)")
    print(f"    Root files included      : {fmt_num(tx['root_files'])} "
          f"({fmt_num(tx['root_png_files'])} PNG + {fmt_num(tx['root_zip_files'])} ZIP)")
    print(f"    Subfolder files included : {fmt_num(tx['subfolder_files'])}")
    print(f"    [Dump] files included    : {fmt_num(tx['dump_files'])}")
    print(f"    Total on-disk size       : {tx['xuat_file_bytes_mb']} MB")
    print(f"    ZIP-expanded PNG entries : {fmt_num(tx['xuat_png_entries_including_zip'])} "
          f"({fmt_num(tx['xuat_hashable_entries'])} entries have valid [HASH] / [KEY-HASH] names)")

    print_header("3. REGEX SYNTAX & RECURSION LOOP AUDIT")
    err_list = [x for x in issues if x.severity == "ERROR"]
    warn_list = [x for x in issues if x.severity == "WARNING"]
    info_list = [x for x in issues if x.severity == "INFO"]

    print(f"  Audit Summary             : {len(err_list)} ERROR | {len(warn_list)} WARNING | {len(info_list)} INFO (.NET-only)")
    by_code = Counter((x.severity, x.code) for x in issues)
    if by_code:
        print("  Breakdown by Category     :")
        for (sev, code), cnt in sorted(by_code.items(), key=lambda kv: ({"ERROR": 0, "WARNING": 1, "INFO": 2}[kv[0][0]], -kv[1])):
            print(f"    - [{sev:<7}] {code:<32}: {cnt:>4} finding(s)")

    max_err_show = len(err_list) if show_all_lint else 20
    max_warn_show = len(warn_list) if show_all_lint else 10

    if err_list:
        print(f"\n  [Syntax / Loop ERRORS (showing {min(len(err_list), max_err_show)}/{len(err_list)})]")
        for item in err_list[:max_err_show]:
            print(f"    * [{item.code}] {item.file}:{item.line}")
            print(f"      {item.message}")
            if item.snippet:
                print(f"      -> {item.snippet}")
        if len(err_list) > max_err_show:
            print(f"    ... (+{len(err_list) - max_err_show} more errors; use --show-all-lint or --lint-export)")

    if warn_list:
        print(f"\n  [Loop / Efficiency WARNINGS (showing {min(len(warn_list), max_warn_show)}/{len(warn_list)})]")
        for item in warn_list[:max_warn_show]:
            print(f"    * [{item.code}] {item.file}:{item.line} - {item.message}")
        if len(warn_list) > max_warn_show:
            print(f"    ... (+{len(warn_list) - max_warn_show} more warnings; use --show-all-lint or --lint-export)")

    print_header("4. ACTUAL SCAN DEPTH vs MAX RECURSION GUARDRAIL")
    grp = rec["sr_capture_groups"]
    print(f"  Active Regex per 1x Pass  : {fmt_num(rec['n_r'])} r: + {fmt_num(rec['n_sr'])} sr: = "
          f"{fmt_num(rec['single_pass_regex_ops'])} checks")
    print(f"  Capture Groups in sr:     : min={grp['min']}, avg={grp['avg']}, max={grp['max']} | dist={grp['distribution']}")
    print("\n  Progressive Scan Escalation by Actual Split Matches:")
    print(f"  {'Split Condition':<24} | {'Depth':>6} | {'Linear (k=1)':>17} | {'Avg Branch':>18} | Notes")
    print("  " + "-" * 86)
    for row in rec["step_table"]:
        s = row["sr_matches"]
        label = "0 splits (no sr: match)" if s == 0 else f"{s} chained split(s)"
        note = "MAX ceiling (loop guardrail!)" if row["is_max_guardrail"] else ("Base 1x scan" if s == 0 else "Normal chained split")
        print(
            f"  {label:<24} | {row['scan_levels']:>4}x  | "
            f"{row['linear_passes_k1']:>3} pass ({row['linear_regex_evals']:>6,}) | "
            f"{row['avg_branch_passes']:>6.1f}p ({row['avg_branch_regex_evals']:>8,.0f}) | {note}"
        )

    print("\n  [Observed Recursion Depth Distribution on Test Samples]")
    def fmt_hist(hist: Dict[int, int], total: int) -> str:
        if not hist or total == 0:
            return "(no samples)"
        parts = []
        for depth, cnt in hist.items():
            pct = cnt / total * 100.0
            tag = " [HIT MAX GUARD!]" if depth >= cfg["max_text_parser_recursion"] else ""
            parts.append(f"{depth} split ({depth + 1}x scan): {cnt} ({pct:.1f}%){tag}")
        return " | ".join(parts)

    print(f"    - Cache-Miss Samples    : {fmt_hist(b_run['actual_depth_histogram_miss'], b_run['samples_tested'])}")
    print(f"    - Repo JP Strings       : {fmt_hist(b_run['actual_depth_histogram_real_jp'], sum(b_run['actual_depth_histogram_real_jp'].values()))}")
    print(f"    - Avg Actual Passes     : {b_run['avg_passes_per_miss']} passes / miss")

    if b_run["hit_max_guard_miss_count"] > 0 or b_run["hit_max_guard_real_jp_count"] > 0:
        print(f"    [!] LOOP ALERT          : {b_run['hit_max_guard_miss_count']} miss sample(s) & "
              f"{b_run['hit_max_guard_real_jp_count']} repo JP sample(s) hit MaxTextParserRecursion={cfg['max_text_parser_recursion']}!")
        for ch in b_run["sample_max_guard_chains"][:5]:
            print(f"        Loop chain: {ch}")
    else:
        print("    [OK] Zero test samples hit the MaxTextParserRecursion ceiling (no active recursion loop triggered).")

    print_header("5. SYNCHRONOUS STARTUP LOAD REPLAY & MEMORY RETENTION")
    print("  [A. Text Load, Regex Compile & In-Memory Dictionary]")
    print(f"    Disk Read + Parse       : {b_txt['disk_read_and_parse_ms']:>9.2f} ms "
          f"({fmt_num(b_txt['lines_per_sec'])} lines/sec)")
    print(f"    Regex Compile (r:+sr:)  : {b_txt['regex_compile_ms']:>9.2f} ms")
    print(f"    Total Text Startup      : {b_txt['total_text_startup_ms']:>9.2f} ms")
    print(f"    Memory Retained (Text)  : Python RSS +{b_txt['actual_rss_delta_mb']} MB | Est. .NET Heap ~{b_txt['est_dotnet_ram_mb']} MB")

    print("\n  [B. Texture File Discovery, SHA1 and Memory Retention]")
    print(f"  {'Mode':<8} | {'PNG entry':>10} | {'ZIP files':>9} | {'Loaded':>10} | "
          f"{'Skipped':>10} | {'Enum(ms)':>8} | {'SHA1(ms)':>9} | {'TOTAL':>9}")
    print("  " + "-" * 96)
    for _, m in b_tex.items():
        v = m["verification_summary"]
        grand_total_s = (b_txt["total_text_startup_ms"] + m["startup_total_ms"]) / 1000.0
        print(
            f"  {m['mode']:<8} | {m['png_count']:>10,} | {m['zip_files']:>9,} | "
            f"{v['modified_loaded_count']:>10,} | {v['unmodified_skipped_count']:>10,} | "
            f"{m['dir_enumeration_ms']:>8.1f} | {m['disk_read_sha1_ms']:>9.1f} | {grand_total_s:>8.2f} s"
        )
    for _, m in b_tex.items():
        v = m["verification_summary"]
        print(
            f"    * {m['mode']} [{m['io_mode_used']}]: "
            f"Retained in RAM = {v['modified_loaded_mb']} MB (RSS +{m['actual_rss_delta_mb']} MB) | "
            f"1-hash checked = {v['one_hash_size_checked']:,} | "
            f"Unhashed/invalid filenames skipped = {m['hash_format_breakdown']['unhashed_count'] + m['hash_format_breakdown']['invalid_hash_count']:,}"
        )

    print_header("6. RUNTIME LOOKUP SIMULATION & FRAME BUDGET (60 FPS = 16.67 ms)")
    print(f"  Static Dict Hit (O(1))    : {b_run['static_hit_avg_us']:.3f} us / string")
    print(f"  Cache Miss (r: + sr:)     : avg={b_run['miss_avg_ms']:.4f} ms | "
          f"p95={b_run['miss_p95_ms']:.4f} ms | max={b_run['miss_max_ms']:.4f} ms")
    print(f"  Avg Regex Checks / Miss   : {b_run['avg_r_checks_per_miss']} r: + {b_run['avg_sr_checks_per_miss']} sr:")
    print(f"  UI Burst Simulation       : 30 misses = {b_run['ui_burst_30_misses_ms']:.2f} ms "
          f"({b_run['ui_burst_30_misses_ms'] / 16.67:.1f}x frame) | "
          f"60 misses = {b_run['ui_burst_60_misses_ms']:.2f} ms ({b_run['ui_burst_60_misses_ms'] / 16.67:.1f}x frame)")

    if b_run["slowest_rules"]:
        print("\n  [Top 10 Slowest Regex Rules (ms per 1,000 cache misses)]")
        for idx, item in enumerate(b_run["slowest_rules"], 1):
            risk_str = f" [{','.join(item['risks'])}]" if item["risks"] else ""
            print(f"    {idx:>2}. [{item['kind']}:] {item['ms_per_1000_misses']:>7.3f} ms | "
                  f"{item['file']}:{item['line']}{risk_str}")
            print(f"        {item['pattern_preview']}")

    freeze = report["benchmark"]["startup_freeze"]
    print_header("7. STARTUP FREEZE / MAIN-THREAD BLOCKING ESTIMATE")
    print(f"  Estimate source            : {freeze['source']}")
    print(f"  Text stage                 : {freeze['text_effective_ms']:.2f} ms ({freeze['text_source']})")
    print(f"  Texture stage              : {freeze['texture_effective_ms']:.2f} ms ({freeze['texture_source']})")
    print(f"  Combined synchronous load  : {freeze['total_blocking_ms']:.2f} ms")
    print(f"  Frame budget               : {freeze['frame_budget_ms']:.2f} ms")
    print(f"  Frame equivalents          : {freeze['frame_equivalents']:.2f} ({freeze['frames_spanned']} frame interval(s))")
    print(f"  Time beyond first frame    : {freeze['time_over_one_frame_ms']:.2f} ms")
    if not freeze['unity_log_timings']:
        print("  [NOTE] This is an uncalibrated Python replay proxy. Use --unity-log with a BepInEx/Unity log to calibrate the text/texture stages.")
    print("  [NOTE] XUAT's own log values are rounded; these stages do not include every other plugin, game asset load, or ManualHook scene traversal.")

    if prev_report:
        print_header("8. COMPARISON AGAINST BASELINE (--compare)")
        def delta_line(label: str, cur: float, old: float, unit: str = "ms") -> None:
            diff = cur - old
            pct = (diff / old * 100.0) if old else 0.0
            sign = "+" if diff >= 0 else ""
            print(f"  {label:<28}: {old:>9.2f} -> {cur:>9.2f} {unit} ({sign}{diff:.2f}, {sign}{pct:.1f}%)")

        delta_line("Text Startup", b_txt["total_text_startup_ms"], prev_report["benchmark"]["text_startup"]["total_text_startup_ms"])
        delta_line("Regex Miss Avg", b_run["miss_avg_ms"], prev_report["benchmark"]["runtime_regex"]["miss_avg_ms"])
        for mk in b_tex:
            if mk in prev_report["benchmark"]["texture_startup"]:
                delta_line(
                    f"Texture Startup ({mk})",
                    b_tex[mk]["startup_total_ms"],
                    prev_report["benchmark"]["texture_startup"][mk]["startup_total_ms"],
                )
    print()


def export_lint_report(path: Path, issues: List[LintIssue]) -> None:
    if path.suffix.lower() == ".json":
        payload = [
            {
                "severity": i.severity,
                "code": i.code,
                "file": i.file,
                "line": i.line,
                "message": i.message,
                "snippet": i.snippet,
            }
            for i in issues
        ]
        path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    else:
        lines = []
        for sev in ("ERROR", "WARNING", "INFO"):
            subset = [i for i in issues if i.severity == sev]
            lines.append(f"=== {sev} ({len(subset)}) ===")
            for i in subset:
                lines.append(f"[{i.code}] {i.file}:{i.line}")
                lines.append(f"  {i.message}")
                if i.snippet:
                    lines.append(f"  Snippet: {i.snippet}")
            lines.append("")
        path.write_text("\n".join(lines), encoding="utf-8")



def resolve_xuat_directory(bepinex_dir: Path, configured_value: str, lang: str) -> Path:
    """Resolve XUAT's configured Directory/TextureDirectory relative to BepInEx."""
    rendered = configured_value.replace("{Lang}", lang).replace("\\", os.sep)
    configured_path = Path(rendered).expanduser()
    if not configured_path.is_absolute():
        configured_path = bepinex_dir / configured_path
    return configured_path.resolve()


def parse_xuat_log_timings(log_path: Optional[Path]) -> Dict[str, float]:
    """
    Read XUAT's own stage timers when the user supplies BepInEx/Unity output_log.
    Values are seconds rounded by XUAT itself, converted to milliseconds.
    """
    if log_path is None:
        return {}
    if not log_path.is_file():
        raise FileNotFoundError(f"Unity log does not exist: {log_path}")

    content = log_path.read_text(encoding="utf-8", errors="replace")
    patterns = {
        "text_load_ms": re_engine.compile(
            r"Loaded translation text files\s*\(took\s*([0-9]+(?:\.[0-9]+)?)\s*seconds\)",
            re_engine.IGNORECASE,
        ),
        "texture_load_ms": re_engine.compile(
            r"Loaded texture files\s*\(took\s*([0-9]+(?:\.[0-9]+)?)\s*seconds\)",
            re_engine.IGNORECASE,
        ),
    }
    result: Dict[str, float] = {}
    for key, pattern in patterns.items():
        matches = pattern.findall(content)
        if matches:
            result[key] = float(matches[-1]) * 1000.0
    return result


def build_startup_freeze_estimate(
    text_benchmark: Dict[str, Any],
    texture_benchmarks: Dict[str, Any],
    unity_log_timings: Dict[str, float],
    frame_ms: float,
) -> Dict[str, Any]:
    """Combine measured Python replay times with XUAT log timings when available."""
    text_proxy_ms = float(text_benchmark.get("total_text_startup_ms", 0.0))
    texture_proxy_ms = sum(
        float(item.get("startup_total_ms", 0.0))
        for item in texture_benchmarks.values()
    )

    observed_text_ms = unity_log_timings.get("text_load_ms")
    observed_texture_ms = unity_log_timings.get("texture_load_ms")
    text_effective_ms = observed_text_ms if observed_text_ms is not None else text_proxy_ms
    texture_effective_ms = (
        observed_texture_ms if observed_texture_ms is not None else texture_proxy_ms
    )
    total_ms = text_effective_ms + texture_effective_ms
    source_parts = []
    source_parts.append("XUAT Unity log" if observed_text_ms is not None else "Python text replay")
    source_parts.append("XUAT Unity log" if observed_texture_ms is not None else "Python texture replay")
    if observed_text_ms is not None and observed_texture_ms is not None:
        source_label = "calibrated from XUAT Unity log"
    elif observed_text_ms is not None or observed_texture_ms is not None:
        source_label = "partially calibrated (missing stage uses Python replay)"
    else:
        source_label = "uncalibrated Python replay proxy"

    frames_spanned = int((total_ms + frame_ms - 1e-9) // frame_ms) if total_ms > 0 else 0
    if total_ms > 0 and frames_spanned * frame_ms < total_ms:
        frames_spanned += 1

    return {
        "source": source_label,
        "text_source": source_parts[0],
        "texture_source": source_parts[1],
        "text_proxy_ms": round(text_proxy_ms, 2),
        "texture_proxy_ms": round(texture_proxy_ms, 2),
        "text_effective_ms": round(text_effective_ms, 2),
        "texture_effective_ms": round(texture_effective_ms, 2),
        "total_blocking_ms": round(total_ms, 2),
        "frame_budget_ms": round(frame_ms, 2),
        "frame_equivalents": round(total_ms / frame_ms, 2) if frame_ms > 0 else 0.0,
        "frames_spanned": frames_spanned,
        "time_over_one_frame_ms": round(max(0.0, total_ms - frame_ms), 2),
        "unity_log_timings": {
            key: round(value, 2) for key, value in unity_log_timings.items()
        },
        "calibration_factors": {
            "text": round(observed_text_ms / text_proxy_ms, 3)
            if observed_text_ms is not None and text_proxy_ms > 0 else None,
            "texture": round(observed_texture_ms / texture_proxy_ms, 3)
            if observed_texture_ms is not None and texture_proxy_ms > 0 else None,
        },
        "note": (
            "XUAT performs the text and texture loading calls synchronously during plugin "
            "initialization. Unity log timings are rounded by XUAT and cover only the named "
            "stages; the Python replay is a relative workload proxy, not a .NET/Unity profiler."
        ),
    }


# =============================================================================
# 10. MAIN ENTRY POINT
# =============================================================================

def main() -> int:
    parser = argparse.ArgumentParser(
        description="Benchmark XUAT synchronous text/texture startup loading & Regex Syntax/Loop Auditor."
    )
    parser.add_argument("--repo", type=Path, default=Path("."), help="Path to PriconneRe-TL root or src directory.")
    parser.add_argument("--lang", default="en", help="Translation language folder under BepInEx/Translation (default: en).")
    parser.add_argument("--mode", choices=["xuat", "both", "client", "master"], default="xuat", help="XUAT recursive texture scan (legacy values are aliases).")
    parser.add_argument("--include-dump", action="store_true", help="Include Texture\\[Dump] subfolder in Client profile.")
    parser.add_argument("--texture-io", choices=["sample", "full", "meta"], default="sample", help="PNG disk read & CRC/SHA1 mode.")
    parser.add_argument("--texture-samples", type=int, default=400, help="PNG sample size when --texture-io sample is used.")
    parser.add_argument("--runtime-samples", type=int, default=250, help="Sample size for runtime regex & recursion check.")
    parser.add_argument("--no-profile-rules", action="store_true", help="Skip Top 10 slowest regex profiling.")
    parser.add_argument("--show-all-lint", action="store_true", help="Print all regex errors and warnings to stdout.")
    parser.add_argument("--lint-export", type=Path, default=None, help="Export full regex audit report to .txt or .json.")
    parser.add_argument("--export", type=Path, default=None, help="Export full benchmark results to JSON.")
    parser.add_argument("--compare", type=Path, default=None, help="Compare current results against a previous JSON export.")
    parser.add_argument("--unity-log", type=Path, default=None, help="Optional BepInEx/Unity log for calibration using XUAT's own text/texture stage timers.")
    parser.add_argument("--frame-ms", type=float, default=16.67, help="Frame budget in milliseconds for freeze/frame-equivalent reporting (default: 16.67).")
    args = parser.parse_args()

    bepinex_dir = discover_bepinex_dir(args.repo)
    if bepinex_dir is None:
        print(f"[ERROR] BepInEx directory could not be located from: {args.repo.resolve()}", file=sys.stderr)
        return 1

    cfg = load_xuat_config(bepinex_dir)
    text_dir = resolve_xuat_directory(bepinex_dir, cfg.text_directory, args.lang)
    texture_dir = resolve_xuat_directory(bepinex_dir, cfg.texture_directory, args.lang)

    if not text_dir.is_dir():
        print(f"[ERROR] Expected XUAT Text directory not found: {text_dir}", file=sys.stderr)
        return 1

    # Holds active in-memory text dictionary, compiled regexes, and modified texture bytes
    retained_memory_store: Dict[str, Any] = {}

    print(f"[1/4] Scanning recursive text sources and auditing regex rules in {text_dir} ...")
    text_inv = scan_text_inventory(text_dir)
    rec_theory = compute_recursion_analysis(text_inv, cfg.max_text_parser_recursion)

    print(f"[2/4] Scanning XUAT recursive texture path (PNG + ZIP, root + all subfolders) in {texture_dir} ...")
    texture_scan_start = time.perf_counter()
    tex_inv = scan_texture_inventory(texture_dir)
    texture_enumeration_ms = (time.perf_counter() - texture_scan_start) * 1000.0

    print("[3/4] Replaying synchronous startup loading (TXT/ZIP parsing, regex compile, texture SHA1) ...")
    b_text = benchmark_text_startup(
        text_inv.txt_files, text_inv, retained_memory_store, text_inv.zip_files
    )

    # XUAT uses Directory.GetFiles(..., SearchOption.AllDirectories): root files,
    # [Dump], and every other subfolder are part of the same texture scan.
    xuat_entries = (
        list(tex_inv.root_pngs) + list(tex_inv.subfolder_pngs) + list(tex_inv.dump_pngs)
    )
    if args.mode != "xuat":
        print(f"[INFO] --mode {args.mode!r} is a legacy alias; XUAT scans the same recursive directory for every mode.")
    if args.include_dump:
        print("[INFO] --include-dump is retained for compatibility; XUAT recursively scans [Dump] regardless.")

    b_textures: Dict[str, Any] = {
        "xuat": benchmark_texture_startup(
            texture_dir, xuat_entries, "XUAT", True, False,
            args.texture_io, args.texture_samples, cfg, retained_memory_store,
            enumeration_ms=texture_enumeration_ms,
        )
    }

    print(f"[4/4] Simulating runtime lookup, actual recursion depth & loop detection ({args.runtime_samples} samples) ...")
    b_runtime = benchmark_runtime(text_inv, cfg, args.runtime_samples, not args.no_profile_rules)

    if args.frame_ms <= 0:
        print("[ERROR] --frame-ms must be greater than zero.", file=sys.stderr)
        return 2
    try:
        unity_log_timings = parse_xuat_log_timings(args.unity_log)
    except (OSError, UnicodeError, FileNotFoundError) as exc:
        print(f"[ERROR] Could not read --unity-log: {exc}", file=sys.stderr)
        return 2
    startup_freeze = build_startup_freeze_estimate(
        b_text, b_textures, unity_log_timings, args.frame_ms
    )

    report = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "regex_backend": REGEX_BACKEND,
        "config": {
            "bepinex_dir": str(bepinex_dir),
            "text_dir": str(text_dir),
            "texture_dir": str(texture_dir),
            "frame_budget_ms": args.frame_ms,
            "unity_log": str(args.unity_log) if args.unity_log else None,
            "ini_path": str(cfg.ini_path) if cfg.ini_path else None,
            "max_text_parser_recursion": cfg.max_text_parser_recursion,
            "cache_regex_lookups": cfg.cache_regex_lookups,
            "cache_regex_pattern_results": cfg.cache_regex_pattern_results,
            "cache_textures_in_memory": cfg.cache_textures_in_memory,
            "load_unmodified_textures": cfg.load_unmodified_textures,
            "texture_hash_strategy": cfg.texture_hash_strategy,
            "texture_hash_data_pattern": cfg.texture_hash_data_pattern,
        },
        "inventory": {
            "text": {
                "txt_files": len(text_inv.txt_files),
                "zip_files": len(text_inv.zip_files),
                "ignored_files": len(text_inv.ignored_files),
                "total_text_mb": round(text_inv.total_text_bytes / (1024 * 1024), 2),
                "raw_lines": text_inv.raw_lines,
                "static_entries_total": text_inv.static_entries_total,
                "static_entries_unique": text_inv.static_entries_unique,
                "static_duplicates": text_inv.static_duplicates,
                "r_count": len(text_inv.r_rules),
                "r_ok": sum(1 for r in text_inv.r_rules if r.compile_status == "ok"),
                "r_dotnet_only": sum(1 for r in text_inv.r_rules if r.compile_status == "dotnet_only"),
                "r_invalid": sum(1 for r in text_inv.r_rules if r.compile_status == "invalid"),
                "sr_count": len(text_inv.sr_rules),
                "sr_ok": sum(1 for r in text_inv.sr_rules if r.compile_status == "ok"),
                "sr_dotnet_only": sum(1 for r in text_inv.sr_rules if r.compile_status == "dotnet_only"),
                "sr_invalid": sum(1 for r in text_inv.sr_rules if r.compile_status == "invalid"),
            },
            "texture": {
                "xuat_recursive_files": len(xuat_entries),
                "xuat_png_files": sum(1 for m in xuat_entries if m.path.suffix.lower() == ".png"),
                "xuat_zip_files": sum(1 for m in xuat_entries if m.path.suffix.lower() == ".zip"),
                "xuat_file_bytes_mb": round(sum(m.size_bytes for m in xuat_entries) / (1024 * 1024), 2),
                "root_files": sum(1 for m in tex_inv.root_pngs),
                "root_png_files": sum(1 for m in tex_inv.root_pngs if m.path.suffix.lower() == ".png"),
                "root_zip_files": sum(1 for m in tex_inv.root_pngs if m.path.suffix.lower() == ".zip"),
                "subfolder_files": sum(1 for m in tex_inv.subfolder_pngs),
                "dump_files": sum(1 for m in tex_inv.dump_pngs),
                "texture_enumeration_ms": round(texture_enumeration_ms, 2),
                "xuat_png_entries_including_zip": b_textures["xuat"]["png_count"],
                "xuat_hashable_entries": b_textures["xuat"]["hashable_png_entries"],
                "xuat_hash_format_breakdown": b_textures["xuat"]["hash_format_breakdown"],
            },
            "lint_summary": {
                "errors": sum(1 for i in text_inv.lint_issues if i.severity == "ERROR"),
                "warnings": sum(1 for i in text_inv.lint_issues if i.severity == "WARNING"),
                "info_dotnet_only": sum(1 for i in text_inv.lint_issues if i.severity == "INFO"),
            },
        },
        "recursion_theory": rec_theory,
        "benchmark": {
            "text_startup": b_text,
            "texture_startup": b_textures,
            "runtime_regex": b_runtime,
            "startup_freeze": startup_freeze,
        },
    }

    prev_report = None
    if args.compare and args.compare.exists():
        prev_report = json.loads(args.compare.read_text(encoding="utf-8"))

    print_report(report, text_inv.lint_issues, args.show_all_lint, prev_report)

    if args.lint_export:
        export_lint_report(args.lint_export, text_inv.lint_issues)
        print(f"[OK] Regex syntax audit report saved to: {args.lint_export}")

    if args.export:
        args.export.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"[OK] Benchmark JSON report saved to: {args.export}")

    # Explicitly release retained memory after report completes
    retained_memory_store.clear()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())