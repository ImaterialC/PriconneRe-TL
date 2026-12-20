# M-SKILL-01 · Priconne Re:TL plugin verification for skill popups

**Use this evidence for Slice 1B.** The plugins support a combined skill body even with two visible actions. The skill fixup can forward an LF-stripped string, and its entry guard prevents another forward for nonblank input. XUAT applies standard regexes to the templated original and evaluates the replacement with `Match.Result`. The actual game input and winning lookup remain unobserved.

## What was checked

I read the PE metadata, Harmony attributes, method signatures, branch targets and CIL with .NET `PEReader` and `MetadataReader`. All three files matched the Git blobs at [PriconneRe-TL 4f1d8d28](https://github.com/ImaterialC/PriconneRe-TL/tree/4f1d8d28af8d4ba8d7d55f84dccb7e1e22cdf8f5/src/BepInEx/plugins) byte for byte. I did not load the plugins into a game process. Method tokens and hexadecimal IL offsets below apply to these builds only.

| DLL | Assembly version | SHA-256 |
| --- | --- | --- |
| PriconneTLFixup | 1.7.0.0 | `81935febcf3682ac580504cbf95a96319a1420723c684f626115c1b3b53ff1c6` |
| PriconneSkillTLFixup | 1.3.0.0 | `f4085b010df5edc1ffadbe8ef38a98502eeb0a814e0ef66ab7dce17593ce5195` |
| XUnity.AutoTranslator.Plugin.Core | 5.6.1.0 | `f64f0d2d1708faa2426201d1c7e894f484922ea0ede61d10a88441fb06d7dcb6` |

This supplements the [earlier plugin audit](https://github.com/ImaterialC/PriconneRe-TL/blob/4f1d8d28af8d4ba8d7d55f84dccb7e1e22cdf8f5/src/BepInEx/plugins/README_PLUGINS_RUNTIME.md) and [AutoTranslator manual](https://github.com/ImaterialC/PriconneRe-TL/blob/4f1d8d28af8d4ba8d7d55f84dccb7e1e22cdf8f5/src/BepInEx/plugins/README%20%28AutoTranslator%29.md). For the same hashes, reuse these findings. Recheck changed DLLs or configuration before applying them to another installation.

## Two separate steps can combine two effects

**Storage.** With translation enabled, `SkillTextStorePatch.Prefix` (0x0600009B, 002D–00F1) counts **tuples**, including the exact skill-effect header. That header resets the count to 1. The first two items remain separate. From the third item on, the patch concatenates text into the previous cached item without a separator and removes the extra tuple from the list.

**Display.** `SkillPopupPatch.Postfix` (0x0600009E) walks the children under `ScrollContent/ScrollView/WrapContent`. A valid active title or detail consumes a queued item (007A–0157). A title takes priority, flushes the preceding nonempty buffer and resets it (01AA–0205). Consecutive details append to one buffer for the first detail label (02B4–0334). The final flush is at 037C–0395. Appends remove U+3000. They add no delimiter and preserve LF and CR.

| Illustrative input and active UI | Stored queue | Rebuilt body |
| --- | --- | --- |
| Header H, effect A, effect B. Title then detail. | H, AB | AB |
| A, B without a header. Two consecutive detail children. | A, B | AB on the first detail label |
| A title intervenes between detail runs. | Depends on tuples | The previous body is flushed at the title. |

These are conditional deductions. The postfix writes a combined label. It does not establish the total number of earlier setter calls, lookups or visible labels. [Slice 1A assembly](https://github.com/ImaterialC/Leave-it-to-Mimi/blob/fd42204a1cd050272c248fc359a1a9f073b50d4f/src/mimi/skill/assembly.py) supplies a synthetic header. Only the client can establish the actual tuple sequence and active children for a given popup.

## Correction to the earlier retry description

The earlier audit omitted the **incoming text guard** in `SkillTranslationPatch.Prefix` (0x06000020). The prefix returns void and receives a string by value.

1. At 0000–0008, `String.IsNullOrWhiteSpace(text)` branches to 0009 when true. **Nonblank incoming text returns immediately from the prefix.** This does not cancel XUAT's original method.
2. If the incoming argument is blank, the prefix checks `IsCurrentlySettingText`, reads the component and stops on blank component text (0009–0029).
3. It probes the cache twice at scope −1 with regex disabled. The first probe disables tokens. After the marker, opening bracket and English checks, the second enables tokens and constructs a key with templating and number substitution enabled (002A–0089). Either hit ends the prefix.
4. On a miss it removes only LF, retains CR, passes both job-start flags as false and discards the nested call's return (008A–00B3). There is no test requiring an LF to be present. A nonblank forwarded argument therefore exits the prefix immediately on re-entry.

**Why lookup order still needs evidence.** XUAT's UILabel setter hook (0x060008C6) calls `Hook_TextChanged` (0x060001F0), which passes null text at 003A. The ordinary non-stabilizing branch of 0x060001F9 forwards this to the patched method. The nested call can consequently run before the outer XUAT lookup. The original method (0x06000211, 0000–006B) uses a supplied string or reads the component again on null. Its state may have changed. Treat “initial” and “retry” as candidate text forms, never a guaranteed execution order or two guaranteed lookups.

## What XUAT checks

- **Decoding.** `LoadTranslationsInStream` (0x0600039C, 00A1) calls `TextHelper.ReadTranslationLineAndDecode` (0x060007B6). It handles escaped equals, backslash, LF, CR and Unicode escapes, plus `%3D` and the `//` comment marker. `RegexTranslation` (0x0600032A) handles the prefix and quotes before compiling. Check the one-line round trip and decoded values independently.
- **Whitespace and templates.** The [repository INI](https://github.com/ImaterialC/PriconneRe-TL/blob/4f1d8d28af8d4ba8d7d55f84dccb7e1e22cdf8f5/src/BepInEx/config/AutoTranslatorConfig.ini) enables NGUI and dialogue whitespace handling with `MinDialogueChars=0` and `TemplateAllNumberAway=False`. The manual's `IgnoreWhitespaceInNGUI` setting is absent from the INI and the core binary's ASCII and UTF-16LE strings. `Settings.Configure` (0x06000A5D) reads `EnableNGUI` and `IgnoreWhitespaceInDialogue`. Do not assume a separate NGUI whitespace switch. `UntranslatedTextCache.Create` (0x06000536) enables templating and requests internal trimming for non-spamming components. The constructor (0x0600051E) keeps the templated original separate from trimmed variants.
- **Matching.** In `TextTranslationCache.TryGetTranslation` (0x060003AE), trimmed dictionary lookups do not imply four regex attempts. Both scoped (0DE3–0E18) and global (0F59–0F8E) loops use `TemplatedOriginal_Text`, `Regex.Match`, success, `Match.Result` and configured postprocessing. The plugin checks success alone. Mimi should also require index zero and full length, including a negative trailing-LF case. A successful offline replacement cannot prove which live cache entry won.
- **Priority.** File discovery (0x06000395, 0x060003CB–CC) orders ZIPs first, then descending full path within each class using ordinal case-insensitive comparison. Registration (0x060003A4) skips duplicate original patterns within the same scope. Distinct registered regexes are tried from the end of the list. A filename cannot select the owner. Resolve semantic conflicts globally before export.
- **Output.** `TranslationPreprocessorPatch.Prefix` (0x060000EF) repairs tags, cleans markers and trims the ends. It adds no English section breaks. The separate monster-detail join is outside this unit-skill path. Preserve internal layout in the replacement itself.

## What remains for the pilot

The existing private Slice 1A inventory records TruthVersion `10071810` and DB hash `19d7c6d4…`. All 2,452 ready records have identical initial and retry hashes. Counting exactly two `VISIBLE` occurrences gives **445 popup records, 444 distinct skills and 230 units**. None belongs to the four reference units or Akari. The [earlier 12/12 result](./2026-12-21_M-SKILL-01_Slice1A_Verification.md) proves Python reconstruction only.

**Suggested additional case.** Unit `102101`, main skill `1021002`, has exactly two visible actions (`102100201`, `102100202`), one token each and a unique initial lookup hash in this inventory (`f8e7342aeec3…`). Confirm the client is displaying this variant. Use it alongside the reference and Akari cases.

For the live trace, record the game build, loaded plugin hashes and effective settings. Capture tuple order, header index, LF/CR/U+3000 positions, active title/detail children, label writes, nested versus outer call order, cache hits and the winning rule. Keep raw text private. Publish IDs, counts, hashes and outcomes. If both forms are identical, report that the run cannot distinguish their text. If the client splits the body or changes the key, hold affected cases and revisit assembly before wider use.

The [PR 17 gate](../Reviews/2026-12-21_M-SKILL-01_Slice1A_PR17_Lead_Audit.md#3-next-gate-mandatory-before-coding-slice-1b) remains open. This static review supplies evidence for the [Slice 1B plan](../Plans/2026-12-21_M-SKILL-01_Slice1B_Implementation_Plan.md). It does not approve moving the gate or certify a live run.
