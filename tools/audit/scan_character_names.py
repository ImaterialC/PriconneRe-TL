#!/usr/bin/env python3
"""Read-only, commit-pinned Character Names candidate scanner (Audit 01-C)."""
import argparse
import collections
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

BASE = "ecc69062ca9e1431f699cbdc4b51326fe12a5153"
POLICY = "7045284068da7aa8f29987cdcafa8eddab2b7904"
POLICY_PATH = "docs/glossary/VOLUME_I_CHARACTER_NAMES.md"
ROOT = "src/BepInEx/Translation/en/"
TEXT = ROOT + "Text/"
ALIAS = ROOT + "Other/unit_names.txt"
# Historical detection vocabulary only. Canonical forms come from the pinned policy.
VARIANTS = {
    "Kyaru": ["Karyl"], "Kuuka": ["Kuka"], "Kyouka": ["Kyoka"],
    "Quria": ["Clear", "Clia"], "Riri": ["Lily", "Lili"],
    "Wurm": ["Wyrm"], "Lului": ["Rurui", "R'lyeh", "R’lyeh"],
    "Kanon": ["Canon"], "Kururu": ["Cleuru"], "Tia": ["Tear"],
    "Nebbia": ["Nebia", "Navi"], "Illya": ["Ilya"],
    "Nephi Nela": ["Nephy Nela", "Nephi Nella", "Nephy Nella"],
    "Ho-oh": ["Ho-ou", "Houou", "Ho Oh"], "Lou": ["Luu", "Ruu"],
    "Naana": ["Nana"], "Erika": ["Erica"], "Emi": ["Emmy", "Emmyy"],
    "Euros": ["Eurus"], "Liza Freyja": ["Lisa Freyja", "Liza Freya", "Lisa Freya"],
    "Ryuuji": ["Ryuji", "Ryūji"],
}
# Separate review queue: policy-derived examples, NOT additional approved spellings.
ORDER = {
    "遠見空花": "Kuuka Tomi", "百地希留耶": "Kiruya Momochi",
    "阿賀斗紫布菜": "Shifuna Agato", "草野優衣": "Yui Kusano",
    "春咲ひより": "Hiyori Harusaki", "春咲": "Harusaki",
    "士条怜": "Rei Shijō", "士条": "Shijō", "模索路晶": "Akira Mosakuji",
    "氷川鏡華": "Kyouka Hikawa", "北条綾音": "Ayane Hōjō",
    "藤堂秋乃": "Akino Tōdō", "大神美冬": "Mifuyu Ōgami",
    "真行寺由仁": "Yuni Shinyōji", "黒江花子": "Hanako Kuroe",
    "遠野帆稀": "Homare Tōno", "鬼道 嘉夜": "Kaya Kidō", "鬼道": "Kidō",
    "千里真那": "Mana Senri", "現士見似々花": "Neneka Utsushimi",
}
NOTES = re.compile(r"\bTL\s*Note\s*:", re.I)
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_NO_LAZY_FETCH="1",
           GIT_TERMINAL_PROMPT="0")


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args],
                                   stderr=subprocess.PIPE, env=ENV)


def revision(repo, ref):
    return git(repo, "rev-parse", "--verify", "--end-of-options",
               ref + "^{commit}").decode("ascii").strip()


def load_policy(raw):
    section = raw.split("## Explicit spelling decisions", 1)[1].split("\n## ", 1)[0]
    rules = collections.defaultdict(list)
    for line in section.splitlines():
        if not line.startswith("| "):
            continue
        jp, en, *_ = (x.strip() for x in line.strip("|").split("|"))
        if jp == "Japanese":
            continue
        rules[en].append(jp)
    if set(rules) != set(VARIANTS) or sum(map(len, rules.values())) != 22:
        raise ValueError("Policy schema or spellings changed; review detector vocabulary.")
    return dict(rules)


