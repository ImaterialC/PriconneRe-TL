<#
.SYNOPSIS
    Non-destructive local benchmark and sample generator for pngquant (8-bit PNG with tRNS alpha).
.EXAMPLE
    # Quick sample test (2 representative files per texture plugin path)
    pwsh -File .\.github\scripts\test_pngquant_local.ps1 -SampleOnly

    # Full benchmark across all translation textures (does not modify src/)
    pwsh -File .\.github\scripts\test_pngquant_local.ps1

    # Full benchmark excluding Atlas folders
    pwsh -File .\.github\scripts\test_pngquant_local.ps1 -ExcludeAtlases
#>
param(
    [string] $SourceRoot   = '.\src\BepInEx\Translation\en',
    [string] $OutputRoot   = '',
    [string] $Quality      = '75-95',
    [int]    $Speed        = 3,
    [switch] $SampleOnly,
    [switch] $ExcludeAtlases,
    [string] $PngquantPath = ''
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
$ProgressPreference = 'SilentlyContinue'

if ([string]::IsNullOrWhiteSpace($OutputRoot)) {
    $OutputRoot = Join-Path ([System.IO.Path]::GetTempPath()) 'PriconneRe-TL-pngquant-test'
}

function Resolve-Pngquant {
    param([string] $CustomPath)
    if ($CustomPath -and (Test-Path -LiteralPath $CustomPath)) {
        return (Resolve-Path -LiteralPath $CustomPath).Path
    }
    $cmd = Get-Command pngquant -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }

    $localBinDir = Join-Path ([System.IO.Path]::GetTempPath()) 'PriconneRe-TL-pngquant-bin'
    $existing = Get-ChildItem -LiteralPath $localBinDir -Filter 'pngquant.exe' -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($existing) { return $existing.FullName }

    Write-Host 'pngquant not found in PATH; downloading pngquant-windows.zip...' -ForegroundColor Cyan
    New-Item -ItemType Directory -Path $localBinDir -Force | Out-Null
    $zipTmp = Join-Path $localBinDir 'pngquant-windows.zip'
    Invoke-WebRequest -Uri 'https://pngquant.org/pngquant-windows.zip' -OutFile $zipTmp -TimeoutSec 60
    Expand-Archive -LiteralPath $zipTmp -DestinationPath $localBinDir -Force
    $found = Get-ChildItem -LiteralPath $localBinDir -Filter 'pngquant.exe' -Recurse | Select-Object -First 1
    if (-not $found) { throw 'pngquant.exe was not found inside the downloaded archive.' }
    return $found.FullName
}

$exe = Resolve-Pngquant -CustomPath $PngquantPath
Write-Host "Using pngquant: $exe" -ForegroundColor Green

$srcAbs = (Resolve-Path -LiteralPath $SourceRoot).Path
if (Test-Path -LiteralPath $OutputRoot) { Remove-Item -LiteralPath $OutputRoot -Recurse -Force }
New-Item -ItemType Directory -Path $OutputRoot -Force | Out-Null
$outAbs = (Resolve-Path -LiteralPath $OutputRoot).Path

$skipRegex  = '(?i)(^|\\)(New folder|\[Dump\]|Template)(\\|$)'
$atlasRegex = '(?i)(^|\\)(Other\\atlases|Texture\\Atlas)(\\|$)'

