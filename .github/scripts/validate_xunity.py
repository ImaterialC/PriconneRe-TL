#!/usr/bin/env python3
"""Conservative, baseline-aware validation for XUnity translation text files.

The corpus intentionally contains headings, blank lines, escaped newlines, and
legacy content that is not a key/value record. This validator checks only
UTF-8 integrity and unescaped ASCII '=' characters after the first delimiter.
It does not rewrite files or attempt to enforce a stricter grammar.
"""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
import subprocess
import sys

TRANSLATION_ROOT = "src/BepInEx/Translation/en/Text"


@dataclass(frozen=True)
class Finding:
    code: str
    path: str
    line: int
    detail: str
    fingerprint: tuple[str, ...]


@dataclass(frozen=True)
class ChangedFile:
    base_path: str
    head_path: str
    status: str


def _is_escaped(text: str, index: int) -> bool:
    """Return whether text[index] is preceded by an odd run of backslashes."""
    backslashes = 0
    cursor = index - 1
    while cursor >= 0 and text[cursor] == "\\":
        backslashes += 1
        cursor -= 1
    return backslashes % 2 == 1


def _unescaped_equals(text: str) -> list[int]:
    return [
        index
        for index, character in enumerate(text)
        if character == "=" and not _is_escaped(text, index)
    ]


def scan_bytes(path: str, data: bytes) -> list[Finding]:
    """Find encoding and RHS delimiter-hygiene issues without changing bytes."""
    findings: list[Finding] = []

    # Decode incrementally so one historical bad byte does not hide later ones.
    cursor = 0
    while cursor < len(data):
        try:
            data[cursor:].decode("utf-8", errors="strict")
            break
        except UnicodeDecodeError as error:
            start = cursor + error.start
            end = cursor + max(error.end, error.start + 1)
            invalid = data[start:end]
            line = data.count(b"\n", 0, start) + 1
            hex_bytes = invalid.hex()
            findings.append(
                Finding(
                    code="XU001",
                    path=path,
                    line=line,
                    detail=f"invalid UTF-8 byte sequence {hex_bytes}",
                    fingerprint=("XU001", hex_bytes),
                )
            )
            cursor = end

    # A no-delimiter line may be a title, heading, or section label. It is
    # intentionally accepted. Replacement decoding preserves ASCII syntax
    # characters on a line that also contains a separately reported bad byte.
    for line_number, raw_line in enumerate(data.split(b"\n"), start=1):
        if raw_line.endswith(b"\r"):
            raw_line = raw_line[:-1]
        line = raw_line.decode("utf-8", errors="replace")

        stripped = line.lstrip()
        if not stripped or stripped.startswith(("#", "//")):
            continue

        delimiters = _unescaped_equals(line)
        if len(delimiters) < 2:
            continue

        key = line[: delimiters[0]]
        for delimiter in delimiters[1:]:
            # Include the source key and stable suffix in the fingerprint.
            # This keeps a pre-existing finding historical when only the
            # translation text before the malformed delimiter is edited.
            suffix = line[delimiter + 1 :].strip()
            findings.append(
                Finding(
                    code="XU002",
                    path=path,
                    line=line_number,
                    detail="unescaped '=' inside the translation value; use '\\=' for a literal equals sign",
                    fingerprint=("XU002", key, suffix),
                )
            )

    return findings


def compare_findings(
    baseline: list[Finding], candidate: list[Finding]
) -> tuple[list[Finding], list[Finding], list[Finding]]:
    """Return (new, retained_historical, resolved_baseline) findings."""
    available = Counter(finding.fingerprint for finding in baseline)
    new: list[Finding] = []
    retained: list[Finding] = []

    for finding in candidate:
        if available[finding.fingerprint] > 0:
            available[finding.fingerprint] -= 1
            retained.append(finding)
        else:
            new.append(finding)

    resolved_count = sum(available.values())
    resolved: list[Finding] = []
    if resolved_count:
        remaining = available.copy()
        for finding in baseline:
            if remaining[finding.fingerprint] > 0:
                resolved.append(finding)
                remaining[finding.fingerprint] -= 1

    return new, retained, resolved


