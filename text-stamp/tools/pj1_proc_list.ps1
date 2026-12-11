param(
    [string]$Name = 'StampGen.exe',
    [string]$Dir = ''
)
# ASCII-only: list processes or compute a byte-exact SHA256 manifest of a tree.
if ($Dir -ne '') {
    $root = (Resolve-Path $Dir).Path
    Get-ChildItem -Recurse -File $Dir |
        Where-Object { $_.FullName -notmatch '__pycache__' } |
        ForEach-Object {
            $rel = $_.FullName.Substring($root.Length + 1)
            $h = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash
            $rel + ' ' + $h
        } | Sort-Object
    return
}
Get-CimInstance Win32_Process -Filter ("Name='" + $Name + "'") |
    ForEach-Object {
        'PROC ' + $_.ProcessId + ' ' + $_.ExecutablePath + ' started=' + $_.CreationDate
    }
