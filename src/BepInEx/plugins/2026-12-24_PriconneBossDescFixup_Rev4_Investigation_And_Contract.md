# PriconneBossDescFixup Rev 4 — Plugin Investigation, Coexistence Audit & MasterDB 1:1 Contract

- **Date:** 2026-12-24
- **Location Context:** Permanent plugin-adjacent documentation alongside `PriconneTLFixup.dll` (`1.7.0`) in `ImaterialC/PriconneRe-TL/src/BepInEx/plugins/`
- **Source Repository:** `ImaterialC/XUAT-for-Priconne` (`priconne/sandbox`, `src/PriconneBossDescFixup/`)
- **Attribution:** Original monster-detail hooks and layout concept by **Dakari** (`PriconneTLFixup.dll` `1.7.0`); standalone split, Rev 4 upstream MasterDB 1:1 capture redesign, and Mimi integration by **Cornelia**
- **Status:** Core Rev 4 (`TakeOverVerified` + `NONE` baseline fix) **live-verified in-game**; `ShadowBulletSymbol` (`►`) + `ScrollBar.cs` polish built locally and awaiting final live check before production binary bundle in `PriconneRe-TL`. `PriconneTLFixup.dll` remains **100% unmodified on disk**.

---

## 1. Investigation Summary: Game Native Pipeline vs. Legacy `PriconneTLFixup.dll`

Read-only inspection of `Assembly-CSharp.dll`, `master_cdb_derived.db`, `bdl_partsmonsterdetailtextplate.unity3d`, `PriconneTLFixup.dll` (`1.7.0`), `XUnity.AutoTranslator.Plugin.Core.dll` (`5.6.1.0`), and live Unity `6000.0.75f1` (`BepInEx 6.0.0`) traces established the exact Monster Details pipeline:

1. **Upstream (`Elements.PartsDialogMonsterDetail`):**
   - `InitializeParam` / `initializeTrialBattle` → `createDetailStringList(UnitEnemyData, EnemyParameter)` builds the display lines from `master.db`:
     - Calls `commentToLineStringList` → `noColorStringToLineStringList(comment, false)` on `unit_enemy_data.comment` / `enemy_comment_override.comment` (real LF `\n`, NOT literal `\\n`).
     - For modern bosses: calls `createBossSkillDescription` → `addBossSkillDescription(list, skillId, slotStr)`. **IL2CPP inlines `getBossSkillDescription` into `addBossSkillDescription` (verified: patched `getBossSkillDescription` never fires at runtime).** Inside each non-empty `addBossSkillDescription`, the game calls `noColorStringToLineStringList(line, isIndent)` once per original DB line (with `{0}` already expanded to fullwidth `１..４`) **before** chopping lines >22 characters into `\u3000`-prefixed fragments.
     - For dynamic Shadows: calls `createShadowSkillDescription(enemyParam, playableUnitId)`, which prepends a **game-synthesized leading `"・"`** (`BOSS_SKILL_DESCRIPTION_BULLET`) to each playable `skill_data.description` and passes it to `noColorStringToLineStringList(text, true)` before 22-char chopping.
   - The exact same `Il2CppSystem.Collections.Generic.List<string>` pointer flows into `Elements.PartsMonsterDetailTextController.Initialize`.
2. **Downstream (`PartsMonsterDetailTextController` / `PartsMonsterDetailTextPlate`):**
   - On tagged bosses (e.g., Dark Gargoyle `303306`), `plateInfos` order is always `HEADER` (`34px`) → `ENEMY_TAG` (`40px`) → `HEADER` (`34px`) → `TEXT` (`24px`), with zero plates after `TEXT`.
   - `PartsMonsterDetailTextPlate(Clone)/TextPlate/DetailLabel` serializes `strTextId="NONE"`, `Elements.eTextId.NONE = 1672466659`, `mPivot=Center`, `mWidth=520`, `mHeight=28`, `mFontSize=20`, `mSpacingY=3`, `mOverflow=ShrinkContent`, `mMaxLineCount=0`, `autoResizeBoxCollider=False`, `childCount=0`, and `null` anchors.
   - `DragArea` already has a viewport-wide `BoxCollider` (`566x304`, matching `UIPanel.mClipRange`) wired to `curUIScrollView`; plates and `DetailLabel` have no colliders.
   - Dialogs and plates are destroyed on close (`OnDestroy`), not pooled across different monsters.
