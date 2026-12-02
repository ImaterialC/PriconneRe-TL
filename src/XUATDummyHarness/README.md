# PriconneRe-TL XUAT Offline Load Benchmark

A standalone .NET 6 companion benchmark for the XUnity.AutoTranslator text and texture assets used by PriconneRe-TL. It does not launch the game, initialize Unity, load the BepInEx IL2CPP chainloader, or install any plugin. The existing in-game IL2CPP profiler remains available through `XUATBenchmarkLoad.bat`; use this offline tool to inventory assets, profile regex rules, and estimate file/hash workloads before an actual game run.

All program output, diagnostics, comments, and generated reports are in English.

## Why this is an offline benchmark

BepInEx IL2CPP is not a normal managed plugin loader. A standalone .NET process cannot recreate the game's IL2CPP runtime or Unity lifecycle by loading a few managed DLLs. This tool measures the workloads that can safely be tested out of process:

- Translation file enumeration, file and ZIP reading, key/value parsing, static dictionary construction, and .NET regex compilation.
- Regular XUAT regex (`r:`) and split regex (`sr:`) counts, validation, duplicate detection, and risk analysis.
- Theoretical recursive regex evaluations and runtime cache-miss simulations.
- Texture inventory, filename hash parsing, file size, PNG signature, whole-file CRC32 and IHDR CRC32 validation, and XUAT's 10-character SHA1 hash.
- Estimated texture memory retention based on `CacheTexturesInMemory` and `LoadUnmodifiedTextures`.

It does not claim to measure Unity texture decoding, native IL2CPP allocations, GPU uploads, Unity's main thread, or the actual first-frame stall.

## Run the benchmark

Requirements: Windows and the .NET 6 SDK, or a newer SDK with the .NET 6 targeting pack.

Run `XUATOfflineBenchmark.bat` from this folder (the `src` directory). With no arguments, it discovers the local `BepInEx` folder, reads the configured XUAT paths, and benchmarks both Client and Master texture profiles. Keep using `XUATBenchmarkLoad.bat` to build and install the existing in-game profiler when you need actual Unity startup and first-frame timings.

To run the synthetic self-test:

```powershell
XUATOfflineBenchmark.bat --self-test
```

To scan an explicit BepInEx data directory:

```powershell
XUATOfflineBenchmark.bat --scan ".\BepInEx"
```

Useful options:

| Option | Description |
|---|---|
| `--mode both` | Compare Client and Master profiles (default). |
| `--mode client` | Benchmark only Client texture assets. |
| `--mode master` | Benchmark only Master texture assets. |
| `--texture-io sample` | Hash a deterministic sample of 400 PNGs per profile (default). |
| `--texture-io full` | Read and hash every selected PNG. |
`--texture-io meta` | Inventory only; skips image reads and hash verification. Modified/unmodified and retained-memory results are shown as not measured. |
| `--texture-samples 800` | Change the per-profile sample count. |
| `--runtime-samples 500` | Change the synthetic cache-miss sample count. |
| `--include-dump` | Include the `[Dump]` directory in the Client profile (Master always includes it). |
| `--show-all-lint` | Print every regex finding to the console. |
| `--no-profile-rules` | Skip per-rule timing against cache-miss probes. |
| `--export report.json` | Choose the benchmark JSON output path. |
| `--resolver regex-issues.txt` | Choose the regex resolver text output path. |
| `--compare previous.json` | Compare with a previous benchmark report. |
| `--self-test` | Run synthetic tests in a temporary directory. |

Example full texture hash run:

```powershell
XUATOfflineBenchmark.bat --mode both --texture-io full --show-all-lint
```

For repeated comparisons, keep the same mode, IO type, sample count, and machine state.

## Client and Master texture rules

The benchmark distinguishes the repository's layout:

