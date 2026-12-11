param(
    [string]$Zip = 'D:\HA1\build_src_v3.zip',
    [string]$Work = 'D:\HA1\PJ1_build_v3',
    [string]$Pj = 'D:\HA1\PJ1',
    [string]$Py = 'D:\HA1\PJ1\.venv313\Scripts\python.exe',
    [string]$OpenScadSrc = 'D:\HA1\PJ1\OpenSCAD'
)

# PyInstaller writes progress to stderr; keep Continue and judge by $LASTEXITCODE
$ErrorActionPreference = 'Continue'

# ---- 1) backup existing src ----
$bk = Join-Path $Pj '_backup'
if (-not (Test-Path $bk)) { New-Item -ItemType Directory -Path $bk | Out-Null }
$stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$bkZip = Join-Path $bk ('src_before_sync_' + $stamp + '.zip')
Compress-Archive -Path (Join-Path $Pj 'src') -DestinationPath $bkZip -Force
$zi = Get-Item $bkZip
Write-Output ('BACKUP ' + $zi.FullName + ' ' + $zi.Length + ' bytes')
Add-Type -AssemblyName System.IO.Compression.FileSystem
$za = [System.IO.Compression.ZipFile]::OpenRead($bkZip)
Write-Output ('BACKUP_ENTRIES ' + $za.Entries.Count)
$za.Dispose()

# ---- 2) unpack build tree (clean copy of git HEAD) ----
if (Test-Path $Work) { Remove-Item -Recurse -Force $Work }
Expand-Archive -Path $Zip -DestinationPath $Work -Force
Write-Output ('EXTRACT ' + $Work)
if (Test-Path (Join-Path $OpenScadSrc 'openscad.exe')) {
    Copy-Item -Recurse -Force $OpenScadSrc (Join-Path $Work 'OpenSCAD')
    Write-Output 'OPENSCAD_COPIED'
} else {
    Write-Output 'WARN_OPENSCAD_MISSING'
}

# ---- 3) sync work -> PJ1 (copy only, never delete) ----
foreach ($d in @('src', 'scad', 'fonts', 'tools')) {
    robocopy (Join-Path $Work $d) (Join-Path $Pj $d) /E /NFL /NDL /NJH /NJS /NP | Out-Null
    Write-Output ('SYNC ' + $d + ' rc=' + $LASTEXITCODE)
}
Get-ChildItem (Join-Path $Pj 'src\stampgen') -Filter *.py | ForEach-Object {
    'PJ1_SRC ' + $_.Name + ' ' + $_.Length + ' ' + $_.LastWriteTime.ToString('HH:mm:ss')
}

# ---- 4) package exactly PJ1 live source: mirror PJ1 back into work tree ----
foreach ($d in @('src', 'scad', 'fonts', 'tools')) {
    robocopy (Join-Path $Pj $d) (Join-Path $Work $d) /E /NFL /NDL /NJH /NJS /NP | Out-Null
    Write-Output ('REFRESH ' + $d + ' rc=' + $LASTEXITCODE)
}

# ---- 5) build with .venv313 ----
Push-Location $Work
try {
    Write-Output '--- build ---'
    & $Py 'tools\build.py' 2>&1 | Tee-Object -FilePath 'build.log' | Select-Object -Last 12
    Write-Output ('BUILD_EXIT ' + $LASTEXITCODE)
    if ($LASTEXITCODE -eq 0) {
        Write-Output '--- verify ---'
        & $Py 'tools\verify_build.py' 2>&1 | Tee-Object -FilePath 'verify.log' | Select-Object -Last 20
        Write-Output ('VERIFY_EXIT ' + $LASTEXITCODE)
    }
    Write-Output '--- dist ---'
    Get-ChildItem (Join-Path $Work 'dist') | ForEach-Object { 'DISTFILE ' + $_.Name + ' ' + $_.Length }
    $cli = Join-Path $Work 'dist\stampgen-cli.exe'
    if (Test-Path $cli) {
        $ver = & $cli --version 2>&1
        Write-Output ('CLI_VERSION ' + ($ver -join ' '))
        Write-Output ('CLI_VERSION_EXIT ' + $LASTEXITCODE)
    }
} finally {
    Pop-Location
}
Write-Output 'STEP_DONE'