def separator(line):
    """First equals not preceded by an odd run of backslashes."""
    slash = 0
    for i, ch in enumerate(line):
        if ch == "=" and slash % 2 == 0:
            return i
        slash = slash + 1 if ch == "\\" else 0
    return -1


def pattern(values):
    return re.compile(r"(?<!\w)(?:" + "|".join(
        re.escape(v) for v in sorted(values, key=len, reverse=True)) + r")(?!\w)", re.I)


def spaces(text):
    # Keep raw RHS character offsets stable; not a full XUnity escape decoder.
    return re.sub(r"\\[nrt]", "  ", text)


def findings(path, line_no, line, rules):
    """Return (record kind, candidate rows); never return a rewritten record."""
    def row(kind, jp, en, observed, expected, **extra):
        return dict(path=path, line=line_no, kind=kind, jp=jp, en=en,
                    observed=observed, expected=expected, **extra)
    stripped = line.lstrip()
    if not stripped or stripped.startswith(("//", "#")):
        return "blank_or_comment", []
    if stripped.startswith(("r:", "sr:")):
        return "regex_rule", []
    i = separator(line)
    if i < 0:
        if stripped.strip() == "Wyrm's Birthday":
            return "nonmapping", [row("heading_review", "", line, stripped.strip(),
                                      "Wurm's Birthday")]
        return "nonmapping", []
    jp, en = line[:i], line[i+1:]
    out = []
    if path == ALIAS:
        tokens = [s.strip() for s in en.split(";")]
        for canonical, forms in rules.items():
            if jp in forms and canonical not in tokens:
                out.append(row("alias_canonical_absent_review", jp, en, en, canonical))
            elif jp in forms and tokens[0] != canonical:
                out.append(row("alias_primary_order_review", jp, en, tokens[0], canonical))
        return "alias_mapping", out
    note = NOTES.search(spaces(en))
    for canonical, forms in rules.items():
        hits = [form for form in forms if form in jp]
        # Contextual real-world alias: explicitly not an approved JP key.
        alias_hit = canonical == "Riri" and "莉々" in jp
        if not hits and not alias_hit:
            continue
        exact = jp in forms
        matches = list(pattern(VARIANTS[canonical]).finditer(spaces(en)))
        for m in matches:
            observed = en[m.start():m.end()]
            if note and m.start() >= note.start():
                kind = "protected_translator_note_review"
            elif canonical == "Quria" and "クリア" not in jp.replace("ゲームクリア", ""):
                kind = "protected_game_term_review"
            elif exact and en.strip().casefold() == observed.casefold():
                kind = "exact_key_candidate"
            else:
                kind = "context_review"
            out.append(row(kind, jp, en, observed, canonical,
                           rhs_start=m.start(), rhs_end=m.end(),
                           jp_forms=hits, unverified_source_alias=alias_hit))
        # Unknown spelling on an exact source key must not silently pass.
        if exact and not matches and not pattern([canonical]).search(
                spaces(en[:note.start()] if note else en)):
            out.append(row("exact_key_unrecognized_review", jp, en, en, canonical))
    if jp in ORDER and en.strip() != ORDER[jp]:
        out.append(row("realworld_policy_review", jp, en, en, ORDER[jp]))
    if "リーザ" in jp and "リーザ・フレイヤ" not in jp:
        for m in pattern(["Lisa"]).finditer(spaces(en)):
            kind = ("protected_translator_note_review" if note and m.start() >= note.start()
                    else "short_name_lead_review")
            out.append(row(kind, jp, en, en[m.start():m.end()], "Liza",
                           rhs_start=m.start(), rhs_end=m.end()))
    return "literal_mapping", out


def entries(repo, ref):
    raw = git(repo, "ls-tree", "-r", "-z", "--full-tree", ref, "--", TEXT, ALIAS)
    for item in raw.split(b"\0"):
        if not item:
            continue
        meta, path = item.split(b"\t", 1)
        mode, typ, oid = meta.decode("ascii").split()
        path = path.decode("utf-8", errors="strict")
        if (path.startswith(TEXT) and path.endswith(".txt")) or path == ALIAS:
            yield path, mode, typ, oid