3. **Why Native & Legacy `SkillDescriptionPatch` Both Break on Modern Bosses/Shadows:**
   - **Native without fixup:** 22-char mid-word chopping breaks both dictionary matching and MTL (e.g., Yui Shadow's 122-char UB becomes 6 fragments), while `mOverflow=ShrinkContent` forces `mScale=0.6..0.9` and vertical collisions.
   - **Legacy `PriconneTLFixup.dll` (`SkillDescriptionPatch`):** Runs too late (`PartsMonsterDetailTextController.Initialize`) and joins all 14–38 chopped lines into one giant string — producing synthetic keys with mid-word `\u3000` breaks that never match `master.db` or Mimi's `0_MasterDB` exports.

---

## 2. Rev 4 Design & Coexistence Guardrails

`PriconneBossDescFixup.dll` (Rev 4, Option 2B) resolves both upstream and downstream cleanly in a single deployable DLL without modifying `PriconneTLFixup.dll` on disk:

- **1:1 MasterDB Upstream Capture (`UpstreamCapture.cs`):**
  - Captures exact unwrapped strings from `commentToLineStringList`, direct wrapper inputs inside `addBossSkillDescription` (joined with `"\n"` and paired with `DispOrder`), and direct wrapper inputs inside `createShadowSkillDescription` (stripping only the single proven game-synthesized `"・"` prefix).
  - Unobserved special dialog paths (`InitializeGuest`, `InitializeRoboLlama`, raid dialogs) stay safely native.
- **100% Native XUAT Pipeline (Zero Private XUAT Reflection):**
  - Passes a 1-element list `{ E[0] }` to `PartsMonsterDetailTextController.Initialize` so only 1 `PartsMonsterDetailTextPlate` is used for text (preserving `HEADER`/`ENEMY_TAG` plates above it).
  - Clones `L[1..N-1]` under an inactive staging parent, renames every clone identically to `"DetailLabel"` (keeping `_02.resizer.txt` `ChangeFontSize(20)`, `UIFontPatch`, and `UnclampPatch` path matching intact), assigns `E[i]` via native `UILabel.set_text`, and activates once.
  - Renders stripped Shadow bullets as separate `"ShadowBullet"` labels ignored via public `AutoTranslator.Default.IgnoreTextComponent` with configurable `[General] ShadowBulletSymbol` (default `►`).
  - Sets `ResizeHeight (3)`, `maxLineCount = 0`, stacks top-down with clean section spacing, disables `UIWrapVariableContent.cullContent` while bound, refreshes `SetVariableItemSize` + `InvalidateBounds()` + `UpdateScrollbars(true)`, and restores `curUIScrollBar` visibility on overflow.
- **Verified Selective Takeover (`Mode = TakeOverVerified`):**
  - Preflights `PriconneTLFixup.dll` exact GUID `PriconneTLFixup`, version `1.7.0`, SHA-256 `81935febcf3682ac580504cbf95a96319a1420723c684f626115c1b3b53ff1c6`, Harmony owner `com.github.kevga.priconnetlfixup`, and exact static patch methods before unpatching **only** 4 hooks in RAM:
    1. `PartsMonsterDetailTextController.Initialize` ← `SkillDescriptionPatch.Prefix`
    2. `PartsMonsterDetailTextPlate.SetText` ← `MonsterDetailOverflowPatch.Postfix`
    3. `PartsDialogMonsterDetail.InitializeParam` ← `MonsterDetailScrollContainerPatch.Postfix`
    4. `PartsDialogMonsterDetail.OnDestroy` ← `MonsterDetailScrollContainerPatch2.Postfix`
  - All other Dakari patches (`UIFontPatch`, `SkillPopupPatch`, `SkillBubblePatch`, `UnclampPatch`, `TranslationPreprocessorPatch`, `TLDisablePatch`, atlas loader) stay untouched. Any preflight mismatch aborts safely (`CONFLICT`) with zero mutation.

---

## 3. Live-Verified MasterDB Key Parity (6 Monsters)

Live testing alongside untouched `PriconneTLFixup.dll` `1.7.0` (`TakeOverVerified`, build SHA-256 `811490F1D83BC115A71F323DC67EE3F9005438BF6358C0506C9637756B00161C`) confirmed zero fallback to Dakari, intact `Weakness` / `Current HP`, and exact 1:1 MasterDB keys in `_AutoGeneratedTranslations.txt`:

| Monster | Live Keys Emitted to XUAT | Matching MasterDB Source | Owning Mimi File |
| :--- | :--- | :--- | :--- |
| **Sagittarius (`301803`)** | 6 keys (`comment` + UB + Skill 1..4) | `unit_enemy_data.comment` + 5 `skill_data.description` (`{0}` → `１..４`) | `0_MasterDB/Enemies.txt` |
| **Wild Griffon (`Lv.200`)** | 4 keys (`comment` + UB + Skill 1..2) | `unit_enemy_data.comment` + 3 `skill_data.description` (`{0}` → `１..２`) | `0_MasterDB/Enemies.txt` |
| **Dark Gargoyle (`303306`)** | 1 key (`len=241`, under `HEADER`/`ENEMY_TAG`/`HEADER`) | 1 `unit_enemy_data.comment` (`skill_data.description` empty in DB) | `0_MasterDB/Enemies.txt` |
| **Goblin Guard** | 1 key | 1 `unit_enemy_data.comment` | `0_MasterDB/Enemies.txt` |
| **Yui's Shadow (`600201`)** | 4 keys (`comment` + 3 playable skills, no `・`) | `unit_enemy_data.comment` + playable `skill_data.description` (`100201`) | `Enemies.txt` + `Units/` / `Skills_Shared.txt` |
| **Mifuyu (Work Clothes) Shadow** | 4 keys (`comment` + 3 playable skills, no `・`) | `unit_enemy_data.comment` + playable `skill_data.description` | `Enemies.txt` + `Units/` / `Skills_Shared.txt` |

### Translation Formatting Requirements for `0_MasterDB`
- **Preserve `\n` on EN RHS:** Sugoi MTL collapses `\n` into spaces, causing dense single-paragraph blocks; Mimi exports MUST preserve `\n` on the EN RHS so headings and bullets render cleanly line-by-line.
- **Avoid fullwidth JP symbols on EN RHS:** Live screenshots proved that fullwidth JP characters (`【】`, `《》`, `・`) inside translated EN strings trigger NGUI CJK character-wrap (splitting English words mid-word), whereas ASCII brackets/punctuation (`[...]`) trigger clean word-boundary wrapping.
- **Regex retirement gate:** Keep `MobsRegex.txt` and `ShadowRegex.txt` until all 4 MasterDB sources above are live in `0_MasterDB` and non-splitter rules (literal mappings, TP regex, Shadow names outside Monster Details) are migrated.

---

## 4. Remaining Unverified Checks (Before Shipping Binary into `PriconneRe-TL`)

- Live visual check of the latest local build (`91,648 B`, SHA-256 `1F6695639F848EF1CB2067DF48A790F36770E5CA1EE68D89C0751256DA464378`): `ShadowBulletSymbol = ►` glyph rendering and restored blue `curUIScrollBar` visibility/thumb tracking.
- In-place `Alt+T` (EN↔JP↔EN while open) and `Alt+R` reload reflow.
- `Standalone` mode (without `PriconneTLFixup.dll`), forced post-substitution recovery, and committing/releasing the final `PriconneBossDescFixup.dll` from `ImaterialC/XUAT-for-Priconne`.
