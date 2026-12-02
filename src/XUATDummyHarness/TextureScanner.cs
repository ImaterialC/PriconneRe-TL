using System.Diagnostics;
using System.IO.Compression;
using System.Security.Cryptography;

namespace ImaterialC.XUATDummyHarness;

internal static class TextureScanner
{
    public static TextureInventory Scan(string textureDirectory)
    {
        var inventory = new TextureInventory();
        if (!Directory.Exists(textureDirectory))
        {
            inventory.Errors.Add($"Texture directory not found: {textureDirectory}");
            return inventory;
        }

        var timer = Stopwatch.StartNew();
        try
        {
            foreach (string entry in Directory.EnumerateFileSystemEntries(textureDirectory, "*", SearchOption.TopDirectoryOnly))
            {
                FileAttributes attributes = File.GetAttributes(entry);
                string name = Path.GetFileName(entry);

                if ((attributes & FileAttributes.Directory) == 0)
                {
                    if (name.EndsWith(".png", StringComparison.OrdinalIgnoreCase))
                    {
                        AddPng(inventory.RootPngs, entry, new FileInfo(entry).Length, "root", "(root)", false, "");
                    }
                    else if (name.EndsWith(".zip", StringComparison.OrdinalIgnoreCase))
                    {
                        ScanZip(inventory, entry, "(root archive)", false, true);
                    }
                    else
                    {
                        inventory.OtherFilesRoot++;
                    }

                    continue;
                }

                string topFolder = name;
                bool isDump = name.Equals("[Dump]", StringComparison.OrdinalIgnoreCase);
                foreach (string file in Directory.EnumerateFiles(entry, "*", SearchOption.AllDirectories))
                {
                    string extension = Path.GetExtension(file);
                    if (extension.Equals(".png", StringComparison.OrdinalIgnoreCase))
                    {
                        AddPng(
                            isDump ? inventory.DumpPngs : inventory.SubfolderPngs,
                            file,
                            new FileInfo(file).Length,
                            isDump ? "dump" : "subfolder",
                            topFolder,
                            false,
                            "");
                    }
                    else if (extension.Equals(".zip", StringComparison.OrdinalIgnoreCase))
                    {
                        ScanZip(inventory, file, topFolder, isDump, false);
                    }
                    else
                    {
                        inventory.OtherFilesSubfolders++;
                    }
                }
            }
        }
        catch (Exception exception)
        {
            inventory.Errors.Add($"Texture directory enumeration failed: {exception.Message}");
        }

        inventory.TotalTextureBytes =
            inventory.RootPngs.Sum(item => item.SizeBytes) +
            inventory.SubfolderPngs.Sum(item => item.SizeBytes) +
            inventory.DumpPngs.Sum(item => item.SizeBytes);

        timer.Stop();
        inventory.EnumerationMs = timer.Elapsed.TotalMilliseconds;
        return inventory;
    }

    private static void ScanZip(
        TextureInventory inventory,
        string zipPath,
        string topFolder,
        bool isDump,
        bool isRootArchive)
    {
        inventory.ZipFiles.Add(zipPath);
        try
        {
            using ZipArchive archive = ZipFile.OpenRead(zipPath);
            foreach (ZipArchiveEntry entry in archive.Entries)
            {
                if (string.IsNullOrEmpty(entry.Name) ||
                    !entry.Name.EndsWith(".png", StringComparison.OrdinalIgnoreCase))
                    continue;

                string location = isDump ? "dump-archive" : (isRootArchive ? "root-archive" : "subfolder-archive");
                List<TextureFileMeta> destination = isDump
                    ? inventory.DumpPngs
                    : inventory.SubfolderPngs;

                AddPng(
                    destination,
                    zipPath,
                    entry.Length,
                    location,
                    topFolder,
                    true,
                    entry.FullName);

                inventory.ArchivePngEntries++;
                inventory.ArchivePngBytes += entry.Length;
            }
        }
        catch (Exception exception)
        {
            inventory.Errors.Add($"ZIP archive read failed ({zipPath}): {exception.Message}");
        }
    }