$allPngs = @(Get-ChildItem -LiteralPath $srcAbs -Filter '*.png' -File -Recurse | Where-Object {
    $rel = $_.FullName.Substring($srcAbs.Length).TrimStart('\')
    if ($rel -match $skipRegex) { return $false }
    if ($ExcludeAtlases -and ($rel -match $atlasRegex)) { return $false }
    return $true
})

if ($SampleOnly) {
    $sXuat  = @($allPngs | Where-Object { $_.FullName -like '*\Texture\*' -and $_.FullName -notlike '*\Texture\Atlas\*' } | Sort-Object Length -Descending | Select-Object -First 2)
    $sAlpha = @($allPngs | Where-Object { $_.FullName -like '*\Other\Alpha\*' }   | Sort-Object Length -Descending | Select-Object -First 2)
    $sAtlas = @($allPngs | Where-Object { $_.FullName -like '*\Other\atlases\*' } | Sort-Object Length -Descending | Select-Object -First 2)
    $targets = @($sXuat + $sAlpha + $sAtlas | Where-Object { $null -ne $_ })
} else {
    $targets = $allPngs
}

if ($targets.Count -eq 0) {
    Write-Host "No matching PNG files found under $srcAbs." -ForegroundColor Yellow
    return
}

Write-Host "Processing $($targets.Count) PNG file(s) (Quality=$Quality, Speed=$Speed, ExcludeAtlases=$ExcludeAtlases)..." -ForegroundColor Cyan
$sw = [System.Diagnostics.Stopwatch]::StartNew()
$threads = [Math]::Max(2, [Environment]::ProcessorCount)

$results = @($targets | ForEach-Object -ThrottleLimit $threads -Parallel {
    $ErrorActionPreference = 'Stop'
    $PSNativeCommandUseErrorActionPreference = $false

    $file    = $_
    $srcBase = $using:srcAbs
    $outBase = $using:outAbs
    $pqExe   = $using:exe
    $qual    = $using:Quality
    $spd     = $using:Speed

    $rel  = $file.FullName.Substring($srcBase.Length).TrimStart('\')
    $dest = Join-Path $outBase $rel
    $dir  = [System.IO.Path]::GetDirectoryName($dest)
    if (-not [System.IO.Directory]::Exists($dir)) {
        [void][System.IO.Directory]::CreateDirectory($dir)
    }

    $bucket = if ($rel -match '(?i)^Other\\atlases\\') { 'PriconneTLFixup (Other/atlases)' }
              elseif ($rel -match '(?i)^Other\\Alpha\\') { 'AlphaSwap (Other/Alpha)' }
              elseif ($rel -match '(?i)^Texture\\Atlas\\') { 'XUAT (Texture/Atlas)' }
              elseif ($rel -match '(?i)^Texture\\ForAMD\\') { 'XUAT (Texture/ForAMD)' }
              else { 'XUAT (Texture)' }

    $beforeBytes = $file.Length
    & $pqExe "--quality=$qual" "--speed=$spd" '--strip' '--skip-if-larger' '--force' '--output' $dest '--' $file.FullName 2>$null
    $code = $LASTEXITCODE

    if ($code -eq 0 -and [System.IO.File]::Exists($dest)) {
        $afterBytes = ([System.IO.FileInfo]::new($dest)).Length
        $status = 'Converted'
    } elseif ($code -eq 98 -or $code -eq 99) {
        [System.IO.File]::Copy($file.FullName, $dest, $true)
        $afterBytes = $beforeBytes
        $status = if ($code -eq 98) { 'Skipped (Larger)' } else { 'Skipped (Quality)' }
    } else {
        [System.IO.File]::Copy($file.FullName, $dest, $true)
        $afterBytes = $beforeBytes
        $status = "Error ($code)"
    }

    [PSCustomObject]@{
        Bucket      = $bucket
        RelPath     = $rel
        Status      = $status
        BeforeBytes = $beforeBytes
        AfterBytes  = $afterBytes
    }
})

$sw.Stop()

Write-Host "`n=== BENCHMARK RESULTS ($([Math]::Round($sw.Elapsed.TotalSeconds, 1))s) ===" -ForegroundColor Yellow
$summary = $results | Group-Object Bucket | ForEach-Object {
    $b = ($_.Group | Measure-Object -Property BeforeBytes -Sum).Sum
    $a = ($_.Group | Measure-Object -Property AfterBytes  -Sum).Sum
    $conv = @($_.Group | Where-Object { $_.Status -eq 'Converted' }).Count
    $skip = @($_.Group | Where-Object { $_.Status -like 'Skipped*' }).Count
    $err  = @($_.Group | Where-Object { $_.Status -like 'Error*' }).Count
    [PSCustomObject]@{
        PluginFolder = $_.Name
        Files        = $_.Count
        Converted    = $conv
        Skipped      = $skip
        Errors       = $err
        BeforeMB     = [Math]::Round($b / 1MB, 2)
        AfterMB      = [Math]::Round($a / 1MB, 2)
        SavedPct     = if ($b -gt 0) { [Math]::Round((1 - ($a / $b)) * 100, 1) } else { 0 }
    }
}
$summary | Format-Table -AutoSize

$totBefore = ($results | Measure-Object -Property BeforeBytes -Sum).Sum
$totAfter  = ($results | Measure-Object -Property AfterBytes  -Sum).Sum
$totPct    = if ($totBefore -gt 0) { [Math]::Round((1 - ($totAfter / $totBefore)) * 100, 1) } else { 0 }
Write-Host ("TOTAL: {0:N2} MB -> {1:N2} MB (saved {2:N1}%)" -f ($totBefore / 1MB), ($totAfter / 1MB), $totPct) -ForegroundColor Green
Write-Host "Output directory: $outAbs" -ForegroundColor Cyan
