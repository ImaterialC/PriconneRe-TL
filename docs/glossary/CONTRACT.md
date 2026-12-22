# Canonical Glossary v4

Revision 3. See the [Mimi and Misora integration guide](README.md) for the batch lifecycle and ownership boundaries. Start at `manifest.json`. Its nine required domains are characters, nicknames, guilds, locations, terms, variants, units, rules and honorifics. Edit each fact once. A character owns its identity and speech guidance. A speaker is the character attributed to one line. Mentioning a name never establishes who spoke.

## Native contract

- Validate the directory with `tools/glossary/validate_glossary.py`. The catalog checks the physical files. The retained v3 JSON schema checks the in-memory rule view. Never publish that projection as a second glossary.
- Rebuild `tools.glossary.units.resolve(db)` on each DB or glossary refresh. Keep references and explicit exceptions in units. Never maintain seasonal lists. A new variant needs a valid base and suffix, unique matching kana and actor evidence against its reference, and no group ambiguity. An unknown costume keeps the confirmed identity and leaves the display unresolved. Review `unknown_suffixes` once per suffix.
- Use `comment_sources` only for dialogue from the same DB snapshot. These IDs identify alternate comment sets or guildhouse guests and furniture. They provide no card or display name. Review `unresolved_sources` when the script layout changes.
- Use `Assignment(snapshot=...)` from `tools.glossary.worker` per batch. Call `add(line_id, source, unit=...)` or pass a confirmed character ID as `speaker`. For group comments pass the source unit and its actual `comment_target`. Without attribution omit both. Review `gaps` locally. Never infer an individual from a numeric prefix, neighboring dialogue or a display label.
- A group member card must match the group, a unique member label and the reference kana. Two reviewed Little Lyrical target aliases apply only when their exact cards are absent. Alternate comment sources can reuse a unique complete target set. This creates no seasonal ownership. A confirmed speaker can activate a gated protagonist address only when both the exact speaker hint and the documented Japanese address agree. A mention never supplies the speaker. Supply reviewed `confirmed_mentions` per line, never across a dump.
- Send only `payload()` to the worker. Keep original IDs, keys and ledgers locally. Call `finish(line_id, original_key, translated_value)` with the original ID type. Respect holds and review flags. Structured fields require unchanged token counts. Preserve distinct honorific layers and remove a duplicate suffix only at its confirmed occurrence. Use `fix_name` only for a whole literal name field. Record the returned previous spelling on correction. Never apply blanket replacements to prose.
- Qualified crossover names carry independent identities. Bare ambiguous names require context. Regex keys bypass translation. The historical rules below apply where consistent with v4. The v4-reference-1 conformance profile inherits v3-reference-1 except for explicit overrides. Other profiles remain specifications.

## Local checks

Run from the repository root with Python, jsonschema and a read-only game DB. The optional measurement uses tiktoken and the local baseline Git object.

```text
python -m unittest discover -s tools/glossary
python -m unittest discover -s .github/scripts
python tools/glossary/validate_glossary.py --require-schema --require-supported-data-checks --db PATH_TO_DB
python -m tools.glossary.measure_context PATH_TO_DB
```

## Historical v3 contract

