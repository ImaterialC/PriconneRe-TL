#!/usr/bin/env python3
"""Deterministic Pre-Translation Placeholder & Post-Translation Restoration Engine (v3).

Narrow 5-tag animate scope (F, M, PL, IT, U) with:
- Hard error on raw JP inputs containing '[[G_'.
- Protected-span masking (Unity rich text, NGUI codes, format placeholders, \\n, %3D, regex meta).
- \\n-normalized shadow view for jp_exclude (catches mid-word wraps without blocking
  separate-line names like 'よー\\nリリちゃん' or '<Name1>\\n<Name2>').
- katakana_word boundary with trailing end-of-phrase elongation exception.
- Runtime katakana stutter guard + targeted kanji stutter guard ('き[、・…]+騎士').
- Match-time honorific slots (10 locked slots, corpus-verified suffix_lexeme_excludes),
  leaving elongated honorific tails un-slotted while atomic PR #91 compounds win by longest-match.
- Strictly order-independent alias token mapping (same-en collapses to canonical ID;
  distinct-en emits own entry ID while linking entity_id in the occurrence ledger).
- Context-aware occurrence-level integrity gate (hard-reject / auto-allow / soft-flag),
  supporting deterministic self_ref_style ('first_person', 'third_person_name', 'mixed').
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
import json
from pathlib import Path

if __package__:
    from .catalog import rule_view
else:
    from catalog import rule_view

import re
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_GLOSSARY = REPO_ROOT / "docs" / "glossary"

ALLOWED_CONTEXTS: Tuple[str, ...] = ("all", "dialogue", "ui", "unit_name", "profile")

RAW_SENTINEL = "[[G_"
TOKEN_RE = re.compile(r"\[\[G_(F|M|PL|IT|U)_(\d{4,})(?::([a-z0-9_]+))?\]\]")
ANY_BRACKET_TOKEN_RE = re.compile(r"\[\[G_[^\]]*\]\]", re.IGNORECASE)
LEAK_RE = re.compile(
    r"\[\[[Gg]_[^\]]*\]\]|\[\[[Gg]_|(?<![A-Za-z0-9_])[Gg]_[A-Za-z]+_\d{4,}(?::[A-Za-z0-9_]+)?(?![A-Za-z0-9_])"
)

PURE_KATAKANA_RE = re.compile(r"^[ァ-ヶー・＝=＆&]+$")
KATAKANA_CHAR_RE = re.compile(r"[ァ-ヶー]")
TRAILING_ELONGATION_RE = re.compile(
    r"^([ーッっ]+)(?=$|[\s。、！？!?…「」『』（）()♪☆♡～〜・,.:;\"'\\])"
)
ELONGATED_HONORIFIC_RE = re.compile(
    r"^(?:さ[ー～〜]+ん|く[ー～〜]+ん|ちゃ[ー～〜]+ん|さま[ー～〜]+|せんぱ[ー～〜]+い|せんせ[ー～〜]+い|きゅ[ー～〜]+ん|は[ー～〜]+ん|た[ー～〜]+ん|っち[ー～〜]+)"
)
PROTECTED_SPAN_RE = re.compile(
    r"<(?:color|size|b|i|rub|/color|/size|/b|/i|/rub)(?:[^<>]*)?>"
    r"|\[(?:[0-9A-Fa-f]{6,8}(?:[,-][0-9A-Fa-f]{6,8})?|-)\]"
    r"|\[rub:[^\]\r\n]*\]|\[/rub\]"
    r"|\[/?size(?:=[^\]\r\n]*)?\]"
    r"|\[url=[^\]\r\n]*\]|\[/url\]"
    r"|\[/\]"
    r"|\[/?(?:b|i|u|s|sub|sup|c)\]"
    r"|\{[A-Za-z0-9_]+\}"
    r"|%[sd]"
    r"|\\n|\r\n|\r|\n|%3D",
    re.IGNORECASE,
)
KATAKANA_STUTTER_RE = re.compile(r"([ァ-ヶ]{1,2})[ーッっ]?([、・… \t\u3000]+)$")
KISHI_STUTTER_RE = re.compile(r"(?:^|[\s「『（(。！？!?…　]|\\n)き[、・…]+$")
FIRST_PERSON_EN_RE = re.compile(
    r"\b(?:I|I'm|I'll|I've|I'd|me|my|mine|myself|we|we're|we'll|we've|we'd|us|our|ours|ourselves)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class LedgerItem:
    token: str
    tag: str
    token_id: int
    entity_id: int
    source_entry_id: int
    en: str
    slot: Optional[str] = None
    slot_en: Optional[str] = None
    matched_jp: str = ""


@dataclass
class SubstituteOutput:
    masked_jp: str
    ledger: List[LedgerItem]
    active_unmasked_terms: List[Dict[str, str]]
    stutter_skips: List[Tuple[str, str]] = field(default_factory=list)
    unconfirmed: List[str] = field(default_factory=list)


@dataclass
class IntegrityReport:
    status: str  # "pass" | "soft_flag" | "hard_reject"
    restored_en: Optional[str]
    hard_errors: List[str] = field(default_factory=list)
    soft_flags: List[str] = field(default_factory=list)
    avoid_warnings: List[str] = field(default_factory=list)


def _find_all_intervals(text: str, needle: str) -> List[Tuple[int, int]]:
    if not needle:
        return []
    out: List[Tuple[int, int]] = []
    pos = 0
    while True:
        idx = text.find(needle, pos)
        if idx == -1:
            break
        out.append((idx, idx + len(needle)))
        pos = idx + 1
    return out


def _overlaps_any(start: int, end: int, intervals: Sequence[Tuple[int, int]]) -> bool:
    for a, b in intervals:
        if start < b and a < end:
            return True
    return False


def _build_shadow_view(raw_text: str) -> Tuple[str, List[int]]:
    """Strip literal '\\n' escapes and real newlines while tracking each shadow char's raw index."""
    chars: List[str] = []
    raw_indices: List[int] = []
    i = 0
    n = len(raw_text)
    while i < n:
        if i + 1 < n and raw_text[i] == "\\" and raw_text[i + 1] == "n":
            i += 2
            continue
        if i + 1 < n and raw_text[i] == "\r" and raw_text[i + 1] == "\n":
            i += 2
            continue
        if raw_text[i] in ("\r", "\n"):
            i += 1
            continue
        chars.append(raw_text[i])
        raw_indices.append(i)
        i += 1
    return "".join(chars), raw_indices


