param(
    [string]$Py = 'D:\HA1\PJ1\.venv313\Scripts\python.exe',
    [string]$Script = 'D:\HA1\PJ1_build_v3\tools\gui_shot_multi.py',
    [string]$Exe = 'D:\HA1\PJ1\dist\v3.0.0\StampGen.exe',
    [string]$AppData = 'D:\HA1\pj1_test\appdata',
    [string]$Shot = 'D:\HA1\pj1_test\shot_single.png',
    [string]$Cards = '',
    [string]$Tab = '',
    [string]$Click = '',
    [string]$Out = 'D:\HA1\pj1_test\gui_shot.log',
    [int]$WaitSec = 180
)
$ErrorActionPreference = 'Continue'
$task = 'StampGuiShotV3'
if (Test-Path $Out) { Remove-Item $Out -Force }

$argline = '--exe "' + $Exe + '" --appdata "' + $AppData + '" --shot "' + $Shot + '" --keep'
if ($Cards -ne '') { $argline += ' --cards "' + $Cards + '"' }
if ($Tab -ne '') { $argline += ' --tab ' + $Tab }
if ($Click -ne '') { $argline += ' --click ' + $Click }

# schtasks /TR is limited to 261 chars, so the real command lives in a .cmd file
$cmdFile = 'D:\HA1\pj1_test\run_gui_shot.cmd'
$lines = @(
    '@echo off',
    ('"' + $Py + '" "' + $Script + '" ' + $argline + ' > "' + $Out + '" 2>&1'),
    'echo DONE_EXIT_%ERRORLEVEL% >> "' + $Out + '"'
)
Set-Content -Path $cmdFile -Value $lines -Encoding ascii

schtasks /Create /TN $task /TR ('cmd.exe /c ' + $cmdFile) /SC ONCE /ST 23:59 /RL HIGHEST /IT /F | Out-Null
schtasks /Run /TN $task | Out-Null
$deadline = (Get-Date).AddSeconds($WaitSec)
while ((Get-Date) -lt $deadline) {
    Start-Sleep -Seconds 3
    if (Test-Path $Out) {
        $text = [System.IO.File]::ReadAllText($Out, [System.Text.Encoding]::GetEncoding(936))
        if ($text -match 'DONE_EXIT_') { break }
    }
}
if (Test-Path $Out) {
    Write-Output '--- gui shot log ---'
    [System.IO.File]::ReadAllText($Out, [System.Text.Encoding]::GetEncoding(936))
} else {
    Write-Output 'NO_OUTPUT'
}
schtasks /Delete /TN $task /F | Out-Null