Contract revision: **1**. Data schema: **3**. Authority: [owner-approved decisions A–E and cross-lead tracking issue #113](https://github.com/ImaterialC/PriconneRe-TL/issues/113).

This document defines behavior, not a new JSON shape or a shared runtime. MUST, MUST NOT and SHOULD describe requirements for the named capability and profile. The reference implementation remains independently usable; consumers may implement the contract without importing it. Specification of a profile does not certify that an implementation exists or passes conformance. In particular, the safe and Misora profiles below are requirements for future implementations, not features of the frozen reference engine.

## 1. Versioning and supported profiles

| Profile | Meaning |
|---|---|
| v3-reference-1 | Frozen behavior of [PR #106](https://github.com/ImaterialC/PriconneRe-TL/pull/106), merge 9148411362259d188983bf0f9f8f3a8ef168495b; trusted repository data, including legacy limitations. |
| v3-safe-external-1 | Reference behavior except for the explicit external-input, identity, self-reference and session requirements below. A restricted supported subset of schema-valid v3 documents. |
| misora-gloss01-1 | Safe external profile plus the Misora-specific protection and session adapter requirements in section 9. |

Schema version describes data shape; contract revision and profile describe semantics; snapshot digest identifies the actual bytes consumed. These are independent. A change in accepted input, output, status, diagnostic meaning or identity authorization MUST be reviewed as a compatibility change even if schema remains 3. Observable incompatible semantics require a new profile or explicitly versioned revision; spelling/data updates may retain the profile. Unsupported profiles MUST NOT silently fall back. Consumers declare supported profiles and capabilities (display, placeholder, optional voice/term hints, XUnity RHS scanning); they need not implement every capability. No new metadata keys in the closed v3 JSON schema, remote profile negotiation, shared runtime, mandatory CLI, or production glossary vendoring are required.

## 2. Data, identity and display

The [schema](glossary.schema.json) specifies structure; the semantic validator adds reference checks. Neither alone proves identity, trust or full behavioral compatibility. An active canonical entry is its own entity unless it has an explicit entity_id link to a canonical entry. Alias/nickname entries inherit canonical identity attributes; distinct people do not become aliases merely because JP/EN spellings coincide. Missing status means active. Deprecated entries are not eligible for new matching.

Separate spelling (lexical output), referent (person meant by a particular occurrence), and speaker (person producing a line). Unit IDs and glossary IDs are different namespaces. For display, exact unit_overrides take precedence over non_playable_units, then normalized JP base and optional variant composition; normalize fullwidth ampersand to ASCII and trim/collapse whitespace including around ampersands. The reference composer retains first display for a normalized key and errors on unknown base/variant. Safe implementations MUST reject conflicting display values for the same normalized key rather than depend on input order. Equal display values imply no identity equivalence.

Unit override entry_id, variant_entry_id and non-playable display references do not alone establish dialogue identity. Example: Priconne Maho 101001 (entry 1108) and GuP Maho 139301 share a display reference but are distinct people; likewise Priconne Rin 102601 (1130) and Deremas Rin 112501. Variants 5016/5033 are scoped display suffixes, not speakers. Voice exclusions are negative evidence, not positive proof. Seasonal forms may share identity only where relationship and occurrence evidence support it.

For the safe profiles, speaker and referent resolution MUST be independent and evidence-based. Chapter/file association and roster are hints, not proof of every speaker or referent. Narration, blank or ambiguous labels and unmapped NPCs do not grant identity. A known NPC may resolve with sufficient evidence. A verified speaker does not establish the referent of every name mentioned. On uncertainty, preserve unknown/ambiguous; no identity-dependent token, voice or waiver may be inferred. A non-authoritative spelling-only hint is permitted when spelling agrees and does not imply identity. Unrelated unambiguous auto matches remain eligible. A consumer unable to establish occurrence authority MUST withhold gated masking on that occurrence; it must not pass an unqualified chapter roster as proof. Conservative whole-line abstention on affected gated surfaces is acceptable when the adapter cannot supply span-level authority. No universal source filename grammar is assumed.

## 3. Placeholder generation

The wire format is an exact, case-sensitive ASCII literal prefix and tag: [[G_TAG_ID]] or [[G_TAG_ID:slot]], with decimal entry ID padded to at least four digits, and lowercase slot names. The pinned parser uses the following Python regex (Unicode decimal digits for recognition; generated IDs use ASCII digits):

~~~regex
\[\[G_(F|M|PL|IT|U)_(\d{4,})(?::([a-z0-9_]+))?\]\]
~~~

Tags: canonical plural -> PL; otherwise pronoun she -> F, he -> M, it -> IT, other/missing -> U. Use canonical attributes even for surface aliases. A surface_role=alias with identical EN to its canonical entry emits the canonical ID; distinct-EN aliases and nicknames emit their own ID. Preserve source_entry_id and entity_id independently. Exact token identity, not a parsed numeric ID alone, determines ledger membership.

Reference algorithm (source anchors at end):

1. Reject raw source containing case-insensitive literal [[G_. Reject unknown invocation context. Valid contexts are all, dialogue, ui, unit_name, profile. Missing entry contexts means all; an explicit contexts list permits its listed contexts or all. Invocation all is not a wildcard for entries with narrower contexts.
2. Consider active character/nickname JP and aliases_jp for mode auto or context_gated; missing mode means prompt_only. Context-gated requires the canonical entity ID in the caller's active set. Safe profiles additionally require the occurrence authority in section 2. Scoped variants are display-only for this placeholder algorithm. Prompt-only character/nickname/guild/term entries are unmasked guidance candidates.
3. Match literal surfaces on raw text. Skip overlapping protected spans and jp_exclude intervals. The exclusion shadow removes literal backslash-n, CRLF, CR and LF while mapping shadow positions to raw positions. It is for exclusion detection only, not cross-newline name matching or output rewriting.
4. Default boundary for pure katakana surfaces (reference PURE_KATAKANA_RE) is katakana_word, otherwise none; explicit boundary_override wins. A preceding katakana character blocks a match. A following katakana character blocks it except a permitted trailing elongation run at a valid boundary. Preserve the elongation outside the token. Use the pinned fixed expressions for the exact character classes and stutter/elongation rules.
5. Rank by longest JP match, then nickname before other category at equal length, then earliest start. Select nonoverlapping winners and order them by source offset. Reference ties at all keys are stable-input-order ties, not order-independent identity resolution. Safe profiles MUST reject at load any potentially simultaneous conflicting equal-priority candidates (including auto/gated or gated/gated with overlapping contexts); different source IDs or policy/ledger attributes are conflicts even if EN agrees. If a conflict nevertheless appears at runtime, withhold masking on the ambiguous span and diagnose it; do not select a lower ID or mask a shorter overlapping name as a fallback. Ordinary unambiguous nickname/compound precedence remains.
6. Apply stutter exclusion to winners, not losing subspans. Reference uses targeted katakana stutter and targeted き、騎士-like rules; do not generalize to arbitrary Japanese repetitions. Winning stutters remain unmasked and contribute stutter records and active unmasked terms.
7. A character singular surface permits an honorific slot by default (entry allow_honorific_slot overrides). Consume the longest matching suffix before the next accepted span if not protected, elongated or lexeme-excluded; leave other text intact. Slot IDs and exact EN suffixes: san/-san, kun/-kun, chan/-chan, sama/-sama, senpai/-senpai, sensei/-sensei, dono/-dono, han/-han, tan/-tan, cchi/-cchi. JP spellings and suffix_lexeme_excludes are in canonical data. No insertion absent source. Preserve layered distinct honorifics and expressive elongation.
8. Emit masked text and ordered occurrence ledger: token, tag, token_id, entity_id, source_entry_id, en, slot, slot_en, matched_jp (including consumed suffix). Select active unmasked terms per literal context/boundary/exclusion/protection matches; deduplicate by entry ID. Stutter skips include source snippet and surface. Guidance is bounded and not identity authority.

Reference protected spans are the fixed PROTECTED_SPAN_RE in the pinned engine: supported angle/NGUI tags, color/gradient/reset, ruby annotation and closing tags (not entire base), size/url/style tags, brace placeholders, %s/%d/%3D, literal backslash-n and CRLF/CR/LF. In regex-line mode additionally protect the reference parenthesized/bracketed/backslash-escaped spans; no general regex parser is implied. Outside accepted spans preserve input. Exact reference expressions, rather than general Japanese heuristics or a generic markup parser, define reference compatibility.

## 4. Verification and restoration

Use the original ledger and context. Count exact token strings, not just IDs or referents. Inspect a copy with literal backslash-n, CRLF, CR and LF each replaced by one space. Never rewrite stored output using this normalization.

First recognize bracketed placeholder candidates; reject unknown IDs, malformed syntax, mutated tag/slot, or valid-looking tokens not in the ledger. Remove recognized token syntax from the inspection copy for residual leak scanning. Unclosed and bracket-stripped leaks are hard errors. Do not repair token syntax by case folding, width folding or deleting wraps.

Occurrence gate, before guardrail/avoid escalation:

| Condition | Reference | Safe external (differences only) |
|---|---|---|
| Equal counts | pass | same |
| Known token count increases | soft_flag | same |
| Count reduces from >=2 but >=1 survives | pass, including structured contexts | same |
| Complete drop in ui/unit_name/profile | hard_reject | same |
| Complete drop, resolved speaker equals entity, first_person explicit | pass | same |
| Same, self_ref_style absent | pass (legacy first_person default) | soft_flag |
| Same, third_person_name | soft_flag | same |
| Same, mixed | pass if any reference first-person English word occurs, else soft_flag | same |
| Complete drop, speaker is verified member of group entity | pass (after self-reference branch) | same |
| Other complete dialogue-style drop | soft_flag | same |

Invocation all follows dialogue-style occurrence logic. Unknown/ambiguous speakers cannot authorize identity waivers. The mixed lexical check is the pinned case-insensitive Unicode word-boundary FIRST_PERSON_EN_RE (I, me, my, mine, myself, we, us, our, ours, ourselves and listed contractions). It does not establish attribution. Legacy first_person and member waivers do not require a pronoun; repeat reduction does not prove equivalent meaning. Distinguish inherited and explicit waiver/review reasons; exact diagnostic prose is not normative.

After structural checks, restore in output order from ledger EN and slot_en; valid ledger entries carry the consumed suffix snapshot. Reference has a slot-map fallback if slot_en is absent; safe sessions MUST capture the actual suffix and not depend on a reloaded map. Reference duplicate suffix dedup is global case-insensitive replacement of escaped name+suffix followed by repetitions of that suffix with optional whitespace. It may affect another occurrence; retain legacy behavior initially. Do not strip distinct layered suffixes. Check restored text for residual leaks.

A known triple-bracket token can restore to an ordinary bracketed name in reference and still pass XU003; this is not an assertion that bracket adjacency is always intentional. Misora-specific handling is in section 9. No global bracket stripping or new leak grammar is implied.

Final result: hard_reject => no restored output; soft_flag => reviewable restored candidate; pass => no hard/soft integrity finding (advisory warnings may remain). Pass is not semantic correctness, completeness, word order or speaker attribution certification.

## 5. Guardrails and avoid rules

Apply forbidden RHS and avoid checks to a normalized inspection copy of restored text (same wrap normalization as section 4); return unnormalized restored text apart from specified restoration/dedup.

The current approved external forbidden rule is TL_NOTE_LEAK, exact pattern:

~~~regex
\bTL\s*Note\s*:
~~~

Use Python Unicode word/space semantics with re.IGNORECASE, literal ASCII colon. TLNote: and TL followed by NBSP then Note: match; éTL Note: and _TL Note: do not; TL Note： does not. Do not substitute ASCII-only semantics, generic case folding or NFKC. A match hard-rejects. The trusted reference compiles the supplied patterns; that is not a safe external-file interpreter.

Avoid terms are literal and escaped. Exact reference boundaries:

~~~regex
(?<![A-Za-z0-9'\u2019])LITERAL(?![A-Za-z0-9])
~~~

Use Python re.IGNORECASE unless this same pattern matches the entry's EN or plural_en, then case-sensitive. The left apostrophe restriction is intentionally asymmetric. Audit dropped/reduced ledger token source_entry_id and token_id, active unmasked term IDs and their token IDs, and context-allowed matching stutter surface entries and their token IDs. Do not audit a ledger-only clean 1:1 restore merely because its name has avoid terms; known duplication alone does not activate dropped-token avoid auditing. A term may still be audited via another active reason. Missing enforce defaults advisory. error -> hard_reject; warning -> soft_flag plus avoid warning; advisory -> avoid warning only; none -> skip. Guardrails apply regardless of token counts.

### Fixed XU003 leak scanner

Use this exact pattern with default Python Unicode semantics and no global IGNORECASE or ASCII flags:

~~~regex
\[\[[Gg]_[^\]]*\]\]|\[\[[Gg]_|(?<![A-Za-z0-9_])[Gg]_[A-Za-z]+_\d{4,}(?::[A-Za-z0-9_]+)?(?![A-Za-z0-9_])
~~~

Explicit ASCII letter/boundary classes, Unicode decimal digits. Detect bracketed or unclosed prefix and standalone bare remnants including unknown tags; ASCII-word-embedded bare tokens and bare IDs shorter than four digits do not match. G_F_９００１ matches, G_K_9001 does not. The XUnity validator scans raw mapping RHS after first unescaped ASCII equals, excluding comments/headings, with baseline-aware new-finding logic. It does not scan all arbitrary file content. Verification scans normalized inspection text and raw restored output in the reference sequence; raw mapping scanner and verifier need not classify identical raw strings alike (e.g. bare token immediately after literal backslash-n). Consumer save routes may apply the same fixed scanner to their own explicitly declared text scope; they do not change upstream XU003 grammar.

## 6. Safe external data acceptance

Safe profiles MUST validate the complete supported shape and semantic references before indexing, reject malformed types (including boolean-as-integer), duplicate object keys, unsupported schema/profile/features and conflicting candidates. Reject invalid, corrupt or unsupported data without partial activation or silent downgrade. Declare finite bounds for file bytes, entries, strings, surfaces, aliases, suffixes, per-input length, ledger and total work. Reject oversized work rather than silently truncate matching candidates. Actual numeric bounds are consumer implementation policy and must be documented/tested there.

The required forbidden rule set is exactly one TL_NOTE_LEAK with the exact pattern above. Reject missing, duplicate, unknown or modified rules; bind rule ID to fixed local code. Compare meta.placeholder template, slotted_template, tags, regex and leak_regex with supported fixed definitions; do not compile external expressions. Treat rule reason as bounded display data. Fixed expressions and escaped literal matching are allowed; arbitrary external regex execution is not. A new rule requires an explicit supported-profile decision. Do not advertise acceptance of every structurally valid v3 file.

The upstream repository CI uses the opt-in `--require-supported-data-checks` option of its existing validator: fixed declarations, candidate and display conflicts, strict JSON parsing and mandatory structural validation. The trusted-base job uses the base-owned option once available. These are repository data checks, not a complete bounded external loader or proof of consumer runtime conformance. The default trusted CLI remains available; no consumer must invoke this tool.

Voice/protected-context/hint prose is not executable policy. It remains untrusted prompt content even after structural validation; require trusted source choice and positive identity evidence for voice hints, bound and delimit data, omit voice when trust or identity is unknown. Delimiting is not proof of prompt-injection immunity. No glossary string grants tool or higher-level instruction authority.

## 7. Immutable sessions

An export/restore session MUST bind data digest, contract revision, profile, immutable validated data/engine, original source/context and speaker/referent evidence, masked result, occurrence ledger, active unmasked terms, stutter results and session identity. Use privately owned immutable state (or a deep-owned copy with no mutation); keeping a reference to a mutable engine is insufficient. The frozen reference ledger captures spelling/slots but verification reads live style, members, avoid and rules from its engine. Consumers MUST preserve the original policy too.

A reload creates a new snapshot. Verify old responses with their original snapshot or explicitly invalidate and require re-export; never reinterpret old tokens using new data/policy. Validate session/source identity even for responses with no remaining tokens. Session/source changes must not silently grant new waivers. Consumer-specific addresses, hashes, nonce, clipboard, undo and save state belong downstream, not in canonical JSON.

## 8. Stable IDs and evolution

Published IDs remain reserved; spelling corrections need not change identity. Do not reuse a deprecated ID for another entity. Deprecate by tombstone; a successor is optional, but an explicit replaced_by chain must be acyclic, reference existing IDs and end at an active entry. Active aliases/members/voice/unit references cannot point to deprecated identities. Never auto-follow replacement in an old ledger. Require appropriate identity/category relationship before treating replacement as equivalent. Preserve current data/schema; no new collab IDs, v4 or bulk style backfill is mandated.

The pinned frozen reference validator does not enforce all of these requirements. Later upstream validator revisions add replacement graph and reference checks, including voice reciprocity, with opt-in normalized display and candidate conflict checks. The reference engine and composer remain unchanged.

The repository-only [history checker](../../tools/glossary/validate_glossary_history.py) compares exact base and candidate snapshots. Removal of any published ID or reactivation of a deprecated ID fails. Deprecation and identity-sensitive field changes are reported for human review; they do not by themselves establish a new identity or prove continuity. The checker does not replace schema, snapshot-semantic or identity review. [CI](../../.github/workflows/glossary-validation.yml) runs the PR-head checker and the checker from the trusted base once present there; the initial bootstrap PR explicitly reports that the trusted checker is not yet available. No consumer runtime or mandatory consumer CLI is introduced. Single-file uniqueness and base-to-candidate comparison cannot prove pre-baseline history or detect every semantic reuse. Do not claim pre-baseline historical proof.

## 9. Misora adapter and other consumers

misora-gloss01-1 inherits the safe profile. Full valid ruby annotation+base pairs, including empty annotation and multiline content, are protected as a whole, unlike the reference annotation-only rule. Bracket-adjacent masking is conservatively skipped under the approved Misora design; unexplained output adjacency requires source-aware review, not global stripping or a changed XU003 pattern. Exact downstream span/address/apply details and tests belong to Misora Lead; do not claim exact reference parity or implemented behavior. Misora's optional default-OFF plugin, CSIF, save/sync, session transactions and UI stay downstream under [Issue #49](https://github.com/ImaterialC/Misora-Editor/issues/49). OFF/unconfigured operation must remain dormant as specified by that project.

[Leave-it-to-Mimi coordination #5](https://github.com/ImaterialC/Leave-it-to-Mimi/issues/5) governs future adapter planning. Its current v2-only loader is not v3-compatible. No forced placeholder capability, data migration or filename-stem redesign.

## 10. Conformance and release evidence

GCV3-03 publishes independently authored [synthetic fixtures](conformance_vectors.json) and an [executable reference test adapter](../../tools/glossary/test_conformance.py), with explicit expected profile outcomes, fixture provenance and contract revision. The initial adapter executes only v3-reference-1; separate safe, Misora and lifecycle expectations are specification-only until their independent adapters execute them. The manifest is a foundation, not exhaustive corpus coverage. No production glossary vendoring; small pinned synthetic test-only fixtures may be copied into independent consumers. Tests run offline without LLM/DB/network for synthetic cases. Cover tags/slots, aliases, overlaps, modes, ambiguity, stutter, boundaries, exclusions, elongation, protected spans, newline shadow, ledgers, occurrence statuses, avoid tiers, exact XU003 semantics, snapshot drift, and intentional profile divergence. Isolate unsupported negative fixtures. Test expected diagnostics by category rather than prose. A runner MUST report unsupported profiles/cases honestly; executing legacy vectors cannot certify safe or Misora profiles. CI must include contract/vector changes and preserve trusted-base validation. No test pass is asserted by this document.

## Pinned reference anchors

The owner-approved baseline [1fbdd876](https://github.com/ImaterialC/PriconneRe-TL/commit/1fbdd87638b8bf0df043e9c5b7b8cc415a020b75) has identical audited data, schema, tooling and tests to the freeze merge. See [reference engine](https://github.com/ImaterialC/PriconneRe-TL/blob/1fbdd87638b8bf0df043e9c5b7b8cc415a020b75/tools/glossary/glossary_placeholder.py), [semantic validator](https://github.com/ImaterialC/PriconneRe-TL/blob/1fbdd87638b8bf0df043e9c5b7b8cc415a020b75/tools/glossary/validate_glossary.py), [composer](https://github.com/ImaterialC/PriconneRe-TL/blob/1fbdd87638b8bf0df043e9c5b7b8cc415a020b75/tools/glossary/unit_name_composer.py), [XUnity scanner](https://github.com/ImaterialC/PriconneRe-TL/blob/1fbdd87638b8bf0df043e9c5b7b8cc415a020b75/.github/scripts/validate_xunity.py) and [tracking record](https://github.com/ImaterialC/PriconneRe-TL/issues/113). Existing tests and historical CI are evidence for their exact revisions, not fresh conformance certification.
