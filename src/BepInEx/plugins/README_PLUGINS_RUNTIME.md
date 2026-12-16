# BepInEx Translation Fixup Plugins — Verified Runtime Behavior

This reference documents the exact IL-verified runtime behavior of `PriconneTLFixup.dll` and `PriconneSkillTLFixup.dll` shipped in this folder alongside Kevga `XUnity.AutoTranslator` (`5.6.1.0`), so maintainers, translators, and AI tools do not have to guess or re-disassemble the plugins.

- **Verified against:** `ImaterialC/PriconneRe-TL` (`master` @ `26676184eadaf5b64bf2014bc892a49a4bf9de56`)
- **Method:** Static PE/CLI metadata and CIL bytecode disassembly (2026-12-16). Anything requiring `Assembly-CSharp` inspection or live runtime capture is explicitly marked **UNVERIFIED**.

---

## 1. Binary Inventory

| File | Version / TFM | Size | Notes / SHA-256 |
| :--- | :--- | ---: | :--- |
| `PriconneTLFixup.dll` | `1.7.0.0` / `.NET 6` | 110,592 B | SHA-256: `81935febcf3682ac580504cbf95a96319a1420723c684f626115c1b3b53ff1c6` |
| `PriconneSkillTLFixup.dll` | `1.3.0.0` / `net6.0` | 13,312 B | Plugin GUID: `com.github.olegase.priconneskilltlfixup`; targets `XUnity.AutoTranslator.Plugin.Core` `5.6.1.0` |

*(Other plugins in this directory — `AlphaSwap.dll`, `PrincessRedirector.dll`, `AssetsTools.NET.dll` — were not part of this IL audit.)*

---

## 2. How Unit Skill Detail Text Flows Through Both Plugins

Unit skill detail regex rules in `Text/Character/*.txt` (e.g., concatenated multi-action `r:"^...$"` patterns with `\n` in the English replacement) exist because the two plugins transform text in chain:

1. **`PriconneTLFixup.dll` — `SkillTextStorePatch.Prefix` (`Elements.PartsUnitSkillDetailTextController.Initialize`):**
   - Intercepts the mutable `List<ValueTuple<ePlateType, string>> _detailTextList` when `Util.IsTranslationEnabled()` is true.
   - Walks the list with `counter = 0`, `groupFlag = 0`, resetting `counter = 1` and setting `groupFlag = 1` whenever `tuple.Item2 == "スキル効果"` (exact equality).
   - Keeps items `1` and `2` of each run separate in `StoredOriginalTexts` and `_detailTextList`.
   - For item `3+` in a run, concatenates `tuple.Item2` onto the previous cached item's `Text` with `String.Concat` (**no delimiter**) and removes the tuple from `_detailTextList`.
   - Performs **no** `\n`, `\r`, space, or bracket stripping.

2. **`PriconneTLFixup.dll` — `SkillPopupPatch.Postfix` (`Elements.PartsDialogUnitSkillDetail.display`):**
   - Reconstructs `DetailLabel` text under `ScrollContent/ScrollView/WrapContent` from `StoredOriginalTexts` using a `StringBuilder` with **no delimiter**.
   - Strips every fullwidth ideographic space `　` (`U+3000`) via `Replace("　", "")` before appending and on flush to `UILabel.set_text`.
   - Adjusts popup `UILabel` layout (`overflowMethod = 3`, `UIWidget.pivot = 1`, `fontSize = 17`, positions, scroll view/scrollbar enabled). Does **not** insert `\n` or strip LF/CR.

3. **`PriconneSkillTLFixup.dll` — `SkillTranslationPatch.Prefix` (`AutoTranslationPlugin.TranslateOrQueueWebJobImmediate`):**
   - Reads `text = ComponentExtensions.GetText(ui, info)`.
   - Exits early if whitespace/empty, `info.IsCurrentlySettingText`, already cached in XUAT, contains `※` (`U+203B`) or ASCII `[` (`U+005B`), or passes `IsEnglish(text)` (ASCII `A-Z`, `a-z`, `0-9`, and `" .,!?:'\n"`).
   - Strips LF only via literal `text.Replace("\n", "")` (`U+000A` -> `""`, not regex), then invokes `TranslateOrQueueWebJobImmediate` with that stripped string (`allowStartTranslationImmediate=false`, `allowStartTranslationLater=false`) and discards the return value.
   - **Caveat (UNVERIFIED):** Because this Harmony `Prefix` is `void` with by-value `string text` (not `ref`) and calls the patched method without an explicit re-entry guard in IL, exact Harmony/IL2CPP re-entry behavior requires a live runtime trace.