- **Client:** PNGs inside texture subfolders. PNGs directly under `Translation\en\Texture\` are excluded from the Client profile and reported separately as root datamine assets.
- **Master:** root datamine PNGs plus active subfolder PNGs.
- **ZIP archives:** PNG entries are included in the profiles because XUAT recursively discovers ZIP files and registers PNG entries inside them.
- **[Dump]:** shown separately; Master includes these PNGs, while Client excludes them by default. Use `--include-dump` to include them in Client.

The Client root exclusion is a PriconneRe-TL packaging rule. XUAT's own texture file enumerator is recursive and does not intrinsically skip root-level PNGs.

## Text loading and regex semantics

XUAT loads the configured main output file separately, then recursively enumerates text and ZIP sources. It parses translation entries, builds static translation dictionaries, and compiles regex rules during startup. The benchmark also inventories the three settings sidecars (substitution, preprocessor, and postprocessor), loose and ZIP-contained `resizer.txt` commands, and each separate plugin translation cache. Plugin cache line/rule counts, compile time, source bytes, and approximate dictionary memory are reported independently from the main cache.

The benchmark counts:

- Static key/value entries.
- Regular regex rules (`r:`).
- Split regex rules (`sr:`).
- Duplicate rules removed by XUAT's per-scope registration.
- Lines ignored as blank, comments, directives, or malformed entries.

The raw text line count must not be multiplied by the regex count and reported as startup work. XUAT first checks static translation dictionaries. Regex matching happens on runtime lookups when text is not resolved by a direct translation. It tries regular regex rules in reverse registration order, then split regex rules. Splitter matches expose capture groups; groups not ending in `_i` can be translated recursively. The recursion depth is limited by `MaxTextParserRecursion`.

The report shows both a theoretical upper-bound model and an empirical offline cache-miss simulation. The theoretical model assumes every split rule matches and every non-ignored capture group branches into another unresolved text. The empirical result depends on the tested sample strings and is not a trace of live game text events.

## Regex resolver

The resolver reports the exact source path and line number for every finding. Each finding includes:

- Severity and diagnostic code.
- The source line or regex snippet.
- The .NET regex parser error when compilation fails.
- Pattern offset when the runtime exposes one.
- A suggested correction.

Checks include invalid .NET regex syntax, malformed prefixes, unclosed quotes, duplicate rules, empty patterns, empty-string matches, nested quantifier risks, missing `sr:` capture groups, replacement references to missing groups, Python-style replacement backreferences, and likely split self-loops.

The resolver is diagnostic only. It never rewrites translation files automatically. Review the suggested fix before changing any source line.

Reports are written under `benchmark_results\` by default:

- `xuat-benchmark-<timestamp>.json`
- `regex-resolver-latest.txt`
- `regex-resolver-latest.json`

## Texture hashing, CRC, and memory

XUAT computes SHA1 and uses the first 10 hexadecimal characters as its texture hash. The benchmark replicates that comparison:

- `[HASH].png`: the key and original hash are the same.
- `[KEY-ORIGINAL_HASH].png`: the lookup key and original image hash are separate.
- PNGs in ZIP archives are inspected in the same way as loose PNG files.

For sampled or full IO mode, the benchmark reads the image bytes, checks the PNG signature, whole-file CRC32 and IHDR chunk CRC32, records file size and dimensions, and compares the computed XUAT hash to the original hash in the filename.

An image whose current hash equals its original hash is classified as unmodified. With `LoadUnmodifiedTextures=False`, XUAT can skip retaining that image as a translated texture. Modified images are retained when `CacheTexturesInMemory=True`. If `CacheTexturesInMemory=False`, XUAT can keep the file/ZIP source and load data on demand instead.

The game does not provide a CDN manifest to this offline tool. Therefore, file size, whole-file CRC32 and IHDR CRC32 are recorded as metadata and duplicate-key diagnostics; the tool does not claim to verify CDN size equivalence. XUAT's unmodified test is based on its filename original-hash comparison.

Memory estimates include an approximate managed-memory model for the main translation dictionary, plugin dictionaries, settings sidecars, and modified image byte payloads. They do not include Unity Texture2D overhead, native allocator fragmentation, decoded pixel format conversion, mipmaps, or GPU memory.

## Safety and repeatability

- The scan is read-only with respect to translation and texture files.
- Only benchmark JSON and resolver reports are written.
- No BepInEx plugin is copied or loaded.
- The default texture mode samples a bounded number of assets. Use `full` only when a complete disk/hash benchmark is needed.
- Hash suffix parsing follows XUAT's actual bracket parser: the content between the final `[` and `]` is split on hyphens; SHA1 comparison determines whether a hash is original.
- Runtime regex simulation has per-regex timeouts and per-sample work limits to prevent problematic patterns or high branching factors from running indefinitely.
- The synthetic self-test uses temporary data and deletes its fixture after completion.

If `BepInEx/plugins/XUATStartupProfiler.dll` remains from the earlier in-game profiler, close the game and remove that one DLL manually before the next launch. The offline benchmark does not modify the plugin directory.