    private static void AddPng(
        List<TextureFileMeta> destination,
        string path,
        long size,
        string location,
        string topFolder,
        bool isZipEntry,
        string entryName)
    {
        string stem = isZipEntry
            ? Path.GetFileNameWithoutExtension(entryName)
            : Path.GetFileNameWithoutExtension(path);

        (string hashMode, string lookupKey, string? originalHash) = ParseHashSuffix(stem);

        destination.Add(new TextureFileMeta
        {
            Path = path,
            ZipEntryName = entryName,
            IsZipEntry = isZipEntry,
            SizeBytes = size,
            Location = location,
            TopFolder = topFolder,
            HashMode = hashMode,
            LookupKey = lookupKey,
            OriginalHash = originalHash
        });

        // Invalid hash formats are retained in the inventory for reporting.
        // The benchmark will classify these as XUAT registration failures.
    }

    public static (string Mode, string Key, string? OriginalHash) ParseHashSuffix(string stem)
    {
        int close = stem.LastIndexOf(']');
        int open = stem.LastIndexOf('[');

        if (open < 0 || close <= open)
            return ("no-hash", stem, null);

        string suffix = stem.Substring(open + 1, close - open - 1);
        string[] parts = suffix.Split('-');

        // XUAT accepts the filename content as-is and validates it by comparing the computed SHA1 later.
        if (parts.Length == 1)
            return ("1-hash", parts[0], parts[0]);

        if (parts.Length == 2)
            return ("2-hash", parts[0], parts[1]);

        return ("invalid-hash", suffix, null);
    }

    public static TextureProfile BuildProfile(TextureInventory inventory, string mode, bool includeDump)
    {
        var profile = new TextureProfile { Mode = mode };
        var archives = inventory.SubfolderPngs
            .Where(item => item.Location.Contains("archive", StringComparison.OrdinalIgnoreCase))
            .ToList();
        var folderPngs = inventory.SubfolderPngs
            .Where(item => !item.Location.Contains("archive", StringComparison.OrdinalIgnoreCase))
            .ToList();

        if (mode.Equals("client", StringComparison.OrdinalIgnoreCase))
        {
            profile.Entries.AddRange(folderPngs);
            profile.Entries.AddRange(archives);
            if (includeDump)
                profile.Entries.AddRange(inventory.DumpPngs);

            profile.RootDatamineExcludedCount = inventory.RootPngs.Count;
            profile.RootDatamineExcludedBytes = inventory.RootPngs.Sum(item => item.SizeBytes);
        }
        else
        {
            profile.Entries.AddRange(inventory.RootPngs);
            profile.Entries.AddRange(folderPngs);
            profile.Entries.AddRange(archives);
            profile.Entries.AddRange(inventory.DumpPngs);
        }

        return profile;
    }