4. **`PriconneTLFixup.dll` — `TranslationPreprocessorPatch.Prefix` (`AutoTranslationPlugin.SetText`):**
   - Runs before XUAT sets translated text (`ref string text`, `string originalText`).
   - Repairs broken bracket/parenthesis color codes (`[\[\(]([0-9A-Fa-fsS]{6,10})[\]\)]`, `[\[\(]([0-9A-Fa-f,sS\s]{13,20})[\]\)]`, Levenshtein distance 3/5), normalizes `"[- ]"` / `"[--]"` -> `"[-]"`, removes `"⁇"` (`U+2047`) and `"unk>"`, and runs `text.Trim()`.
   - Does **not** strip internal `\n` or insert line breaks into English output. All `\n` line breaks shown in translated skill descriptions come directly from XUAT `.txt` translations.

---

## 3. Complete Harmony Patch Map (Verified IL)

### `PriconneTLFixup.dll` (`1.7.0.0`, no transpilers)
- `SkillTextStorePatch.Prefix` -> `Elements.PartsUnitSkillDetailTextController.Initialize`: Concatenates 3rd+ items per `"スキル効果"` run with no delimiter.
- `SkillPopupPatch.Postfix` -> `Elements.PartsDialogUnitSkillDetail.display`: Rebuilds skill popup `DetailLabel`, strips `U+3000` (`　`), adjusts `UILabel` overflow/pivot/fontSize.
- `SkillBubblePatch.Prefix` -> `Elements.LifeGaugeController.IndicateSkillName`: Battle skill-name bubble only (`Length * 14 + 48`; truncates > 43 chars to `40 + "..."`).
- `SkillDescriptionPatch.Prefix` -> `Elements.PartsMonsterDetailTextController.Initialize`: **Monster-detail** text only (not unit skills); joins list items with `"\n"` into a single-element list.
- `MonsterDetailOverflowPatch.Postfix` -> `Elements.PartsMonsterDetailTextPlate.SetText`: Monster-detail label overflow/layout.
- `TextMeshWordWrapPatch.Postfix` -> `UnityEngine.TextMesh.text` setter: Generic `TextMesh` wrap (`TextSize.FitToWidth(1.7)`, `fontSize 24 -> 19` for len >= 30); no IL link to unit skill `UILabel`s.
- `TLDisablePatch.Prefix` -> `AutoTranslationPlugin.SetText`: Returns `TranslationToggle == 0`.
- `TranslationPreprocessorPatch.Prefix` -> `AutoTranslationPlugin.SetText`: Color-code repair, `"[- ]"`/`"[--]"` cleanup, `"⁇"`/`"unk>"` strip, `.Trim()`.
- `XUATInstancePatch.Postfix` -> `AutoTranslationPlugin.Initialize`: Captures instance and logs endpoint/delay.
- Other non-skill newline paths: `StoryPages.GetPageText` (`"\\n"` -> `"\n"`), `TitleTextPatch` (`"\n"` -> `" "`), unused `Util.ReplaceNewLineWithString`.

### `PriconneSkillTLFixup.dll` (`1.3.0.0`, no transpilers)
- `SkillTranslationPatch.Prefix` -> `AutoTranslationPlugin.TranslateOrQueueWebJobImmediate`: LF-only `Replace("\n", "")` forwarding call after cache/`※`/`[`/`IsEnglish` guards.
- `PlayerNamePatch.Postfix` -> `Elements.LoadTask.ParseLoadIndexImpl`: Replaces `{playername}` in XUAT `_translations` and `_reverseTranslations`.
- `PlayerNamePatch2.Postfix` -> `AutoTranslationPlugin.LoadTranslations`: Re-runs `{playername}` replacement when `reload == true`.
- `SetTextNullCheckPatch.Prefix` -> `TextTranslationInfo.ResizeUI`: Returns `false` if `ui` is null or not a `UnityEngine.Component`.

---

## 4. What Neither Plugin Does (Avoid False Assumptions)

- Neither plugin strips `\r` (CR), Japanese `【】` brackets, or Unity/NGUI rich-text tags from skill keys.
- Neither plugin auto-inserts `\n` into translated English skill text.
- Neither plugin reads `master.db` / `master_cdb_derived.db`, `skill_data`, `skill_action`, or `level_up_disp` directly.

## 5. Remaining UNVERIFIED Points

1. **Game-side `_detailTextList` assembly (`Assembly-CSharp`):** How the game builds `_detailTextList` from `skill_data` and `skill_action` rows (exact field selection, ordering, and `"スキル効果"` placement) is not encoded in either plugin DLL.
2. **Nested Harmony re-entry:** Whether `SkillTranslationPatch.Prefix`'s recursive call to `TranslateOrQueueWebJobImmediate` results in XUAT looking up only the LF-stripped string or both strings requires a live runtime trace.
