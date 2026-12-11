param([string]$Dir = 'D:\HA1\PJ1\src')
$root = (Resolve-Path $Dir).Path
$sha = [System.Security.Cryptography.SHA256]::Create()
Get-ChildItem -Recurse -File $Dir |
    Where-Object { $_.FullName -notmatch '__pycache__' } |
    ForEach-Object {
        $rel = $_.FullName.Substring($root.Length + 1)
        $text = [System.IO.File]::ReadAllText($_.FullName)
        $norm = $text -replace "`r`n", "`n"
        $bytes = [System.Text.Encoding]::UTF8.GetBytes($norm)
        $h = [System.BitConverter]::ToString($sha.ComputeHash($bytes)).Replace('-', '').Substring(0, 16)
        $rel + ' ' + $h
    } | Sort-Object
