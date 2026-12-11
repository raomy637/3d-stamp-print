param(
    [string]$Dir = 'D:\HA1\PJ1_build_v3',
    [string]$Py = 'D:\HA1\PJ1\.venv313\Scripts\python.exe',
    [string]$Out = 'D:\HA1\PJ1_build_v3\smoke_out.txt',
    [int]$WaitSec = 150
)
$ErrorActionPreference = 'Continue'
$task = 'StampSmokeV3'
Remove-Item $Out -ErrorAction SilentlyContinue
$cmd = 'cmd.exe /c cd /d ' + $Dir + ' && ' + $Py + ' tools\gui_smoke.py --exe dist\StampGen.exe --keep > ' + $Out + ' 2>&1 & echo DONE_EXIT_%ERRORLEVEL% >> ' + $Out
schtasks /Create /TN $task /TR $cmd /SC ONCE /ST 23:59 /RL HIGHEST /IT /F | Out-Null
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
    Write-Output '--- smoke output ---'
    [System.IO.File]::ReadAllText($Out, [System.Text.Encoding]::GetEncoding(936))
} else {
    Write-Output 'NO_OUTPUT'
}
schtasks /Delete /TN $task /F | Out-Null
Get-ChildItem ($Dir + '\gui_smoke*.png') -ErrorAction SilentlyContinue | ForEach-Object { $_.Name + '  ' + $_.Length }
