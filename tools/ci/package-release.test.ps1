$ErrorActionPreference = 'Stop'

$root = Join-Path ([IO.Path]::GetTempPath()) ("trans-silver-package-test-" + [Guid]::NewGuid().ToString('N'))
$work = Join-Path $root 'Work'
$zip = Join-Path $root 'release.zip'
$script = Join-Path $PSScriptRoot 'package-release.ps1'

try {
  New-Item -ItemType Directory -Force -Path (Join-Path $work 'nested') | Out-Null
  New-Item -ItemType Directory -Force -Path (Join-Path $root 'tools'), (Join-Path $root '.git') | Out-Null
  Set-Content -Path (Join-Path $work 'nested/data.json') -Value '{"dataList":[]}' -Encoding utf8
  Set-Content -Path (Join-Path $work 'vi.ttf') -Value '' -Encoding utf8
  Set-Content -Path (Join-Path $work 'vi2.ttf') -Value '' -Encoding utf8
  Set-Content -Path (Join-Path $root 'tools/excluded.txt') -Value 'excluded' -Encoding utf8
  Set-Content -Path (Join-Path $root '.git/excluded.txt') -Value 'excluded' -Encoding utf8

  & $script -Version 'SP_V151226_By_AI' -OutFile $zip -WorkDir $work

  Add-Type -AssemblyName System.IO.Compression.FileSystem
  $archive = [IO.Compression.ZipFile]::OpenRead($zip)
  try {
    $entries = @($archive.Entries)
    if ($entries.Count -ne 3) { throw "Expected 3 entries, got $($entries.Count)" }
    foreach ($entry in $entries) {
      if (-not $entry.FullName.StartsWith('SP_V151226_By_AI/')) { throw "Wrong root: $($entry.FullName)" }
      if ($entry.FullName.Contains('\')) { throw "Backslash found: $($entry.FullName)" }
      if ($entry.FullName.StartsWith('tools/') -or $entry.FullName.StartsWith('.git/')) { throw "Excluded path found: $($entry.FullName)" }
    }
  } finally {
    $archive.Dispose()
  }

  $rejected = $false
  try {
    & $script -Version 'invalid-version' -OutFile (Join-Path $root 'invalid.zip') -WorkDir $work
  } catch {
    $rejected = $true
  }
  if (-not $rejected) { throw 'Invalid version was accepted' }

  Write-Host 'PASS: package-release creates the correct archive and rejects invalid versions'
} finally {
  if (Test-Path $root) { Remove-Item -Recurse -Force $root }
}
