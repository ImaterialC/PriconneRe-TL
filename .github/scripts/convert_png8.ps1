# ============================================================================
# convert_png8.ps1 - In-place parallel PNG-32 -> PNG-8 (tRNS) converter
# ============================================================================
param(
    [string] $TargetDir   = '.\src\BepInEx\Translation\en',
    [string] $Quality     = '75-95',
    [int]    $Speed       = 3,
    [switch] $ExcludeAtlases,
    [string] $PngquantExe = 'pngquant'
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false

if (-not (Test-Path -LiteralPath $TargetDir)) {
    throw "Target directory not found: $TargetDir"
}

$cmd = Get-Command $PngquantExe -ErrorAction SilentlyContinue
if (-not $cmd) {
    throw "pngquant executable not found: $PngquantExe"
}
$resolvedExe = $cmd.Source

$rootAbs    = (Resolve-Path -LiteralPath $TargetDir).Path
$skipRegex  = '(?i)(^|\\)(New folder|\[Dump\]|Template)(\\|$)'
$atlasRegex = '(?i)(^|\\)(Other\\atlases|Texture\\Atlas)(\\|$)'

$pngFiles = @(Get-ChildItem -LiteralPath $rootAbs -Filter '*.png' -File -Recurse | Where-Object {
    $rel = $_.FullName.Substring($rootAbs.Length).TrimStart('\')
    if ($rel -match $skipRegex) { return $false }
    if ($ExcludeAtlases -and ($rel -match $atlasRegex)) { return $false }
    return $true
})

if ($pngFiles.Count -eq 0) {
    Write-Host "No PNG files found under $rootAbs; skipping conversion."
    return
}

Write-Host "Converting $($pngFiles.Count) PNG file(s) to 8-bit (quality=$Quality, speed=$Speed, excludeAtlases=$ExcludeAtlases)..."
$sw = [System.Diagnostics.Stopwatch]::StartNew()
$threads = [Math]::Max(2, [Environment]::ProcessorCount)

$stats = @($pngFiles | ForEach-Object -ThrottleLimit $threads -Parallel {
    $ErrorActionPreference = 'Stop'
    $PSNativeCommandUseErrorActionPreference = $false

    $file  = $_
    $pqExe = $using:resolvedExe
    $qual  = $using:Quality
    $spd   = $using:Speed

    $srcPath = $file.FullName
    $tmpPath = "$srcPath.q8.tmp"
    $before  = $file.Length

    if ([System.IO.File]::Exists($tmpPath)) {
        [System.IO.File]::Delete($tmpPath)
    }

    & $pqExe "--quality=$qual" "--speed=$spd" '--strip' '--skip-if-larger' '--force' '--output' $tmpPath '--' $srcPath 2>$null
    $code = $LASTEXITCODE

    if ($code -eq 0 -and [System.IO.File]::Exists($tmpPath)) {
        $after = ([System.IO.FileInfo]::new($tmpPath)).Length
        if ($after -gt 0 -and $after -lt $before) {
            [System.IO.File]::Move($tmpPath, $srcPath, $true)
            return [PSCustomObject]@{ Status = 'Converted'; Before = $before; After = $after }
        }
        [System.IO.File]::Delete($tmpPath)
        return [PSCustomObject]@{ Status = 'Skipped'; Before = $before; After = $before }
    }

    if ([System.IO.File]::Exists($tmpPath)) {
        [System.IO.File]::Delete($tmpPath)
    }

    if ($code -eq 98 -or $code -eq 99) {
        return [PSCustomObject]@{ Status = 'Skipped'; Before = $before; After = $before }
    }

    return [PSCustomObject]@{ Status = "Error:$code"; Before = $before; After = $before }
})

$sw.Stop()

$converted = @($stats | Where-Object { $_.Status -eq 'Converted' }).Count
$skipped   = @($stats | Where-Object { $_.Status -eq 'Skipped' }).Count
$errors    = @($stats | Where-Object { $_.Status -like 'Error:*' })
$totBefore = ($stats | Measure-Object -Property Before -Sum).Sum
$totAfter  = ($stats | Measure-Object -Property After  -Sum).Sum
if ($null -eq $totBefore) { $totBefore = 0 }
if ($null -eq $totAfter)  { $totAfter  = 0 }
$savedPct  = if ($totBefore -gt 0) { [Math]::Round((1 - ($totAfter / $totBefore)) * 100, 1) } else { 0 }

Write-Host ("PNG-8 conversion completed in {0:N1}s: {1} converted, {2} kept 32-bit, {3} errors." -f $sw.Elapsed.TotalSeconds, $converted, $skipped, $errors.Count)
Write-Host ("PNG total size: {0:N2} MB -> {1:N2} MB (saved {2:N1}%)" -f ($totBefore / 1MB), ($totAfter / 1MB), $savedPct)

if ($errors.Count -gt 0) {
    Write-Warning "$($errors.Count) file(s) failed pngquant and were kept as 32-bit originals."
}