def _shadow_exclude_intervals(
    raw_text: str, shadow_text: str, shadow_to_raw: List[int], excludes: Sequence[str]
) -> List[Tuple[int, int]]:
    """Compute raw [start, end) excluded intervals from both raw and \\n-unwrapped shadow text."""
    intervals: List[Tuple[int, int]] = []
    for ex in excludes:
        if not ex:
            continue
        if ex in raw_text:
            intervals.extend(_find_all_intervals(raw_text, ex))
        if ex in shadow_text:
            for s_start, s_end in _find_all_intervals(shadow_text, ex):
                r_start = shadow_to_raw[s_start]
                r_end = shadow_to_raw[s_end - 1] + 1
                intervals.append((r_start, r_end))
    return intervals


def _compile_avoid_re(term: str, *, case_sensitive: bool = False) -> re.Pattern[str]:
    flags = 0 if case_sensitive else re.IGNORECASE
    return re.compile(
        rf"(?<![A-Za-z0-9'\u2019]){re.escape(term)}(?![A-Za-z0-9])",
        flags,
    )


def _avoid_pattern_for_entry(term: str, entry: Dict[str, Any]) -> re.Pattern[str]:
    """Compile an avoid regex; use case-sensitive matching if ignorecase matches canonical EN."""
    pat = _compile_avoid_re(term, case_sensitive=False)
    en_val = entry.get("en", "")
    plural_val = entry.get("plural_en", "")
    if (en_val and pat.search(en_val)) or (plural_val and pat.search(plural_val)):
        return _compile_avoid_re(term, case_sensitive=True)
    return pat


