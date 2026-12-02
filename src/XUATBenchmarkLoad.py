#!/usr/bin/env python3
"""
PriconneRe-TL XUnity.AutoTranslator (XUAT) Load & Runtime Benchmark Tool
- Automatically locates BepInEx and parses AutoTranslatorConfig.ini
- Scans ONLY BepInEx\\Translation\\<lang>\\Text (ignores other plugins/RedirectedResources)
- Audits all r: and sr: regex rules for syntax errors, invalid backreferences, and recursion loops
- Models progressive recursion scan depth (1x, 2x, ..., up to MaxTextParserRecursion guardrail)
- Replicates XUAT texture loading (Client subfolders vs Master root datamine + subfolders),
  verifying PNG IHDR CRC32, file byte size, 1-hash vs 2-hash formats, XUAT 10-hex SHA1,
  and retaining only active/modified assets in process RAM while skipping unmodified datamines.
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
            if ext == ".txt":
                inv.txt_files.append(fpath)
                inv.total_text_bytes += fpath.stat().st_size
            elif ext == ".zip":
                inv.zip_files.append(fpath)
                inv.total_text_bytes += fpath.stat().st_size
            else:
                inv.ignored_files.append(fpath)

    seen_regex: Dict[Tuple[str, str, Optional[str]], Tuple[str, int]] = {}

    for fpath in inv.txt_files:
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
HASH_BRACKET_RE = re_engine.compile(r"\[([0-9A-Fa-f]{6,})(?:-([0-9A-Fa-f]{6,}))?\]\s*$")
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def parse_texture_filename_hashes(stem: str) -> Tuple[str, str, Optional[str]]:
    """
    Replicates XUAT TextureTranslationCache.RegisterImageFromFile hash extraction:
    - 1-hash format: 'name [HASH1]' -> (hash_mode='1-hash', key=HASH1, originalHash=HASH1)
    - 2-hash format: 'name [KEY-ORIG_HASH]' -> (hash_mode='2-hash', key=KEY, originalHash=ORIG_HASH)
    - Unhashed: 'name' -> (hash_mode='unhashed', key=stem, originalHash=None)
    """
    m = HASH_BRACKET_RE.search(stem)
    if not m:
        return "unhashed", stem, None
    h1 = m.group(1).upper()
    h2 = m.group(2).upper() if m.group(2) else None
    if h2 is None:
        return "1-hash", h1, h1
    return "2-hash", h1, h2


def compute_xuat_sha1_hash(data: bytes) -> str:
    """
    Replicates XUnity.AutoTranslator.Plugin.Core.Utilities.HashHelper.Compute(byte[]):
    SHA1 digest truncated to the first 5 bytes (10 uppercase hex characters).
    """
    return hashlib.sha1(data).hexdigest()[:10].upper()


def inspect_png_header_and_crc(data: bytes) -> Tuple[bool, int, int, int]:
    """
    Verifies PNG file signature and validates the IHDR chunk CRC32.
    Returns (is_valid_png, width, height, ihdr_crc32).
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
    Separates Texture files into:
    - root_pngs: PNGs directly under Texture\\*.png (Master datamine only; NOT present/loaded in Client)
    - subfolder_pngs: PNGs inside Texture\\<Subfolder>\\... (Client active textures)
    - dump_pngs: PNGs inside Texture\\[Dump]\\...
    """
    inv = TextureInventory()
    if not texture_dir.exists():
        return inv

    sub_counts: Dict[str, int] = defaultdict(int)
    sub_bytes: Dict[str, int] = defaultdict(int)

    with os.scandir(texture_dir) as it:
        for entry in it:
            if entry.is_file(follow_symlinks=False):
                if entry.name.lower().endswith(".png"):
                    fp = Path(entry.path)
                    sz = entry.stat().st_size
                    h_mode, l_key, orig_h = parse_texture_filename_hashes(fp.stem)
                    inv.root_pngs.append(TextureFileMeta(fp, sz, "root", "(root)", h_mode, l_key, orig_h))
                else:
                    inv.other_files_root += 1
            elif entry.is_dir(follow_symlinks=False):
                top_folder = entry.name
                is_dump = top_folder.lower() == "[dump]"
                loc = "dump" if is_dump else "subfolder"
                for dirpath, _, filenames in os.walk(entry.path):
                    for fn in filenames:
                        fp = Path(dirpath) / fn
                        if fn.lower().endswith(".png"):
                            sz = fp.stat().st_size
                            sub_counts[top_folder] += 1
                            sub_bytes[top_folder] += sz
                            h_mode, l_key, orig_h = parse_texture_filename_hashes(fp.stem)
                            meta = TextureFileMeta(fp, sz, loc, top_folder, h_mode, l_key, orig_h)
                            if is_dump:
                                inv.dump_pngs.append(meta)
                            else:
                                inv.subfolder_pngs.append(meta)
                        else:
                            inv.other_files_sub += 1

    for folder in sorted(sub_counts.keys()):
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
) -> Dict[str, Any]:
    """
    Benchmarks text disk read, key=value parsing, regex compilation, and retains
    the active translation dictionary + compiled regex objects in memory.
    """
    rss_before = get_process_rss_mb()
    t0 = time.perf_counter()

    loaded_dict: Dict[str, str] = {}
    raw_r: List[str] = []
    raw_sr: List[str] = []
    total_chars = 0

    for fp in txt_files:
        with fp.open("r", encoding="utf-8-sig", errors="replace") as f:
            for raw in f:
                line = raw.rstrip("\r\n")
                if not line or line.startswith("//") or line.startswith("#"):
                    continue
                pair, _ = split_xuat_key_value(line)
                if pair is None:
                    continue
                k, v = pair
                total_chars += len(k) + len(v)
                if k.startswith("sr:"):
                    raw_sr.append(strip_optional_quotes(k[3:])[0])
                elif k.startswith("r:"):
                    raw_r.append(strip_optional_quotes(k[2:])[0])
                else:
                    loaded_dict[k] = v
    t_parse = (time.perf_counter() - t0) * 1000.0

    t1 = time.perf_counter()
    compiled_regexes: List[Any] = []
    for pat in raw_r + raw_sr:
        try:
            compiled_regexes.append(re_engine.compile(convert_dotnet_regex_for_python(pat)))
        except Exception:
            pass
    t_compile = (time.perf_counter() - t1) * 1000.0

    # Retain active text dictionary and compiled regexes in memory
    retained_memory_store["text_dict"] = loaded_dict
    retained_memory_store["compiled_regexes"] = compiled_regexes
    rss_after = get_process_rss_mb()

    est_dotnet_ram_mb = ((total_chars * 2) + (len(loaded_dict) * 140) + (len(compiled_regexes) * 4096)) / (1024 * 1024)
    return {
        "disk_read_and_parse_ms": round(t_parse, 2),
        "regex_compile_ms": round(t_compile, 2),
        "total_text_startup_ms": round(t_parse + t_compile, 2),
        "lines_per_sec": round(inv.raw_lines / max((t_parse / 1000.0), 1e-6), 0),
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
) -> Dict[str, Any]:
    """
    Simulates XUAT TextureTranslationCache startup:
    1. Directory enumeration (Client subfolders vs Master root + subfolders)
    2. Filename hash extraction (1-hash [HASH] vs 2-hash [KEY-ORIG_HASH])
    3. Disk read + PNG IHDR CRC32 validation + file size tracking + XUAT 10-hex SHA1 check
    4. Memory retention:
       - Modified textures (currentHash != originalHash, or LoadUnmodifiedTextures=True)
         are loaded and retained in memory.
       - Unmodified datamine textures (currentHash == originalHash, matching CDN size/hash)
         are skipped/evicted from the in-memory cache.
    """
    rss_before = get_process_rss_mb()

    # Phase 1: OS directory enumeration
    t_enum_start = time.perf_counter()
    if texture_dir.exists():
        with os.scandir(texture_dir) as it:
            for entry in it:
                if entry.is_file(follow_symlinks=False):
                    if include_root and entry.name.lower().endswith(".png"):
                        pass
                elif entry.is_dir(follow_symlinks=False):
                    if exclude_dump and entry.name.lower() == "[dump]":
                        continue
                    for _, _, fns in os.walk(entry.path):
                        for fn in fns:
                            if fn.lower().endswith(".png"):
                                pass
    t_enum_ms = (time.perf_counter() - t_enum_start) * 1000.0

    # Phase 2: Filename hash parsing & duplicate key detection
    t_index_start = time.perf_counter()
    count_1hash = 0
    count_2hash = 0
    count_unhashed = 0
    seen_keys: Set[str] = set()
    duplicate_keys = 0

    for meta in entries:
        if meta.hash_mode == "1-hash":
            count_1hash += 1
        elif meta.hash_mode == "2-hash":
            count_2hash += 1
        else:
            count_unhashed += 1

        if meta.lookup_key in seen_keys:
            duplicate_keys += 1
        else:
            seen_keys.add(meta.lookup_key)
    t_index_ms = (time.perf_counter() - t_index_start) * 1000.0

    # Phase 3: Disk Read, PNG IHDR CRC32, File Size & XUAT SHA1 Verification
    total_files = len(entries)
    total_bytes = sum(m.size_bytes for m in entries)
    t_io_ms = 0.0
    io_extrapolated = False

    sampled_modified_count = 0
    sampled_modified_bytes = 0
    sampled_unmodified_count = 0
    sampled_unmodified_bytes = 0
    sampled_corrupt_png = 0
    sampled_1hash_size_records = 0

    # In-memory cache holding only modified textures (unmodified datamines are excluded)
    in_memory_textures: Dict[str, bytes] = {}
    one_hash_size_table: Dict[str, Tuple[int, int]] = {}  # key -> (byte_size, ihdr_crc32)

    if total_files > 0 and io_mode != "meta":
        if io_mode == "full" or total_files <= sample_n:
            targets = entries
        else:
            rng = random.Random(42)
            targets = rng.sample(entries, sample_n)
            io_extrapolated = True

        bytes_read_actual = 0
        t_io_start = time.perf_counter()

        for meta in targets:
            data = meta.path.read_bytes()
            actual_size = len(data)
            bytes_read_actual += actual_size

            # Validate PNG signature + IHDR chunk CRC32
            valid_png, _, _, ihdr_crc = inspect_png_header_and_crc(data)
            if not valid_png:
                sampled_corrupt_png += 1

            # Compute XUAT 10-hex SHA1 (HashHelper.Compute)
            current_hash = compute_xuat_sha1_hash(data)

            # Record file size & CRC32 for 1-hash entries
            if meta.hash_mode == "1-hash":
                sampled_1hash_size_records += 1
                one_hash_size_table[meta.lookup_key] = (actual_size, ihdr_crc)

            # Determine whether texture is modified vs unmodified/CDN-identical datamine
            if meta.original_hash is None:
                # Unhashed texture override is always treated as custom/modified
                is_modified = True
            else:
                # Both 1-hash [HASH] and 2-hash [KEY-ORIG_HASH] compare currentHash != originalHash
                is_modified = (current_hash != meta.original_hash)

            if cfg.load_unmodified_textures or is_modified:
                sampled_modified_count += 1
                sampled_modified_bytes += actual_size
                if cfg.cache_textures_in_memory:
                    # Retain modified texture bytes in RAM
                    in_memory_textures[meta.lookup_key] = data
            else:
                # Unmodified datamine (hash/size identical to original/CDN): escaped from RAM cache
                sampled_unmodified_count += 1
                sampled_unmodified_bytes += actual_size

        elapsed_io_ms = (time.perf_counter() - t_io_start) * 1000.0

        if io_extrapolated and bytes_read_actual > 0:
            file_ratio = total_files / len(targets)
            byte_ratio = total_bytes / bytes_read_actual
            t_io_ms = elapsed_io_ms * ((file_ratio * 0.4) + (byte_ratio * 0.6))
            est_modified_count = round(sampled_modified_count * file_ratio)
            est_modified_bytes = round(sampled_modified_bytes * byte_ratio)
            est_unmodified_count = max(0, total_files - est_modified_count)
            est_unmodified_bytes = max(0, total_bytes - est_modified_bytes)
        else:
            t_io_ms = elapsed_io_ms
            est_modified_count = sampled_modified_count
            est_modified_bytes = sampled_modified_bytes
            est_unmodified_count = sampled_unmodified_count
            est_unmodified_bytes = sampled_unmodified_bytes
    else:
        est_modified_count = total_files
        est_modified_bytes = total_bytes
        est_unmodified_count = 0
        est_unmodified_bytes = 0

    retained_memory_store[f"textures_{mode_label.lower()}"] = in_memory_textures
    retained_memory_store[f"one_hash_meta_{mode_label.lower()}"] = one_hash_size_table
    rss_after = get_process_rss_mb()

    total_startup_ms = t_enum_ms + t_index_ms + t_io_ms

    return {
        "mode": mode_label,
        "png_count": total_files,
        "total_size_mb": round(total_bytes / (1024 * 1024), 2),
        "hash_format_breakdown": {
            "one_hash_count": count_1hash,
            "two_hash_count": count_2hash,
            "unhashed_count": count_unhashed,
            "duplicate_keys": duplicate_keys,
        },
        "verification_summary": {
            "modified_loaded_count": est_modified_count,
            "modified_loaded_mb": round(est_modified_bytes / (1024 * 1024), 2),
            "unmodified_skipped_count": est_unmodified_count,
            "unmodified_skipped_mb": round(est_unmodified_bytes / (1024 * 1024), 2),
            "corrupt_png_in_sample": sampled_corrupt_png,
            "one_hash_size_checked": sampled_1hash_size_records,
        },
        "dir_enumeration_ms": round(t_enum_ms, 2),
        "filename_index_ms": round(t_index_ms, 2),
        "disk_read_crc_hash_ms": round(t_io_ms, 2),
        "io_mode_used": f"{io_mode}{' (extrapolated)' if io_extrapolated else ''}",
        "startup_total_ms": round(total_startup_ms, 2),
        "actual_rss_delta_mb": round(max(0.0, rss_after - rss_before), 2),
        "est_ram_retained_mb": round(est_modified_bytes / (1024 * 1024), 2) if cfg.cache_textures_in_memory else 0.0,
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

    print("\n  [TEXTURE FILES - Translation\\en\\Texture (CLIENT vs MASTER)]")
    print(f"    Client (subfolders only): {fmt_num(tx['client_pngs'])} PNG ({tx['client_mb']} MB) "
          f"[1-hash={tx['client_1hash']:,}, 2-hash={tx['client_2hash']:,}, unhashed={tx['client_unhashed']:,}]")
    print(f"    [Dump] subfolder        : {fmt_num(tx['dump_pngs'])} PNG ({tx['dump_mb']} MB)")
    print(f"    Root Texture\\ (datamine): {fmt_num(tx['root_pngs'])} PNG ({tx['root_mb']} MB)  <-- NOT scanned/loaded in Client")
    print(f"    Master Total (all PNGs) : {fmt_num(tx['master_total_pngs'])} PNG ({tx['master_total_mb']} MB) "
          f"[1-hash={tx['master_1hash']:,}, 2-hash={tx['master_2hash']:,}, unhashed={tx['master_unhashed']:,}]")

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

    print_header("5. STARTUP LOAD BENCHMARK & MEMORY RETENTION (CLIENT vs MASTER)")
    print("  [A. Text Load, Regex Compile & In-Memory Dictionary]")
    print(f"    Disk Read + Parse       : {b_txt['disk_read_and_parse_ms']:>9.2f} ms "
          f"({fmt_num(b_txt['lines_per_sec'])} lines/sec)")
    print(f"    Regex Compile (r:+sr:)  : {b_txt['regex_compile_ms']:>9.2f} ms")
    print(f"    Total Text Startup      : {b_txt['total_text_startup_ms']:>9.2f} ms")
    print(f"    Memory Retained (Text)  : Python RSS +{b_txt['actual_rss_delta_mb']} MB | Est. .NET Heap ~{b_txt['est_dotnet_ram_mb']} MB")

    print("\n  [B. Texture Load, CRC32/SHA1 Check & Memory Retention (Modified vs Escaped Datamine)]")
    print(f"  {'Mode':<8} | {'Total PNG':>9} | {'Modified(RAM)':>13} | {'Escaped(Skip)':>13} | "
          f"{'Enum(ms)':>8} | {'CRC+SHA1(ms)':>12} | {'TOTAL LOAD':>10}")
    print("  " + "-" * 86)
    for _, m in b_tex.items():
        v = m["verification_summary"]
        grand_total_s = (b_txt["total_text_startup_ms"] + m["startup_total_ms"]) / 1000.0
        print(
            f"  {m['mode']:<8} | {m['png_count']:>9,} | "
            f"{v['modified_loaded_count']:>7,} ({v['modified_loaded_mb']:>4.0f}M) | "
            f"{v['unmodified_skipped_count']:>7,} ({v['unmodified_skipped_mb']:>4.0f}M) | "
            f"{m['dir_enumeration_ms']:>8.1f} | {m['disk_read_crc_hash_ms']:>12.1f} | {grand_total_s:>8.2f} s"
        )
    for _, m in b_tex.items():
        v = m["verification_summary"]
        print(
            f"    * {m['mode']} [{m['io_mode_used']}]: "
            f"Retained in RAM = {v['modified_loaded_mb']} MB (RSS +{m['actual_rss_delta_mb']} MB) | "
            f"1-hash size-checked = {v['one_hash_size_checked']:,} | Corrupt PNG in sample = {v['corrupt_png_in_sample']}"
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

    if prev_report:
        print_header("7. COMPARISON AGAINST BASELINE (--compare)")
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


# =============================================================================
# 10. MAIN ENTRY POINT
# =============================================================================

def main() -> int:
    parser = argparse.ArgumentParser(
        description="Benchmark XUAT Text/Texture startup load (Client vs Master) & Regex Syntax/Loop Auditor."
    )
    parser.add_argument("--repo", type=Path, default=Path("."), help="Path to PriconneRe-TL root or src directory.")
    parser.add_argument("--lang", default="en", help="Translation language folder under BepInEx/Translation (default: en).")
    parser.add_argument("--mode", choices=["both", "client", "master"], default="both", help="Texture profile mode.")
    parser.add_argument("--include-dump", action="store_true", help="Include Texture\\[Dump] subfolder in Client profile.")
    parser.add_argument("--texture-io", choices=["sample", "full", "meta"], default="sample", help="PNG disk read & CRC/SHA1 mode.")
    parser.add_argument("--texture-samples", type=int, default=400, help="PNG sample size when --texture-io sample is used.")
    parser.add_argument("--runtime-samples", type=int, default=250, help="Sample size for runtime regex & recursion check.")
    parser.add_argument("--no-profile-rules", action="store_true", help="Skip Top 10 slowest regex profiling.")
    parser.add_argument("--show-all-lint", action="store_true", help="Print all regex errors and warnings to stdout.")
    parser.add_argument("--lint-export", type=Path, default=None, help="Export full regex audit report to .txt or .json.")
    parser.add_argument("--export", type=Path, default=None, help="Export full benchmark results to JSON.")
    parser.add_argument("--compare", type=Path, default=None, help="Compare current results against a previous JSON export.")
    args = parser.parse_args()

    bepinex_dir = discover_bepinex_dir(args.repo)
    if bepinex_dir is None:
        print(f"[ERROR] BepInEx directory could not be located from: {args.repo.resolve()}", file=sys.stderr)
        return 1

    text_dir = bepinex_dir / "Translation" / args.lang / "Text"
    texture_dir = bepinex_dir / "Translation" / args.lang / "Texture"

    if not text_dir.is_dir():
        print(f"[ERROR] Expected XUAT Text directory not found: {text_dir}", file=sys.stderr)
        return 1

    # Holds active in-memory text dictionary, compiled regexes, and modified texture bytes
    retained_memory_store: Dict[str, Any] = {}

    print(f"[1/4] Reading BepInEx config & scanning text + regex rules in {text_dir} ...")
    cfg = load_xuat_config(bepinex_dir)
    text_inv = scan_text_inventory(text_dir)
    rec_theory = compute_recursion_analysis(text_inv, cfg.max_text_parser_recursion)

    print(f"[2/4] Scanning Texture hierarchy (Client subfolders vs Master root+subfolders) in {texture_dir} ...")
    tex_inv = scan_texture_inventory(texture_dir)

    print("[3/4] Running startup load benchmark (in-memory text & CRC/SHA1 texture verification) ...")
    b_text = benchmark_text_startup(text_inv.txt_files, text_inv, retained_memory_store)

    client_entries = list(tex_inv.subfolder_pngs) + (list(tex_inv.dump_pngs) if args.include_dump else [])
    master_entries = list(tex_inv.root_pngs) + list(tex_inv.subfolder_pngs) + list(tex_inv.dump_pngs)

    b_textures: Dict[str, Any] = {}
    if args.mode in ("both", "client"):
        b_textures["client"] = benchmark_texture_startup(
            texture_dir, client_entries, "Client", False, not args.include_dump,
            args.texture_io, args.texture_samples, cfg, retained_memory_store,
        )
    if args.mode in ("both", "master"):
        b_textures["master"] = benchmark_texture_startup(
            texture_dir, master_entries, "Master", True, False,
            args.texture_io, args.texture_samples, cfg, retained_memory_store,
        )

    print(f"[4/4] Simulating runtime lookup, actual recursion depth & loop detection ({args.runtime_samples} samples) ...")
    b_runtime = benchmark_runtime(text_inv, cfg, args.runtime_samples, not args.no_profile_rules)

    report = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "regex_backend": REGEX_BACKEND,
        "config": {
            "bepinex_dir": str(bepinex_dir),
            "text_dir": str(text_dir),
            "texture_dir": str(texture_dir),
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
                "client_pngs": len(client_entries),
                "client_mb": round(sum(m.size_bytes for m in client_entries) / (1024 * 1024), 2),
                "client_1hash": sum(1 for m in client_entries if m.hash_mode == "1-hash"),
                "client_2hash": sum(1 for m in client_entries if m.hash_mode == "2-hash"),
                "client_unhashed": sum(1 for m in client_entries if m.hash_mode == "unhashed"),
                "dump_pngs": len(tex_inv.dump_pngs),
                "dump_mb": round(sum(m.size_bytes for m in tex_inv.dump_pngs) / (1024 * 1024), 2),
                "root_pngs": len(tex_inv.root_pngs),
                "root_mb": round(sum(m.size_bytes for m in tex_inv.root_pngs) / (1024 * 1024), 2),
                "master_total_pngs": len(master_entries),
                "master_total_mb": round(sum(m.size_bytes for m in master_entries) / (1024 * 1024), 2),
                "master_1hash": sum(1 for m in master_entries if m.hash_mode == "1-hash"),
                "master_2hash": sum(1 for m in master_entries if m.hash_mode == "2-hash"),
                "master_unhashed": sum(1 for m in master_entries if m.hash_mode == "unhashed"),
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