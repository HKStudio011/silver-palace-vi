$ErrorActionPreference = 'Stop'

$repo = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$work = (Resolve-Path (Join-Path $repo 'Work')).Path
$manifestPath = Join-Path $work 'manifest.json'
$manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json

if ($manifest.version -notmatch '^SP_V[0-9]{6}_By_AI$') {
  throw "Invalid release version '$($manifest.version)'"
}
if (@($manifest.pak_files).Count -ne 2) { throw 'Expected exactly two PAK entries in manifest.json' }

$expected = @($manifest.pak_files | ForEach-Object { $_.path } | Sort-Object)
$actual = @(Get-ChildItem -LiteralPath $work -Filter '*.pak' | Select-Object -ExpandProperty Name | Sort-Object)
if (Compare-Object $expected $actual) { throw "PAK file list differs from manifest: $actual" }

foreach ($record in $manifest.pak_files) {
  $path = Join-Path $work $record.path
  $file = Get-Item -LiteralPath $path
  if ($file.Length -ne $record.bytes) { throw "Size mismatch for $($record.path)" }
  $hash = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()
  if ($hash -ne $record.sha256.ToLowerInvariant()) { throw "SHA-256 mismatch for $($record.path)" }
}

$readme = Get-Content -LiteralPath (Join-Path $work 'README.md') -Raw
if (-not $readme.Contains('Cách cài đặt') -or -not $readme.Contains('Cách gỡ cài đặt')) {
  throw 'README is missing install or uninstall instructions'
}

Write-Host 'PASS: release manifest, PAK hashes and README validated'