class GlossaryPlaceholderEngine:
    """Stateless-friendly v3 substitution and restoration engine."""

    def __init__(self, glossary_data: Dict[str, Any]) -> None:
        if glossary_data.get("schema_version") != 3:
            raise ValueError(
                f"Expected glossary schema_version == 3, got {glossary_data.get('schema_version')!r}"
            )
        self.data = glossary_data
        self.entries_by_id: Dict[int, Dict[str, Any]] = {}
        self.active_entries: List[Dict[str, Any]] = []
        for entry in glossary_data.get("entries", []):
            eid = int(entry["id"])
            self.entries_by_id[eid] = entry
            if entry.get("status", "active") == "active":
                self.active_entries.append(entry)

        # Build honorific suffix lookup (longest JP first) and slot -> en map
        hon = glossary_data.get("honorifics", {})
        self.suffixes: List[Tuple[str, str, str]] = []
        self.slot_to_en: Dict[str, str] = {}
        for item in hon.get("suffixes", []):
            slot = item["slot"]
            en_suf = item["en"]
            self.slot_to_en[slot] = en_suf
            for sjp in item["jp"]:
                self.suffixes.append((sjp, slot, en_suf))
        self.suffixes.sort(key=lambda x: (-len(x[0]), x[0]))
        self.suffix_lexeme_excludes: Tuple[str, ...] = tuple(
            hon.get("suffix_lexeme_excludes", [])
        )

        # Guardrails forbidden RHS patterns
        self.forbidden_rhs: List[Tuple[str, re.Pattern[str], str]] = [
            (p["id"], re.compile(p["pattern"], re.IGNORECASE), p["reason"])
            for p in glossary_data.get("guardrails", {}).get("forbidden_rhs_patterns", [])
        ]

        # Pre-index maskable vs unmasked active surfaces
        self.maskable_surfaces: List[Tuple[str, Dict[str, Any]]] = []
        self.maskable_entries_by_surface: Dict[str, List[Dict[str, Any]]] = {}
        self.unmasked_surfaces: List[Tuple[str, Dict[str, Any]]] = []
        for entry in self.active_entries:
            mode = entry.get("mode", "prompt_only")
            cat = entry["category"]
            surfaces = [entry["jp"], *entry.get("aliases_jp", [])]
            if cat in ("character", "nickname") and mode in ("auto", "context_gated"):
                for s in surfaces:
                    if s:
                        self.maskable_surfaces.append((s, entry))
                        self.maskable_entries_by_surface.setdefault(s, []).append(entry)
            elif cat in ("character", "guild", "term", "nickname") and mode == "prompt_only":
                for s in surfaces:
                    if s:
                        self.unmasked_surfaces.append((s, entry))

    @classmethod
    def from_file(cls, path: Path = DEFAULT_GLOSSARY) -> "GlossaryPlaceholderEngine":
        return cls(rule_view(path))

    def resolve_canonical(self, entry: Dict[str, Any]) -> Dict[str, Any]:
        if "entity_id" in entry:
            return self.entries_by_id[int(entry["entity_id"])]
        return entry

    def derive_tag(self, entry: Dict[str, Any]) -> str:
        canon = self.resolve_canonical(entry)
        if canon.get("number", "singular") == "plural":
            return "PL"
        pronoun = canon.get("pronoun", "they")
        if pronoun == "she":
            return "F"
        if pronoun == "he":
            return "M"
        if pronoun == "it":
            return "IT"
        return "U"

    def token_id_for(self, entry: Dict[str, Any]) -> int:
        """Strictly order-independent alias token mapping:
        - Same-en alias collapses to canonical entity_id.
        - Distinct-en alias or nickname emits its own entry id.
        """
        if entry.get("surface_role") == "alias" and "entity_id" in entry:
            canon = self.entries_by_id[int(entry["entity_id"])]
            if entry["en"] == canon["en"]:
                return int(canon["id"])
        return int(entry["id"])

    def _effective_boundary(self, entry: Dict[str, Any], surface: str) -> str:
        if "boundary_override" in entry:
            return entry["boundary_override"]
        if PURE_KATAKANA_RE.match(surface):
            return "katakana_word"
        return "none"

    def _allow_honorific_slot(self, entry: Dict[str, Any]) -> bool:
        if "allow_honorific_slot" in entry:
            return bool(entry["allow_honorific_slot"])
        return entry["category"] == "character" and entry.get("number", "singular") == "singular"

    def _context_allows(self, entry: Dict[str, Any], context: str) -> bool:
        ctxs = entry.get("contexts", ["all"])
        return "all" in ctxs or context in ctxs

    def _is_stuttered(self, jp_text: str, start: int, surface: str) -> bool:
        # Targeted kanji stutter guard: き、騎士... / き……騎士... (never あ、主さま)
        if surface.startswith("騎士") and start >= 2:
            prefix = jp_text[max(0, start - 8) : start]
            if KISHI_STUTTER_RE.search(prefix):
                return True
        if start < 2 or not PURE_KATAKANA_RE.match(surface):
            return False
        prefix_window = jp_text[max(0, start - 6) : start]
        m = KATAKANA_STUTTER_RE.search(prefix_window)
        if not m:
            return False
        return surface.startswith(m.group(1))

    def _check_katakana_boundary(
        self, jp_text: str, start: int, end: int
    ) -> Tuple[bool, Optional[str]]:
        if start > 0 and KATAKANA_CHAR_RE.match(jp_text[start - 1]):
            return False, None
        if end < len(jp_text) and KATAKANA_CHAR_RE.match(jp_text[end]):
            m = TRAILING_ELONGATION_RE.match(jp_text[end:])
            if m:
                return True, m.group(1)
            return False, None
        return True, None

    def substitute(
        self,
        jp_text: str,
        *,
        context: str = "dialogue",
        active_entity_ids: Optional[Set[int]] = None,
        active_entry_ids: Optional[Set[int]] = None,
        is_regex_line: bool = False,
    ) -> SubstituteOutput:
        if context not in ALLOWED_CONTEXTS:
            raise ValueError(
                f"Invalid context {context!r}; expected one of {ALLOWED_CONTEXTS}"
            )
        if RAW_SENTINEL.lower() in jp_text.lower():
            raise ValueError(
                f"Raw JP input contains forbidden placeholder sentinel {RAW_SENTINEL!r}"
            )

        protected: List[Tuple[int, int]] = [
            (m.start(), m.end()) for m in PROTECTED_SPAN_RE.finditer(jp_text)
        ]
        if is_regex_line:
            for m in re.finditer(r"\([^)]*\)|\[[^\]]*\]|\\.", jp_text):
                protected.append((m.start(), m.end()))

        shadow_text, shadow_to_raw = _build_shadow_view(jp_text)

        candidates: List[Tuple[int, int, str, Dict[str, Any], Optional[str], bool]] = []
        stutter_skips: List[Tuple[str, str]] = []
        active_unmasked: List[Dict[str, str]] = []
        seen_unmasked: Set[int] = set()

        gated = []
        for surface, entry in self.maskable_surfaces:
            if surface not in jp_text:
                continue
            if not self._context_allows(entry, context):
                continue
            mode = entry.get("mode", "prompt_only")
            entity_id = int(entry.get("entity_id", entry["id"]))
            needs_context = mode == "context_gated" and (
                entity_id not in (active_entity_ids or ()) and entry["id"] not in (active_entry_ids or ())
            )

            excl_intervals = _shadow_exclude_intervals(
                jp_text, shadow_text, shadow_to_raw, entry.get("jp_exclude", [])
            )
            boundary = self._effective_boundary(entry, surface)

            for start, end in _find_all_intervals(jp_text, surface):
                if _overlaps_any(start, end, protected):
                    continue
                if excl_intervals and _overlaps_any(start, end, excl_intervals):
                    continue
                elong: Optional[str] = None
                if boundary == "katakana_word":
                    ok, elong = self._check_katakana_boundary(jp_text, start, end)
                    if not ok:
                        continue
                if needs_context:
                    gated.append((start, end, entry["en"]))
                    continue
                is_stuttered = self._is_stuttered(jp_text, start, surface)
                candidates.append((start, end, surface, entry, elong, is_stuttered))

        # Deterministic overlap resolution:
        # 1. Longest JP match span
        # 2. Lexicalized compound/nickname over base name on equal length
        # 3. Leftmost start offset
        candidates.sort(
            key=lambda c: (
                -(c[1] - c[0]),
                0 if c[3]["category"] == "nickname" else 1,
                c[0],
            )
        )

        winning: List[Tuple[int, int, str, Dict[str, Any], Optional[str], bool]] = []
        occupied: List[Tuple[int, int]] = []
        for cand in candidates:
            if _overlaps_any(cand[0], cand[1], occupied):
                continue
            winning.append(cand)
            occupied.append((cand[0], cand[1]))
        winning.sort(key=lambda c: c[0])

        accepted: List[Tuple[int, int, str, Dict[str, Any], Optional[str]]] = []
        for start, end, surface, entry, elong, is_stuttered in winning:
            if is_stuttered:
                snippet = jp_text[max(0, start - 6) : min(len(jp_text), end + 4)]
                stutter_skips.append((snippet, surface))
                eid = int(entry["id"])
                if eid not in seen_unmasked:
                    seen_unmasked.add(eid)
                    active_unmasked.append(
                        {
                            "id": str(eid),
                            "category": entry["category"],
                            "jp": entry["jp"],
                            "en": entry["en"],
                        }
                    )
            else:
                accepted.append((start, end, surface, entry, elong))

        out_parts: List[str] = []
        ledger: List[LedgerItem] = []
        cursor = 0

        for idx_i, (start, end, surface, entry, elong) in enumerate(accepted):
            next_start = accepted[idx_i + 1][0] if idx_i + 1 < len(accepted) else len(jp_text)
            out_parts.append(jp_text[cursor:start])

            tag = self.derive_tag(entry)
            token_id = self.token_id_for(entry)
            entity_id = int(entry.get("entity_id", entry["id"]))
            restore_en = self.entries_by_id[token_id]["en"]

            slot: Optional[str] = None
            slot_en: Optional[str] = None
            consume_end = end

            if self._allow_honorific_slot(entry) and elong is None and end < next_start:
                tail = jp_text[end:next_start]
                # Leave elongated honorific tails un-slotted outside the token
                if not ELONGATED_HONORIFIC_RE.match(tail):
                    blocked = any(tail.startswith(lex) for lex in self.suffix_lexeme_excludes)
                    if not blocked:
                        for suf_jp, suf_slot, suf_en in self.suffixes:
                            if tail.startswith(suf_jp) and not _overlaps_any(
                                end, end + len(suf_jp), protected
                            ):
                                slot = suf_slot
                                slot_en = suf_en
                                consume_end = end + len(suf_jp)
                                break

            token = (
                f"[[G_{tag}_{token_id:04d}:{slot}]]"
                if slot
                else f"[[G_{tag}_{token_id:04d}]]"
            )
            out_parts.append(token)
            ledger.append(
                LedgerItem(
                    token=token,
                    tag=tag,
                    token_id=token_id,
                    entity_id=entity_id,
                    source_entry_id=int(entry["id"]),
                    en=restore_en,
                    slot=slot,
                    slot_en=slot_en,
                    matched_jp=jp_text[start:consume_end],
                )
            )
            cursor = consume_end

        out_parts.append(jp_text[cursor:])
        masked_jp = "".join(out_parts)

        # Active-line unmasked term selector (guilds, terms, expressive nicknames)
        for surface, entry in self.unmasked_surfaces:
            if not self._context_allows(entry, context):
                continue
            eid = int(entry["id"])
            if eid in seen_unmasked or surface not in jp_text:
                continue
            excl_intervals = _shadow_exclude_intervals(
                jp_text, shadow_text, shadow_to_raw, entry.get("jp_exclude", [])
            )
            boundary = self._effective_boundary(entry, surface)
            matched = False
            for s, e in _find_all_intervals(jp_text, surface):
                if _overlaps_any(s, e, protected):
                    continue
                if excl_intervals and _overlaps_any(s, e, excl_intervals):
                    continue
                if boundary == "katakana_word":
                    ok, _ = self._check_katakana_boundary(jp_text, s, e)
                    if not ok:
                        continue
                matched = True
                break
            if matched:
                seen_unmasked.add(eid)
                active_unmasked.append(
                    {
                        "id": str(eid),
                        "category": entry["category"],
                        "jp": entry["jp"],
                        "en": entry["en"],
                    }
                )

        return SubstituteOutput(
            masked_jp=masked_jp,
            unconfirmed=sorted({name for start, end, name in gated
                                if not _overlaps_any(start, end, occupied)}),
            ledger=ledger,
            active_unmasked_terms=active_unmasked,
            stutter_skips=stutter_skips,
        )

    def verify_and_restore(
        self,
        en_text: str,
        ledger: Sequence[LedgerItem],
        *,
        context: str = "dialogue",
        speaker_id: Optional[int] = None,
        active_unmasked_terms: Optional[Sequence[Dict[str, str]]] = None,
        stutter_skips: Optional[Sequence[Tuple[str, str]]] = None,
    ) -> IntegrityReport:
        if context not in ALLOWED_CONTEXTS:
            raise ValueError(
                f"Invalid context {context!r}; expected one of {ALLOWED_CONTEXTS}"
            )
        hard_errors: List[str] = []
        soft_flags: List[str] = []
        avoid_warnings: List[str] = []

        # Normalize literal \\n and real newline wraps (CRLF, CR, LF) for structural inspection
        norm_en = re.sub(r"\\n|\r\n|\r|\n", " ", en_text)

        # 1. Inspect all [[G_...]] bracketed tokens in EN output
        expected_counts = Counter(item.token for item in ledger)
        expected_by_id: Dict[int, Set[str]] = {}
        item_by_token: Dict[str, LedgerItem] = {}
        for item in ledger:
            expected_by_id.setdefault(item.token_id, set()).add(item.token)
            item_by_token[item.token] = item

        found_tokens: List[str] = []
        for m in ANY_BRACKET_TOKEN_RE.finditer(norm_en):
            raw_tok = m.group(0)
            tm = TOKEN_RE.fullmatch(raw_tok)
            if not tm:
                hard_errors.append(f"Malformed placeholder token syntax: {raw_tok!r}")
                continue
            tag, id_str, slot = tm.group(1), tm.group(2), tm.group(3)
            tid = int(id_str)
            if raw_tok not in expected_counts:
                if tid in expected_by_id:
                    hard_errors.append(
                        f"Mutated tag/slot on token {raw_tok!r}; expected one of {sorted(expected_by_id[tid])}"
                    )
                else:
                    hard_errors.append(f"Unknown placeholder ID not in ledger: {raw_tok!r}")
                continue
            found_tokens.append(raw_tok)

        # Check for unclosed '[[G_' or bracket-stripped 'G_<TAG>_<ID>' leaks
        stripped_valid = TOKEN_RE.sub("", norm_en)
        for lm in LEAK_RE.finditer(stripped_valid):
            hard_errors.append(f"Leaked or malformed placeholder remnant: {lm.group(0)!r}")

        # 2. Context-aware occurrence-level ledger verification
        output_counts = Counter(found_tokens)
        has_first_person_en = bool(FIRST_PERSON_EN_RE.search(norm_en))

        for tok, in_count in expected_counts.items():
            out_count = output_counts.get(tok, 0)
            item = item_by_token[tok]
            canon = self.entries_by_id[item.entity_id]
            self_ref = canon.get("self_ref_style", "first_person")
            members = canon.get("members", [])

            if out_count == in_count:
                continue
            if out_count > in_count:
                soft_flags.append(
                    f"In-ledger token duplication for {tok}: input={in_count}, output={out_count}"
                )
                continue

            # out_count < in_count
            if out_count >= 1 and in_count >= 2:
                # Auto-allow repeat pronominalization (>=2 -> >=1)
                continue

            # out_count == 0
            if context in ("ui", "unit_name", "profile"):
                hard_errors.append(
                    f"Required UI/structured token dropped (output==0): {tok}"
                )
                continue

            # Dialogue drop checks: auto-allow vs soft-flag
            if speaker_id is not None and item.entity_id == speaker_id:
                if self_ref == "first_person":
                    continue  # Auto-allow 1st-person self-reference elision
                if self_ref == "mixed" and has_first_person_en:
                    continue  # Deterministic 'mixed' license when EN uses 1st-person pronoun
                soft_flags.append(
                    f"Self-reference drop for {tok} (self_ref_style={self_ref!r}): input={in_count}, output=0"
                )
                continue

            if speaker_id is not None and speaker_id in members:
                continue  # Auto-allow duo/trio 'we' elision

            soft_flags.append(
                f"2nd/3rd-person token drop for {tok}: input={in_count}, output=0"
            )

        if hard_errors:
            return IntegrityReport(
                status="hard_reject",
                restored_en=None,
                hard_errors=hard_errors,
                soft_flags=soft_flags,
            )

        # 3. Order-independent 1:1 restoration + duplicate trailing suffix dedup
        def _replace(match: re.Match[str]) -> str:
            item = item_by_token[match.group(0)]
            if item.slot_en is not None:
                return f"{item.en}{item.slot_en}"
            if item.slot:
                return f"{item.en}{self.slot_to_en[item.slot]}"
            return item.en

        pieces = []
        cursor = 0
        for match in TOKEN_RE.finditer(en_text):
            pieces.extend((en_text[cursor:match.start()], _replace(match)))
            cursor = match.end()
            suffix = item_by_token[match.group()].slot_en
            if suffix:
                repeat = re.compile(rf"(?:[ \t]*{re.escape(suffix)}(?!\w))+", re.I)
                duplicate = repeat.match(en_text, cursor)
                if duplicate:
                    cursor = duplicate.end()
        pieces.append(en_text[cursor:])
        restored = "".join(pieces)

        # Final post-restoration leak check
        if LEAK_RE.search(restored):
            return IntegrityReport(
                status="hard_reject",
                restored_en=None,
                hard_errors=["Post-restoration placeholder leak detected."],
                soft_flags=soft_flags,
            )

        # 4. Post-restoration guardrails & active-line avoid audit
        norm_restored = re.sub(r"\\n|\r\n|\r|\n", " ", restored)

        for pat_id, pat_re, reason in self.forbidden_rhs:
            if pat_re.search(norm_restored):
                hard_errors.append(f"[{pat_id}] {reason}")

        audit_ids: List[int] = []
        seen_audit: Set[int] = set()

        def _add_audit_id(eid: int) -> None:
            if eid not in seen_audit:
                seen_audit.add(eid)
                audit_ids.append(eid)

        for item in ledger:
            if output_counts.get(item.token, 0) < expected_counts[item.token]:
                _add_audit_id(item.source_entry_id)
                _add_audit_id(item.token_id)

        if active_unmasked_terms:
            for term in active_unmasked_terms:
                eid = int(term["id"])
                _add_audit_id(eid)
                entry = self.entries_by_id.get(eid)
                if entry is not None:
                    _add_audit_id(self.token_id_for(entry))

        if stutter_skips:
            for _, surface in stutter_skips:
                for entry in self.maskable_entries_by_surface.get(surface, []):
                    if self._context_allows(entry, context):
                        _add_audit_id(int(entry["id"]))
                        _add_audit_id(self.token_id_for(entry))

        for eid in audit_ids:
            entry = self.entries_by_id.get(eid)
            if not entry:
                continue
            enforce = entry.get("enforce", "advisory")
            if enforce == "none":
                continue
            for bad in entry.get("avoid", []):
                if _avoid_pattern_for_entry(bad, entry).search(norm_restored):
                    msg = (
                        f"Found forbidden '{bad}' for '{entry['jp']}' "
                        f"(expected '{entry['en']}')"
                    )
                    if enforce == "error":
                        hard_errors.append(msg)
                    elif enforce == "warning":
                        avoid_warnings.append(msg)
                        soft_flags.append(msg)
                    elif enforce == "advisory":
                        avoid_warnings.append(msg)

        if hard_errors:
            return IntegrityReport(
                status="hard_reject",
                restored_en=None,
                hard_errors=hard_errors,
                soft_flags=soft_flags,
                avoid_warnings=avoid_warnings,
            )

        status = "soft_flag" if soft_flags else "pass"
        return IntegrityReport(
            status=status,
            restored_en=restored,
            hard_errors=[],
            soft_flags=soft_flags,
            avoid_warnings=avoid_warnings,
        )
