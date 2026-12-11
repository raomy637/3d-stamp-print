# 在 3D 打印电脑上构建 v3.0.0（不影响 D:\HA1\PJ1 现有内容）
# 用法：powershell -NoProfile -ExecutionPolicy Bypass -File D:\HA1\build_v3.ps1
param(
    [string]$Zip = 'D:\HA1\build_src_v3.zip',
    [string]$Dir = 'D:\HA1\PJ1_build_v3',
    [string]$Py  = 'D:\HA1\PJ1\.venv313\Scripts\python.exe',
    [string]$OpenScadSrc = 'D:\HA1\PJ1\OpenSCAD'
)

# PyInstaller / pip 都往 stderr 写进度；$ErrorActionPreference='Stop' 会把 stderr
# 当成终止性错误，所以这里保持 Continue，成败一律看 $LASTEXITCODE
$ErrorActionPreference = 'Continue'

if (Test-Path $Dir) { Remove-Item -Recurse -Force $Dir }
Expand-Archive -Path $Zip -DestinationPath $Dir -Force
Write-Output "extracted to $Dir"

if (Test-Path (Join-Path $OpenScadSrc 'openscad.exe')) {
    Copy-Item -Recurse -Force $OpenScadSrc (Join-Path $Dir 'OpenSCAD')
    Write-Output "OpenSCAD copied"
} else {
    Write-Output "WARN: OpenSCAD not found at $OpenScadSrc"
}

Push-Location $Dir
try {
    Write-Output '--- build ---'
    & $Py 'tools\build.py' 2>&1 | Tee-Object -FilePath 'build.log'
    $code = $LASTEXITCODE
    Write-Output "build exit=$code"

    if ($code -eq 0) {
        Write-Output '--- verify ---'
        & $Py 'tools\verify_build.py' 2>&1 | Tee-Object -FilePath 'verify.log'
        Write-Output "verify exit=$LASTEXITCODE"
    }
    Write-Output '--- dist ---'
    Get-ChildItem (Join-Path $Dir 'dist') | ForEach-Object { $_.Name }
} finally {
    Pop-Location
}
