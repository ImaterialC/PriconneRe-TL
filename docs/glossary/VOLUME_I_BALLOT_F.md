# Volume I — Ballot F: character names and real-world naming

Status: MAINTAINER APPROVED (9/9 decisions), 2026-12-14.
Baseline: ecc69062ca9e1431f699cbdc4b51326fe12a5153.
Parent policy: PR #70, `7045284068da7aa8f29987cdcafa8eddab2b7904`.
Audit evidence: PR #77, `958e2d1a349a058d6927daef045e610be387c278`; PR #78, `256bbf2e17eb08eb5316a0cbdce3870a1bc8cfb7`.
This is an additive Volume I policy checkpoint, not an implementation authorization or a change to active translations.

## Approved decisions

| Japanese | Canonical English | Scope and guardrail |
|---|---|---|
| 斜 | Nana | Real-world given name; distinct from ナーナ = Naana. |
| 角野斜 | Nana Kadono | Real-world full name; given name first. Do not replace surname-only references with full name. |
| 莉々 | Riri | Real-world given name; same English form as リリ = Riri, identity/source scope still matters. |
| ネフィ | Nephi | Short name; never expand to Nephi Nela when only ネフィ is present. |
| ビカラ | Vikala | Approved spelling; Vikara is a historical typo candidate in verified character contexts. |
| シェフィ | Sheffy | Approved spelling; Shefy is a historical typo candidate in verified character contexts. |
| 遠見空花 | Kuuka Tomi | Explicit approval of full-name order, superseding the earlier tentative interpretation in PR #70; 空花 remains Kuuka. |
| リーザ・ヴェーダ | Liza Veda | Preserve Veda; distinct name form from リーザ・フレイヤ = Liza Freyja. Do not interchange identities, surnames or titles. |
| Real-world names | Given-name-first + macron, verify each identity | Apply standard romanization with macrons where appropriate, except explicit approved spellings. Verify Japanese scope, identity, name reading and full-name order before each correction. |

## Policy precedence and protected cases

- This supplement resolves the named ambiguities in Volume I and Audit 01-E. It does not overwrite the frozen policy revision used by scanner PR #76 or the historical audit reports.
- Prior Ballot A–E decisions remain intact, especially ネラちゃん = Nella-chan (PR #73), despite ネフィ＝ネラ = Nephi Nela.
- The two avatar/real-world forms ナーナ = Naana and 斜 = Nana must remain separate. Do not globally replace Nana with Naana. 角野斜 becomes Nana Kadono only after verifying the full-name occurrence.
- Do not treat historical paths, translator notes, lore, search aliases or nonmapping headings as display-name errors by default. Heading and alias consumer decisions are separate.
- Real-world naming policy is approved, but the 20 policy-derived candidates in Audit 01-E still need individual verification. No blanket approval of generated romanizations.

## Audit handoff

Audit 01-E reported 45 POLICY_PENDING records (20 name-policy examples, 12 real-world Nana records, 2 莉々 records, 4 standalone ネフィ, 6 Vikara, 1 Shefy). This ballot provides policy authority for their review, not automatic readiness. Some records already match the newly approved form; do not propose no-op replacements. Recalculate dispositions, preserve distinct occurrence IDs and deduplicate exact RHS spans. The nine Liza Veda cross-references must be reconciled with their existing Lisa-to-Liza candidates; count one replacement per verified span, not two.

The 44 independently verified Batch A/B candidates from Audit 01-E remain a separate correction authorization gate. Narrative replacements, alias additions, metadata edits, and encoding hygiene remain independently scoped. Keep master untouched; no automatic merge or patch execution.
