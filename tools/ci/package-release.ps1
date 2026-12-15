[CmdletBinding()]
param(
  [Parameter(Mandatory = $true)]
  [string]$Version,

  [Parameter(Mandatory = $true)]
  [string]$OutFile,

  [string]$WorkDir
)

$ErrorActionPreference = 'Stop'

if ($Version -notmatch '^SP_V[0-9]{6}_By_AI$') {
  throw "Invalid release version '$Version'. Expected SP_Vddmmyy_By_AI."
}

$repo = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
if (-not $WorkDir) { $WorkDir = Join-Path $repo 'work' }
$work = (Resolve-Path $WorkDir).Path
$files = @(Get-ChildItem -Recurse -File $work | Where-Object Name -ne '.gitkeep' | Sort-Object FullName)
if ($files.Count -eq 0) { throw "No files found in $work" }

$outDir = Split-Path -Parent $OutFile
if ($outDir) { New-Item -ItemType Directory -Force -Path $outDir | Out-Null }

Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem

$stream = [IO.File]::Open($OutFile, [IO.FileMode]::Create)
$archive = [IO.Compression.ZipArchive]::new($stream, [IO.Compression.ZipArchiveMode]::Create)
try {
  foreach ($file in $files) {
    $relative = [IO.Path]::GetRelativePath($work, $file.FullName).Replace('\', '/')
    if ($relative.StartsWith('../') -or $relative.StartsWith('/')) {
      throw "File is outside Work: $($file.FullName)"
    }
    $entryName = "$Version/$relative"
    [IO.Compression.ZipFileExtensions]::CreateEntryFromFile($archive, $file.FullName, $entryName, [IO.Compression.CompressionLevel]::Optimal) | Out-Null
  }
} finally {
  $archive.Dispose()
  $stream.Dispose()
}

Write-Host "Created $OutFile with $($files.Count) files under $Version/"
