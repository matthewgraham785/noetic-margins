# Run from PowerShell after downloading the six archives listed in Qt-sources.txt.
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$manifest = Join-Path $root 'assets/licenses/Qt-sources.txt'
$entries = Select-String -Path $manifest -Pattern '^([A-Fa-f0-9]{64})  ([\w.-]+\.tar\.xz)$'
if ($entries.Count -ne 6) { throw 'Review the Qt source manifest before packaging.' }
$files = foreach ($entry in $entries) {
    $name = $entry.Matches[0].Groups[2].Value
    $path = Join-Path $root "build/qt-sources/$name"
    if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $entry.Matches[0].Groups[1].Value) {
        throw "Checksum mismatch: $name"
    }
    $path
}
$files += $manifest
$files += Join-Path $PSScriptRoot 'QT-SOURCE-REVIEW.md'
$out = Join-Path $root 'dist/source-review'
New-Item -ItemType Directory -Path $out -Force | Out-Null
$zip = Join-Path $out 'Noetic-Margins-Preview-2-Qt-sources.zip'
Compress-Archive -LiteralPath $files -DestinationPath $zip -CompressionLevel NoCompression -Force
Get-FileHash -LiteralPath $zip -Algorithm SHA256
