# Audit 01-C — Deterministic character-name scanner

Standalone, Python 3.9+ standard library and local Git only. No external dependencies, CI, API, source replacement or asset edits. Baseline: master ecc69062ca9e1431f699cbdc4b51326fe12a5153; policy: PR #70 commit 7045284068da7aa8f29987cdcafa8eddab2b7904. Prior partial checkpoints #74 and #75. This is a candidate detector, not a semantic translation verifier.

## Run locally (PowerShell)

From an existing full clone of ImaterialC/PriconneRe-TL, fetch the scanner PR branch and the policy branch. The branch need not be merged. Use a separate worktree or a clean checkout for the scanner; the scan itself reads Git blobs from the pinned revision, not working-tree contents.

```powershell
git fetch origin tools/audit-character-names-readonly docs/glossary-character-names
git worktree add --detach ..\priconne-audit-tool origin/tools/audit-character-names-readonly
py -3 -B ..\priconne-audit-tool\tools\audit\test_scan_character_names.py
py -3 -B ..\priconne-audit-tool\tools\audit\scan_character_names.py --repo . --output ..\priconne-audit-01c-report
```

The output directory must not already exist and must be outside the scanned repository. The two pinned commits must be available locally; use a full, non-shallow clone. The scanner never invokes Git fetch or writes translation data. For a different baseline, explicitly pass --ref; a changed policy may require updating the detector vocabulary. Python -B prevents bytecode cache creation.

## Outputs

- manifest.jsonl: one record per selected Git blob, path, object ID, byte hash, status and record counts or failure. Includes all 1,829 baseline Text .txt paths plus separate alias metadata (if present).
- findings.jsonl: path, physical line, kind, original JP and EN, observed and expected spelling, half-open RHS character offsets where a span is known, matched JP forms and unverified alias flag. Offsets are Unicode code-point indices, not byte offsets. Review entries, not replacement instructions.
- summary.json: pinned revision and policy hash, coverage, counts by finding kind, selected variant counts, and completeness flags. Exit 0 means all manifest blobs were read, not that all translations are correct. Exit 2 signals failure/incomplete coverage.

## Review classes

exact_key_candidate and context_review are counted variant candidates, never automatic fixes. exact_key_unrecognized_review finds unknown EN on an exact JP key. realworld_policy_review is a separate, limited queue of previously identified policy-derived examples. short_name_lead_review, heading_review and alias_* are separate metadata or spelling leads. protected_game_term_review and protected_translator_note_review are explicit exclusion candidates needing review, not silent deletions. Generic knight terms, nickname ballots and honorific audit are outside this slice.

The parser uses first unescaped equals and ignores leading r:/sr: regex entries and // or # comments. Literal escaped newline/tab are masked for English token matching without shifting offsets. It is not a full XUnity parser: unknown comments/notes, JP substring collisions, multiple speakers, escaped syntax, inflections, and names absent from EN can defeat it. A complete read of all files is not an exhaustive semantic audit. Full-name order and macrons are checked only for the listed policy-derived examples; stable DB IDs are not inferred. Preserve Nella-chan, unrelated game-clear words and lore R'lyeh. Alias ordering semantics remain unverified. No replacement command exists.

## Checkpoint boundary

Full-corpus execution must occur in a local clone: remote access from the assistant's execution environment failed at DNS. Test results and any actual full-run report are separate evidence. Review the report, validate candidate spans against context and approve correction PRs independently. Do not commit raw reports containing local paths or unrelated information without review. No auto-merge.

## Executed validation (2026-12-14)

Local Python unittest run with a temporary Git fixture: 7 tests passed, zero failures. The tested script and test file have exact Git blob hashes matching the branch: scan_character_names.py e735d522804c7a4b16862b6da5954a3ee70e1bf6 and test_scan_character_names.py 04d356f4a9649406fda4c4ced5e37c9545f119d1. Tests cover policy loading, exact/unrecognized keys, ordinary game terms, translator notes, Nella-chan and lore protection, repeated names and RHS offsets, escaped equals, regex/comment skipping, metadata classes, and a commit-pinned scan with a dirty worktree plus invalid UTF-8. The integration test confirms no worktree modification, explicit failed-file coverage, and rejection of in-repository or preexisting output destinations.

Full real-corpus execution has NOT occurred; git ls-remote failed with Could not resolve host: github.com in the assistant environment. Existing 01-A/B coverage remains 35/1829 Text files and 231 retained heuristic candidates. Do not report 100% coverage based on this fixture. The report from a local full-clone run is the next checkpoint. The implementation performs a local git cat-file call per selected blob, not a network request; no timing claim has been validated for Windows.
