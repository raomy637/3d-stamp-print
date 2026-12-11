param(
    [string]$Build = 'D:\HA1\PJ1_build_v3\dist',
    [string]$Target = 'D:\HA1\PJ1\dist\v3.0.0',
    [string]$V228 = 'D:\HA1\PJ1\dist\v2.2.8'
)
$ErrorActionPreference = 'Stop'
if (-not (Test-Path (Join-Path $Build 'StampGen.exe'))) { throw 'built exe missing' }

Write-Output '--- v2.2.8 BEFORE ---'
Get-ChildItem $V228 -Recurse -File | ForEach-Object {
    'V228 ' + $_.FullName + ' ' + $_.Length + ' ' + $_.LastWriteTime.ToString('yyyy-MM-dd HH:mm:ss')
}

if (-not (Test-Path $Target)) { New-Item -ItemType Directory -Path $Target | Out-Null }
$txt = (Get-ChildItem (Join-Path $Build '*.txt') | Select-Object -First 1).Name
foreach ($f in @('StampGen.exe', 'stampgen-cli.exe', 'README.md', 'CHANGELOG.md', $txt)) {
    Copy-Item (Join-Path $Build $f) (Join-Path $Target $f) -Force
    Write-Output ('COPIED ' + $f)
}

Write-Output '--- target contents ---'
Get-ChildItem $Target | ForEach-Object {
    $size = if ($_.PSIsContainer) { '<dir>' } else { [string]$_.Length }
    'V3 ' + $_.Name + ' ' + $size
}
$cli = Join-Path $Target 'stampgen-cli.exe'
$ver = & $cli --version 2>&1
Write-Output ('TARGET_VERSION ' + ($ver -join ' '))
Write-Output ('TARGET_VERSION_EXIT ' + $LASTEXITCODE)

Write-Output '--- v2.2.8 AFTER ---'
Get-ChildItem $V228 -Recurse -File | ForEach-Object {
    'V228 ' + $_.FullName + ' ' + $_.Length + ' ' + $_.LastWriteTime.ToString('yyyy-MM-dd HH:mm:ss')
}
Write-Output '--- dist root ---'
Get-ChildItem 'D:\HA1\PJ1\dist' | ForEach-Object {
    $size = if ($_.PSIsContainer) { '<dir>' } else { [string]$_.Length }
    'DIST ' + $_.Name + ' ' + $size
}
Write-Output 'DEPLOY_DONE'