def emit(stream, obj):
    stream.write(json.dumps(obj, ensure_ascii=False, sort_keys=True) + "\n")


def scan(repo, ref, policy_ref, output):
    repo = Path(git(repo, "rev-parse", "--show-toplevel").decode("utf-8").strip()).resolve()
    output = output.resolve()
    if output == repo or repo in output.parents:
        raise ValueError("Output must be a NEW directory outside the repository.")
    ref, policy_ref = revision(repo, ref), revision(repo, policy_ref)
    raw_policy = git(repo, "show", policy_ref + ":" + POLICY_PATH)
    rules = load_policy(raw_policy.decode("utf-8-sig"))
    manifest = sorted(entries(repo, ref))
    text_total = sum(p.startswith(TEXT) for p, *_ in manifest)
    if not text_total or (ref == BASE and text_total != 1829):
        raise ValueError("Unexpected corpus manifest; abort rather than report false coverage.")
    output.mkdir(parents=True, exist_ok=False)
    counts = collections.Counter()
    kinds = collections.Counter()
    variants = collections.Counter()
    with (output / "manifest.jsonl").open("x", encoding="utf-8", newline="\n") as mf, \
         (output / "findings.jsonl").open("x", encoding="utf-8", newline="\n") as ff:
        for path, mode, typ, oid in manifest:
            scope = "alias" if path == ALIAS else "text"
            info = dict(path=path, git_blob=oid, mode=mode, scope=scope)
            local = collections.Counter()
            try:
                if typ != "blob" or mode not in ("100644", "100755"):
                    raise ValueError("Not a regular Git blob")
                raw = git(repo, "cat-file", "blob", oid)
                decoded = raw.decode("utf-8-sig", errors="strict")
                info.update(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
                for number, line in enumerate(decoded.split("\n"), 1):
                    record, rows = findings(path, number, line.removesuffix("\r"), rules)
                    local[record] += 1
                    for item in rows:
                        emit(ff, item)
                        kinds[item["kind"]] += 1
                        if item["kind"] in ("exact_key_candidate", "context_review"):
                            variants[(item["observed"].casefold(), item["expected"])] += 1
                info.update(status="scanned", record_counts=dict(local))
                counts[scope + "_scanned"] += 1
            except (subprocess.CalledProcessError, UnicodeError, ValueError) as exc:
                info.update(status="failed", error=str(exc))
                counts[scope + "_failed"] += 1
            emit(mf, info)
    summary = dict(baseline=ref, policy_ref=policy_ref, policy_path=POLICY_PATH,
                   policy_sha256=hashlib.sha256(raw_policy).hexdigest(),
                   expected_text_files=text_total, expected_alias_files=len(manifest)-text_total,
                   coverage=dict(counts), finding_kinds=dict(kinds),
                   selected_variant_counts=[dict(observed=k[0], expected=k[1], count=v)
                                            for k, v in sorted(variants.items())],
                   complete_text_read=counts["text_scanned"] == text_total,
                   complete_manifest_read=sum(counts[k] for k in ("text_scanned", "alias_scanned"))
                                          == len(manifest),
                   limitations="Selected variants and exact keys only; not aligned or exhaustive semantic audit.")
    with (output / "summary.json").open("x", encoding="utf-8", newline="\n") as f:
        json.dump(summary, f, ensure_ascii=False, sort_keys=True, indent=2)
        f.write("\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if summary["complete_manifest_read"] else 2


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo", type=Path, default=Path.cwd())
    p.add_argument("--ref", default=BASE)
    p.add_argument("--policy-ref", default=POLICY)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    try:
        return scan(args.repo, args.ref, args.policy_ref, args.output)
    except (subprocess.CalledProcessError, OSError, ValueError, IndexError) as exc:
        print("Audit failed:", exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
