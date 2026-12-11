param(
    [string]$Build = 'D:\HA1\PJ1_build_v3\dist',
    [string]$Target = 'D:\HA1\PJ1\dist\v3.0.0',
    [string]$OpenScadFrom = 'D:\HA1\PJ1\dist\v2.2.8\OpenSCAD'
)
$ErrorActionPreference = 'Stop'
if (-not (Test-Path ($Build + '\StampGen.exe'))) { throw 'built exe missing' }
if (Test-Path $Target) { throw ('target already exists: ' + $Target) }
New-Item -ItemType Directory -Path $Target | Out-Null
foreach ($f in @('StampGen.exe', 'stampgen-cli.exe', 'README.md', 'CHANGELOG.md', (Get-ChildItem ($Build + '\*.txt') | Select-Object -First 1).Name)) {
    Copy-Item ($Build + '\' + $f) $Target -Force
}
if (Test-Path $OpenScadFrom) {
    Copy-Item -Recurse -Force $OpenScadFrom ($Target + '\OpenSCAD')
    Write-Output 'OpenSCAD copied from v2.2.8 (same 2021.01 build)'
} else {
    Write-Output 'WARN: v2.2.8 OpenSCAD not found'
}
Write-Output '--- deployed ---'
Get-ChildItem $Target | ForEach-Object { $_.Name + '  ' + $_.Length }
Write-Output '--- v2.2.8 untouched ---'
Get-ChildItem 'D:\HA1\PJ1\dist\v2.2.8' | ForEach-Object { $_.Name + '  ' + $_.Length + '  ' + $_.LastWriteTime }