    public static TextureBenchmarkReport Benchmark(
        TextureProfile profile,
        XuatConfig config,
        string ioMode,
        int sampleCount)
    {
        var report = new TextureBenchmarkReport
        {
            Mode = profile.Mode,
            IoMode = ioMode,
            PngCount = profile.Entries.Count,
            FileCount = profile.Entries.Select(item => item.Path).Distinct(StringComparer.OrdinalIgnoreCase).LongCount(),
            TotalBytes = profile.Entries.Sum(item => item.SizeBytes),
            EnumerationMs = 0
        };

        var lookupKeys = new HashSet<string>(StringComparer.Ordinal);
        var indexTimer = Stopwatch.StartNew();
        foreach (TextureFileMeta item in profile.Entries)
        {
            switch (item.HashMode)
            {
                case "1-hash":
                    report.OneHashCount++;
                    break;
                case "2-hash":
                    report.TwoHashCount++;
                    break;
                case "no-hash":
                    report.NoHashCount++;
                    break;
                default:
                    report.InvalidHashFormatCount++;
                    break;
            }

            if (!lookupKeys.Add(item.LookupKey))
                report.DuplicateLookupKeys++;
        }
        indexTimer.Stop();
        report.FilenameIndexMs = indexTimer.Elapsed.TotalMilliseconds;

        if (!config.EnableTextureTranslation && !config.EnableTextureDumping)
        {
            report.Errors.Add("TextureTranslation and TextureDumping are both disabled in AutoTranslatorConfig.ini.");
            return report;
        }

        if (ioMode.Equals("meta", StringComparison.OrdinalIgnoreCase))
        {
            report.EstimatedRetainedMemoryBytes = -1;
            report.EstimatedStartupMs = report.EnumerationMs + report.FilenameIndexMs;
            report.IoMode = "meta-only; no image bytes were read, so hash verification and memory classification are unavailable";
            return report;
        }

        List<TextureFileMeta> targets;
        bool extrapolate;
        if (ioMode.Equals("full", StringComparison.OrdinalIgnoreCase) || profile.Entries.Count <= sampleCount)
        {
            targets = profile.Entries;
            extrapolate = false;
        }
        else
        {
            targets = profile.Entries
                .OrderBy(_ => 0)
                .ToList();

            var random = new Random(42);
            targets = targets.OrderBy(_ => random.Next()).Take(Math.Max(1, sampleCount)).ToList();
            extrapolate = true;
        }

        long workingSetBefore = Process.GetCurrentProcess().WorkingSet64;
        var timer = Stopwatch.StartNew();

        var oneHashObservations = new Dictionary<string, List<(long Size, uint FileCrc, string File)>>(StringComparer.Ordinal);

        foreach (TextureFileMeta item in targets)
        {
            if (item.HashMode == "no-hash" || item.HashMode == "invalid-hash")
            {
                report.Findings.Add(new TextureSampleFinding
                {
                    File = item.DisplayPath,
                    Severity = "ERROR",
                    Code = "TEXTURE_INVALID_HASH_FILENAME",
                    Message = item.HashMode == "no-hash"
                        ? "The PNG filename has no XUAT hash suffix. XUAT does not register hashed image mappings without a bracketed hash."
                        : "The PNG filename contains an unsupported bracket hash format. XUAT only accepts one hash part or two hash parts separated by one hyphen."
                });
                continue;
            }

            try
            {
                (string currentHash, bool validPng, int width, int height, uint ihdrCrc, uint fileCrc) = ReadAndHash(item);
                report.SampledFiles++;
                report.SampledBytes += item.SizeBytes;

                if (!validPng)
                {
                    report.SampledCorruptPngs++;
                    report.Findings.Add(new TextureSampleFinding
                    {
                        File = item.DisplayPath,
                        Severity = "ERROR",
                        Code = "INVALID_PNG_IHDR",
                        Message = "The PNG signature, IHDR length, or IHDR CRC32 validation failed."
                    });
                }
                else if (width <= 0 || height <= 0)
                {
                    report.SampledCorruptPngs++;
                    report.Findings.Add(new TextureSampleFinding
                    {
                        File = item.DisplayPath,
                        Severity = "ERROR",
                        Code = "INVALID_PNG_DIMENSIONS",
                        Message = "The PNG IHDR dimensions are zero or invalid."
                    });
                }

                if (item.HashMode == "1-hash")
                {
                    report.OneHashFilesChecked++;
                    if (!oneHashObservations.TryGetValue(item.LookupKey, out List<(long Size, uint FileCrc, string File)>? observations))
                    {
                        observations = new List<(long Size, uint FileCrc, string File)>();
                        oneHashObservations[item.LookupKey] = observations;
                    }
                    observations.Add((item.SizeBytes, fileCrc, item.DisplayPath));
                }

                bool isModified = !string.Equals(
                    item.OriginalHash,
                    currentHash,
                    StringComparison.OrdinalIgnoreCase);

                report.HashValidations.Add(new TextureHashValidation
                {
                    File = item.DisplayPath,
                    HashMode = item.HashMode,
                    LookupKey = item.LookupKey,
                    OriginalHash = item.OriginalHash,
                    ComputedXuatHash = currentHash,
                    FileSizeBytes = item.SizeBytes,
                    FileCrc32 = fileCrc.ToString("X8", System.Globalization.CultureInfo.InvariantCulture),
                    IhdrCrc32 = ihdrCrc.ToString("X8", System.Globalization.CultureInfo.InvariantCulture),
                    Width = width,
                    Height = height,
                    IsUnmodified = !isModified,
                    IsPngValid = validPng
                });

                if (isModified)
                {
                    report.SampledModifiedFiles++;
                    report.SampledModifiedBytes += item.SizeBytes;
                    report.SampledHashMismatches++;
                }
                else
                {
                    report.SampledUnmodifiedFiles++;
                    report.SampledUnmodifiedBytes += item.SizeBytes;
                }
            }
            catch (Exception exception)
            {
                report.Errors.Add($"Image read failed ({item.DisplayPath}): {exception.Message}");
            }
        }

        timer.Stop();
        report.HashClassificationAvailable = true;
        report.DiskReadCrcSha1SampleMs = timer.Elapsed.TotalMilliseconds;
        long workingSetAfter = Process.GetCurrentProcess().WorkingSet64;
        report.ActualProcessWorkingSetDeltaMb = Math.Max(0, workingSetAfter - workingSetBefore) / (1024.0 * 1024.0);

        if (report.DiskReadCrcSha1SampleMs > 0)
            report.SampledReadThroughputMbPerSec = report.SampledBytes / (1024.0 * 1024.0) /
                (report.DiskReadCrcSha1SampleMs / 1000.0);

        if (extrapolate && report.SampledFiles > 0)
        {
            double fileRatio = profile.Entries.Count / (double)report.SampledFiles;
            double byteRatio = report.TotalBytes / (double)Math.Max(1, report.SampledBytes);
            report.EstimatedDiskReadCrcSha1Ms = report.DiskReadCrcSha1SampleMs * ((fileRatio * 0.4) + (byteRatio * 0.6));
            report.EstimatedModifiedFiles = (long)Math.Round(report.SampledModifiedFiles * fileRatio);
            report.EstimatedUnmodifiedFiles = Math.Max(0, report.PngCount - report.EstimatedModifiedFiles);
            report.EstimatedModifiedBytes = (long)Math.Round(report.SampledModifiedBytes * byteRatio);
            report.EstimatedUnmodifiedBytes = Math.Max(0, report.TotalBytes - report.EstimatedModifiedBytes);
        }
        else
        {
            report.EstimatedDiskReadCrcSha1Ms = report.DiskReadCrcSha1SampleMs;
            report.EstimatedModifiedFiles = report.SampledModifiedFiles;
            report.EstimatedUnmodifiedFiles = report.SampledUnmodifiedFiles;
            report.EstimatedModifiedBytes = report.SampledModifiedBytes;
            report.EstimatedUnmodifiedBytes = report.SampledUnmodifiedBytes;
        }

        long retained = config.CacheTexturesInMemory
            ? (config.LoadUnmodifiedTextures ? report.TotalBytes : report.EstimatedModifiedBytes)
            : 0L;
        report.EstimatedRetainedMemoryBytes = retained;
        report.PeakTemporaryFileBytes = targets.Count == 0 ? 0 : targets.Max(item => item.SizeBytes);

        report.EstimatedStartupMs = report.EnumerationMs + report.FilenameIndexMs + report.EstimatedDiskReadCrcSha1Ms;

        List<(long Size, uint FileCrc, string File)> allOneHashValues = oneHashObservations.Values
            .SelectMany(values => values)
            .ToList();
        if (allOneHashValues.Count > 0)
        {
            report.OneHashMinSizeBytes = allOneHashValues.Min(value => value.Size);
            report.OneHashMaxSizeBytes = allOneHashValues.Max(value => value.Size);
            report.OneHashAverageSizeBytes = allOneHashValues.Average(value => value.Size);
        }

        foreach (var pair in oneHashObservations)
        {
            var values = pair.Value;
            if (values.Count > 1 && values.Select(value => (value.Size, value.FileCrc)).Distinct().Count() > 1)
            {
                report.Findings.Add(new TextureSampleFinding
                {
                    File = string.Join(" | ", values.Select(value => value.File)),
                    Severity = "WARNING",
                    Code = "DUPLICATE_ONE_HASH_METADATA_MISMATCH",
                    Message = "Files share the same one-hash lookup key but have different file sizes or whole-file CRC32 values."
                });
            }
        }

        report.IoMode = extrapolate ? "sample (extrapolated)" : "full";
        return report;
    }

