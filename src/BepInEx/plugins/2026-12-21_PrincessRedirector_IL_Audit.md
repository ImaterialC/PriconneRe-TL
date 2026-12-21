# PrincessRedirector Static PE/CLI and CIL Audit

**Date:** 21 December 2026  
**Scope:** Static metadata and IL audit only; no game or plugin source changed.  
**Source:** [PriconneRe-TL](https://github.com/ImaterialC/PriconneRe-TL) `master` at `a0c905458c3fd58ac8f047494e950ef563ea257b`.  
**Canonical locations:** `ImaterialC/PriconneRe-TL` (`src/BepInEx/plugins/2026-12-21_PrincessRedirector_IL_Audit.md`) and `ImaterialC/XUAT-for-Priconne` (`docs/audits/2026-12-21_PrincessRedirector_IL_Audit.md`).

## VERIFIED (static IL/metadata)

### Input identity and toolchain

- `src/BepInEx/plugins/PrincessRedirector.dll` is 12,800 bytes. Its Git blob is `d2cc0b59266649f904600301ef55e297a2d5902a`, matching the requested blob. SHA-256: `c58bcd8828ffead9a318693b2bfedcaeefdaba1a758b5718e0be14d719b266a1`.
- Assembly `PrincessRedirector`, version `1.0.0.0`, MVID `46331104-bc0c-43da-9863-a57eca67f72e`; target framework attribute `.NETCoreApp,Version=v6.0` (decompiled project target `net6.0-windows7.0`). BepInEx plugin GUID/name/version are all `PrincessRedirector` / `PrincessRedirector` / `1.0.0`.
- Static disassembly used local `ilspycmd 11.3.0.10298`; metadata was read with a temporary .NET MetadataReader utility. Temporary output was kept outside both repositories.
- Direct assembly references include BepInEx.Core 6.0, BepInEx.Unity.IL2CPP 6.0, 0Harmony 2.10.1, XUnity.AutoTranslator.Plugin.Core 5.2, Assembly-CSharp, AssetsTools.NET 2.0, Unity/IL2CPP and framework assemblies. **There is no reference to XUnity.ResourceRedirector or UnityEngine.AssetBundleModule.** There are no configuration bindings in the plugin.

### Types, hooks, and control flow

The assembly contains the plugin entry point and hook class. Relevant method tokens are the PrincessRedirector MethodDef tokens:

| Token | Method and static target |
|---|---|
| `06000003` | `Plugin.Load()`: stores its instance, pauses `Time.timeScale`, runs Harmony `PatchAll()`, logs setup/failure and restores the prior time scale. On patch failure it logs the exception and stack trace and opens a Windows Forms message box; the IL then still emits “Hooks setup successfully”. |
| `06000004` | `Plugin.DoLog(string)`: sends info through the plugin logger when initialized. |
| `06000006` | `MyHooks.get_TranslationActive()`: true only when the captured AutoTranslator instance exists and its `_isInTranslatedMode` is true. |
| `06000007` | Harmony prefix `RedirectAssets(ref string __result, string _filename)`, targeting `Cute.AssetManager.BuildAssetLocalCachePath(string _directory, string _filename, bool _isPreinAssetBundle, bool _isAssetNameOnly, bool _isSaveForDownload)`. |
| `06000008` | `DecompressToMemory(BundleFileInstance)`: unpacks the bundle to memory, reads a new `AssetBundleFile`, closes the old reader, and returns the in-memory file. |
| `06000009` | Harmony postfix `SanitizeStory(List<CommandStruct> __result)`, targeting `Elements.Parser.ConvertBinaryToCommandList(byte[] byteData)`. |
| `0600000A` | `Sanitize(string)`: replaces the two-character sequence backslash + quote with a quote. |
| `0600000B` | Harmony prefix `ForceStorySkipFontSize(PartsDialogStorySkip __instance)`, targeting `Elements.PartsDialogStorySkip.InitializeParam(ParamDialogCommonAbstract)`. |
| `0600000C` | Harmony postfix `LoadAutoTL(AutoTranslationPlugin __instance)`, targeting `AutoTranslationPlugin.Initialize()`; captures the instance used by the active-mode check. |

For `RedirectAssets`, the state transitions are:

1. If translation mode is inactive, return `true` so the original cache-path method runs.
2. Otherwise compute `Path.Combine(Settings.RedirectedResourcesPath, _filename)`. The intercepted `_directory` and the three Boolean arguments are ignored. If that candidate does not exist, return `true`.
3. If it exists, create an AssetsTools.NET manager, load sibling `classdata.tpk`, load/decompress the candidate bundle, load assets file index 0 and its Unity class database. If target platform is not numeric 5, rewrite the assets file with target platform set to 5, replace its serialized bundle entry, pack with LZ4 to a temporary file, and write the packed data back over the candidate.
4. Log `Finished Redirecting: <candidate>`, unload AssetsTools.NET state, set `__result` to that candidate, and return `false` to suppress the original path builder.

A catch around initial bundle load/decompression logs `Error: <basename> is not a valid bundle file`; execution then proceeds to the assets-file load using the possibly null/partial bundle. There is no outer recovery path in this method. Other log strings include `Setting up hooks...`, `Hook load failed`, and `Hooks setup successfully`.

The lookup uses a flat root-plus-filename candidate and does not use the game-supplied directory. There is no explicit basename validation, recursive search, extension filter, path canonicalization, or `storydata` string check in this method. Thus the layout convention is flat because the requested filename alone is appended to the redirect root; a filename containing a relative subpath is not explicitly rejected, but it only resolves if that subpath exists beneath the root. The code itself does **not** establish a storydata-only bundle filter.

The parser postfix walks every command argument, changes `191511` to `118011` and `191811` to `118111`, and strips backslash-escaped quotes from argument 0 for command numbers 1, 6, 11, and 32; command 6 also sanitizes argument 1. The skip-dialog prefix sets `storyDetailLabel.fontSize = 17` only while translation mode is active.

Literal review found use of AssetsTools.NET, `classdata.tpk`, the temp-file APIs and the log strings above. PrincessRedirector does not reference the ResourceRedirector API, does not call Unity `AssetBundle.LoadFromFile`, and contains no `Font`, `.unity3d`, or `storydata` literal in its IL. The story-specific parser and skip-dialog hooks are separate from the generic cache-path prefix.

### Cross-check against the pinned game and redirector assemblies

- `Assembly-CSharp.dll` is the pinned source-repo interop file (MVID `9ca7b5b4-7d85-4576-846e-b66009e34977`, target framework .NET 6). `Cute.AssetManager` is TypeDef `02002A90`.
- The patched overload is MethodDef `0604B0A2`, public static, returning `string`, with parameters `string _directory, string _filename, bool _isPreinAssetBundle, bool _isAssetNameOnly, bool _isSaveForDownload`. The same class also has `0604B0A1 BuildAssetLocalCachePath(string _assetName, bool, bool, bool)`, `0604B09B/0604B09C BuildAssetLocalCachePathPreinSupported` overloads, and `0604B0A3 buildRootAssetLocalCachePath(string, bool, bool, bool)`.
- Nearby asset-resolution/loading siblings in `Cute.AssetManager` include `InitializeAssets` (`04039899` native method-info field), `IsInitializeAssetsDone` (`0403989A`), `PreloadManifest` (`0403989B`), manifest download/load helpers (`040398A1`–`040398AB`), `GetAssetHandleDictionary` (`040398AE`), `GetAssetBundleObject` (`040398AF`), plus local-file checks, asset-name crypt mapping, handle, file-byte/string, and download-category helpers in the same type. This confirms the patched method belongs to a broader path/manifest/asset manager; static metadata alone does not enumerate the live callers or prove which bundle categories reach the patched overload.
- The other static targets also match the interop metadata: `Elements.Parser` TypeDef `02000239`, method `06003F4C ConvertBinaryToCommandList(Il2CppStructArray<byte> byteData)`; `Elements.PartsDialogStorySkip` TypeDef `02001281`, method `0601F964 InitializeParam(ParamDialogCommonAbstract)`. The story parser type has adjacent `LoadPlaneFile`, `WriteSerializeData`, and `ConvertStoryDataTextToBinary` methods; the skip-dialog type exposes `storyDetailLabel`.
- `UnityEngine.AssetBundleModule.dll` is present and referenced by Assembly-CSharp. Its `UnityEngine.AssetBundle.LoadFromFile(string)` is MethodDef `06000004`; the module also exposes async file/memory load methods and asset enumeration APIs. PrincessRedirector has no direct reference to this module or calls to those APIs.
- Sibling `XUnity.ResourceRedirector.dll`: assembly version `2.1.0.0`, MVID `685f81b6-92fa-4af7-ae7c-604a85b70b05`, target .NET 6. It exports `ResourceRedirection.RegisterAssetBundleLoadingHook` (MethodDefs `0600010A/0600010B`), async bundle hook registration (`0600010D/0600010E`), and corresponding asset/resource loaded hooks. `AssetBundleLoadingContext` (TypeDef `02000007`) exposes `GetNormalizedPath()` (`06000017`), `Complete()` overloads (`06000018`–`0600001A`), and a bundle property. The shipped example plugin has sync/async loading callbacks (`06000196/06000197`). These are available interception surfaces for a replacement that wants bundle load-path callbacks and normalized context, unlike PrincessRedirector’s direct Harmony cache-path prefix. PrincessRedirector does not register them.

## UNVERIFIED (requires live client trace)

- Whether live calls to `BuildAssetLocalCachePath(string, string, bool, bool, bool)` are limited in practice to storydata assets, and whether other overloads/callers service non-story bundles.
- Which CDN/category asset families, including `Font/*.unity3d`, actually reach this method and their runtime filename/directory values. The DLL has no Font or extension filter, so the requested “storydata only” coverage statement cannot be confirmed from static IL.
- Whether a matching redirect file exists for any particular runtime call, what happens with invalid/truncated bundles after the caught load error, and whether the in-place rewrite succeeds on target client files/platforms.
- Runtime Harmony patch application, timing, AutoTranslator state transitions, Unity load order, callback ordering, and whether LZ4 rewrite output is accepted by the client.

## Design implications for replacement

Treat this binary as a legacy cache-path interceptor plus story text/UI patches. Do not carry forward “storydata-only” as a code-enforced filter: static IL shows no such predicate. Establish actual bundle coverage by tracing manager callers and live path arguments, then state the desired asset-family policy explicitly. For broader bundle redirection, the sibling ResourceRedirector’s sync/async bundle-loading hooks provide path-normalized contexts and callback controls. Preserve or deliberately replace the separate parser argument remaps, escaped-quote sanitation, and skip-font-size behavior; none is supplied by a bundle-loading callback alone.

## Complete target assembly inventory

The target has two declared types: `PrincessRedirector.Plugin` (TypeDef `02000004`) with private static field `__instance` (Field `04000003`), and `PrincessRedirector.Hooks.MyHooks` (TypeDef `02000006`) with private static field `_translationPlugin` (Field `04000006`). The remaining methods in those types are the methods described above; there are no other declared plugin types, config-bound fields, Harmony manual patch calls beyond `PatchAll()`, or ResourceRedirector registrations/callbacks.

All IL `ldstr` literals, grouped by use (with escape spelling retained where relevant): `Setting up hooks...`, `PrincessRedirector`, `Hook load failed`, `Unable to apply hooks, please rebuild`, `Hooks setup successfully`, `[`, `yyyy-MM-ddTHH:mm:ss`, `] `, `classdata.tpk`, `Error: `, ` is not a valid bundle file`, `Finished Redirecting: `, `191511`, `118011`, `191811`, `118111`, backslash + quote (`"\\\""` as C# escaped source spelling), and quote (`"\""` as C# escaped source spelling). No other user string literals were found in target IL.

Full direct assembly references from metadata: `System.Runtime 6.0.0.0`; `BepInEx.Core 6.0.0.0`; `BepInEx.Unity.IL2CPP 6.0.0.0`; `0Harmony 2.10.1.0`; `XUnity.AutoTranslator.Plugin.Core 5.2.0.0`; `Assembly-CSharp 0.0.0.0`; `AssetsTools.NET 2.0.0.0`; `Il2Cppmscorlib 4.0.0.0`; `UnityEngine.CoreModule 0.0.0.0`; `System.Diagnostics.StackTrace 6.0.0.0`; `System.Windows.Forms 6.0.2.0`; and `System.Collections 6.0.0.0`.
