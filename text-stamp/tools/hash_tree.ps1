param([string]$Dir = 'D:\HA1\PJ1\src')
$root = (Resolve-Path $Dir).Path
Get-ChildItem -Recurse -File $Dir |
    Where-Object { $_.FullName -notmatch '__pycache__' } |
    ForEach-Object {
        $rel = $_.FullName.Substring($root.Length + 1)
        $h = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.Substring(0, 16)
        $rel + ' ' + $h
    } | Sort-Object
