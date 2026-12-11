param(
    [string]$CmdFile = 'D:\HA1\cards_probe.cmd',
    [string]$Task = 'StampGuiProbeV3',
    [string]$Log = 'D:\HA1\cards_probe.log',
    [int]$WaitSec = 180
)
$ErrorActionPreference = 'Continue'
if (Test-Path $Log) { Remove-Item $Log -Force }
schtasks /Create /TN $Task /TR ('cmd.exe /c ' + $CmdFile) /SC ONCE /ST 23:59 /RL HIGHEST /IT /F | Out-Null
schtasks /Run /TN $Task | Out-Null
$deadline = (Get-Date).AddSeconds($WaitSec)
while ((Get-Date) -lt $deadline) {
    Start-Sleep -Seconds 3
    if (Test-Path $Log) {
        $text = [System.IO.File]::ReadAllText($Log, [System.Text.Encoding]::GetEncoding(936))
        if ($text -match 'EXIT=') { break }
    }
}
schtasks /Delete /TN $Task /F | Out-Null
if (Test-Path $Log) {
    Write-Output '--- log ---'
    [System.IO.File]::ReadAllText($Log, [System.Text.Encoding]::GetEncoding(936))
} else {
    Write-Output 'NO_OUTPUT'
}