def _git(repo: Path, *arguments: str, allow_failure: bool = False) -> bytes:
    process = subprocess.run(
        ["git", "-C", str(repo), *arguments],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if process.returncode and not allow_failure:
        message = process.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(message or f"git command failed: {' '.join(arguments)}")
    return process.stdout if process.returncode == 0 else b""


def _resolve_commit(repo: Path, reference: str) -> str:
    resolved = _git(
        repo,
        "rev-parse",
        "--verify",
        "--end-of-options",
        f"{reference}^{{commit}}",
    ).decode("ascii", errors="strict").strip()
    if not resolved:
        raise RuntimeError(f"could not resolve commit reference: {reference}")
    return resolved


def _is_translation_file(path: str) -> bool:
    prefix = TRANSLATION_ROOT + "/"
    return path.startswith(prefix) and path.endswith(".txt")


def changed_translation_files(
    repo: Path, base_sha: str, head_sha: str
) -> list[ChangedFile]:
    raw = _git(
        repo,
        "diff",
        "--name-status",
        "-z",
        "-M",
        "--diff-filter=ACMR",
        f"{base_sha}...{head_sha}",
        "--",
        TRANSLATION_ROOT,
    )
    fields = raw.split(b"\0")
    changed: list[ChangedFile] = []
    index = 0

    while index < len(fields) and fields[index]:
        status = fields[index].decode("ascii", errors="strict")
        index += 1

        if status.startswith(("R", "C")):
            old_path = fields[index].decode("utf-8", errors="surrogateescape")
            new_path = fields[index + 1].decode("utf-8", errors="surrogateescape")
            index += 2
            base_path = old_path
            head_path = new_path
        else:
            path = fields[index].decode("utf-8", errors="surrogateescape")
            index += 1
            base_path = path
            head_path = path

        if _is_translation_file(head_path):
            changed.append(
                ChangedFile(
                    base_path=base_path,
                    head_path=head_path,
                    status=status,
                )
            )

    return changed


def _read_blob(repo: Path, commit: str, path: str) -> bytes:
    return _git(repo, "show", f"{commit}:{path}", allow_failure=True)


def validate(repo: Path, base_ref: str, head_ref: str) -> int:
    repo = repo.resolve()
    base_sha = _resolve_commit(repo, base_ref)
    head_sha = _resolve_commit(repo, head_ref)
    merge_base_sha = _git(repo, "merge-base", base_sha, head_sha).decode("ascii", errors="strict").strip()
    if not merge_base_sha:
        raise RuntimeError("base and head have no common Git ancestor")
    changed = changed_translation_files(repo, merge_base_sha, head_sha)

    print("XUnity translation validation")
    print(f"Base: {base_ref} ({base_sha[:12]})")
    print(f"Comparison baseline (merge-base): {merge_base_sha[:12]}")
    print(f"Head: {head_ref} ({head_sha[:12]})")
    print(f"Changed translation text files: {len(changed)}")

    new_total = 0
    historical_total = 0
    resolved_total = 0

    for changed_file in changed:
        baseline_bytes = _read_blob(repo, merge_base_sha, changed_file.base_path)
        candidate_bytes = _read_blob(repo, head_sha, changed_file.head_path)
        baseline = scan_bytes(changed_file.base_path, baseline_bytes)
        candidate = scan_bytes(changed_file.head_path, candidate_bytes)
        new, retained, resolved = compare_findings(baseline, candidate)

        historical_total += len(retained)
        resolved_total += len(resolved)
        new_total += len(new)

        for finding in retained:
            print(
                f"  baseline-only (non-blocking): "
                f"{finding.path}:{finding.line}: {finding.code}: {finding.detail}"
            )
        for finding in resolved:
            print(
                f"  resolved: {finding.path}:{finding.line}: "
                f"{finding.code}: {finding.detail}"
            )
        for finding in new:
            print(
                f"  NEW: {finding.path}:{finding.line}: "
                f"{finding.code}: {finding.detail}"
            )

    print(
        f"Summary: checked={len(changed)}, "
        f"historical={historical_total}, resolved={resolved_total}, "
        f"new={new_total}"
    )
    if new_total:
        print("FAIL: newly introduced XUnity translation findings detected.")
        return 1

    print("PASS: no newly introduced XUnity translation findings.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-dir", type=Path, default=Path.cwd())
    parser.add_argument("--base-ref", required=True, help="Base branch, tag, or commit SHA")
    parser.add_argument("--head-ref", required=True, help="Head branch, tag, or commit SHA")
    arguments = parser.parse_args(argv)

    try:
        return validate(arguments.repo_dir, arguments.base_ref, arguments.head_ref)
    except (OSError, RuntimeError, UnicodeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
