param(
    [string]$Pj = 'D:\HA1\PJ1'
)
$ErrorActionPreference = 'Continue'

foreach ($t in @('StampGuiShotV3', 'StampGuiProbeV3', 'StampGuiLayoutV3', 'StampExeGuiV3', 'StampSmokeV3', 'StampSmoke')) {
    schtasks /Delete /TN $t /F 2>$null | Out-Null
}
taskkill /IM StampGen.exe /F 2>$null | Out-Null

$targets = @(
    'D:\HA1\pj1_test',
    'D:\HA1\pj1_card',
    'D:\HA1\PJ1_build_v3',
    'D:\HA1\cmp',
    'D:\HA1\build_src_v3.zip',
    'D:\HA1\step1.log',
    'D:\HA1\step2.log',
    'D:\HA1\guishot1.log',
    'D:\HA1\pj1_test.log',
    'D:\HA1\card.log',
    'D:\HA1\cmp.log',
    'D:\HA1\cmp2.log',
    'D:\HA1\step_sync_build.ps1',
    'D:\HA1\hash_tree.ps1',
    'D:\HA1\hash_tree_lf.ps1',
    'D:\HA1\deploy_v3_overwrite.ps1',
    'D:\HA1\gui_shot_on_target.ps1',
    'D:\HA1\gui_shot_multi.py',
    'D:\HA1\pj1_multiline_test.py',
    'D:\HA1\pj1_gui_cards_probe.py',
    'D:\HA1\card_override_test.py',
    'D:\HA1\proc_list.ps1',
    'D:\HA1\pj1_cmp_batch.cmd',
    'D:\HA1\cards_probe.cmd',
    'D:\HA1\cards_probe.log',
    'D:\HA1\pj1_run_cmd_task.ps1',
    'D:\HA1\pj1_proc_list.ps1',
    'D:\HA1\compare_stl_set.py',
    'D:\HA1\case_out',
    'D:\HA1\case_cards.txt',
    'D:\HA1\case_probe.cmd',
    'D:\HA1\case_probe.log',
    'D:\HA1\pj1_case_gui.png',
    'D:\HA1\build2.log',
    'D:\HA1\verify2.log',
    'D:\HA1\layout_names.txt',
    'D:\HA1\layout_probe.cmd',
    'D:\HA1\layout_probe.log',
    'D:\HA1\pj1_layout_single.png',
    'D:\HA1\pj1_layout_multi.png',
    'D:\HA1\pj1_layout_back.png',
    'D:\HA1\pj1_gui_layout_probe.py',
    'D:\HA1\capture_win.py',
    'D:\HA1\exe_gui.cmd',
    'D:\HA1\exe_gui.log',
    'D:\HA1\pj1_exe_gui.png',
    'D:\HA1\step.log',
    'D:\HA1\deploy.log'
)
foreach ($p in $targets) {
    if (Test-Path -LiteralPath $p) {
        Remove-Item -LiteralPath $p -Recurse -Force
        Write-Output ('REMOVED ' + $p)
    }
}

# GUI smoke runs left output folders inside the deployed version
Get-ChildItem (Join-Path $Pj 'dist\v3.0.0') -Directory -Filter 'data_output_*' |
    ForEach-Object {
        Remove-Item -LiteralPath $_.FullName -Recurse -Force
        Write-Output ('REMOVED ' + $_.FullName)
    }

Write-Output '--- D:\HA1 ---'
Get-ChildItem 'D:\HA1' | ForEach-Object {
    $size = if ($_.PSIsContainer) { '<dir>' } else { [string]$_.Length }
    'HA1 ' + $_.Name + ' ' + $size
}
Write-Output '--- backup ---'
Get-ChildItem (Join-Path $Pj '_backup') | ForEach-Object { 'BACKUP ' + $_.Name + ' ' + $_.Length }
Write-Output '--- dist ---'
Get-ChildItem (Join-Path $Pj 'dist') | ForEach-Object {
    $size = if ($_.PSIsContainer) { '<dir>' } else { [string]$_.Length }
    'DIST ' + $_.Name + ' ' + $size
}
Write-Output '--- v3.0.0 ---'
Get-ChildItem (Join-Path $Pj 'dist\v3.0.0') | ForEach-Object {
    $size = if ($_.PSIsContainer) { '<dir>' } else { [string]$_.Length }
    'V300 ' + $_.Name + ' ' + $size
}
Write-Output '--- v2.2.8 (must stay untouched) ---'
Get-ChildItem (Join-Path $Pj 'dist\v2.2.8') | ForEach-Object {
    $size = if ($_.PSIsContainer) { '<dir>' } else { [string]$_.Length }
    'V228 ' + $_.Name + ' ' + $size + ' ' + $_.LastWriteTime.ToString('yyyy-MM-dd HH:mm:ss')
}
$h1 = (Get-FileHash (Join-Path $Pj 'dist\v2.2.8\StampGen.exe') -Algorithm SHA256).Hash
$h2 = (Get-FileHash (Join-Path $Pj 'dist\v2.2.8\stampgen-cli.exe') -Algorithm SHA256).Hash
Write-Output ('V228_HASH StampGen.exe ' + $h1)
Write-Output ('V228_HASH stampgen-cli.exe ' + $h2)
Write-Output ('V300_VERSION ' + (& (Join-Path $Pj 'dist\v3.0.0\stampgen-cli.exe') --version))
Write-Output 'CLEAN_DONE'