    private static (string Hash, bool ValidPng, int Width, int Height, uint IhdrCrc, uint FileCrc) ReadAndHash(TextureFileMeta item)
    {
        byte[] bytes;
        if (item.IsZipEntry)
        {
            using ZipArchive archive = ZipFile.OpenRead(item.Path);
            ZipArchiveEntry? entry = archive.GetEntry(item.ZipEntryName);
            if (entry is null)
                throw new FileNotFoundException($"ZIP entry not found: {item.ZipEntryName}");

            using Stream source = entry.Open();
            using var memory = new MemoryStream();
            source.CopyTo(memory);
            bytes = memory.ToArray();
        }
        else
        {
            bytes = File.ReadAllBytes(item.Path);
        }

        bool validPng = TryReadPngIhdr(bytes, out int width, out int height, out uint crc);
        byte[] digest = SHA1.HashData(bytes);
        string hash = Convert.ToHexString(digest.AsSpan(0, 5));
        uint fileCrc = ComputeCrc32(bytes);
        return (hash, validPng, width, height, crc, fileCrc);
    }

    private static bool TryReadPngIhdr(byte[] bytes, out int width, out int height, out uint crc)
    {
        width = 0;
        height = 0;
        crc = 0;

        ReadOnlySpan<byte> signature = new byte[] { 137, 80, 78, 71, 13, 10, 26, 10 };
        if (bytes.Length < 33 || !bytes.AsSpan(0, 8).SequenceEqual(signature))
            return false;

        uint length = ReadUInt32BigEndian(bytes, 8);
        if (length != 13 ||
            bytes[12] != (byte)'I' ||
            bytes[13] != (byte)'H' ||
            bytes[14] != (byte)'D' ||
            bytes[15] != (byte)'R')
            return false;

        width = checked((int)ReadUInt32BigEndian(bytes, 16));
        height = checked((int)ReadUInt32BigEndian(bytes, 20));
        uint expected = ReadUInt32BigEndian(bytes, 29);
        crc = ComputeCrc32(bytes.AsSpan(12, 17));
        return expected == crc;
    }

    private static uint ReadUInt32BigEndian(byte[] bytes, int offset)
    {
        return ((uint)bytes[offset] << 24) |
               ((uint)bytes[offset + 1] << 16) |
               ((uint)bytes[offset + 2] << 8) |
               bytes[offset + 3];
    }

    private static uint ComputeCrc32(ReadOnlySpan<byte> data)
    {
        uint crc = 0xFFFFFFFF;
        foreach (byte value in data)
        {
            crc ^= value;
            for (int bit = 0; bit < 8; bit++)
            {
                uint mask = (uint)-(int)(crc & 1);
                crc = (crc >> 1) ^ (0xEDB88320 & mask);
            }
        }

        return ~crc;
    }
}
