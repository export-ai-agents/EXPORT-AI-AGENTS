# Shared functions of the password module. Does nothing by itself.
# The vault is one file. Every password in it is encrypted with the protection built into Windows (DPAPI)
# and opens only under the same Windows account on the same computer.
$ErrorActionPreference = 'Stop'

function Assert-VaultPlatform([string]$Platform = [Environment]::OSVersion.Platform) {
    if ($Platform -ne 'Win32NT') {
        throw 'The password module works only in Windows. In macOS use the app "Passwords", in Linux your password manager.'
    }
}

function Get-VaultPath([string]$VaultFile) {
    if ($VaultFile) { return [IO.Path]::GetFullPath($VaultFile) }
    return Join-Path $env:LOCALAPPDATA 'AiRulesKit\passwords.json'
}

function Read-Vault([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path)) { return @() }
    try {
        $data = [IO.File]::ReadAllText($Path) | ConvertFrom-Json
        if ($data.schema -ne 1 -or $null -eq $data.entries) { throw 'schema' }
    } catch {
        throw "The vault file is damaged, it is not changed: $Path. The former copy is beside it, its name ends with .bak."
    }
    return @($data.entries)
}

function Write-Vault([string]$Path, [object[]]$Entries) {
    $folder = Split-Path -Parent $Path
    if (-not (Test-Path -LiteralPath $folder)) { New-Item -ItemType Directory -Force -Path $folder | Out-Null }
    $json = ConvertTo-Json -Depth 4 -InputObject ([ordered]@{ schema = 1; entries = @($Entries) })
    # First a new file beside it, then the replacement: breaking off in the middle does not spoil the vault.
    $new = "$Path.$([guid]::NewGuid().ToString('N')).new"
    [IO.File]::WriteAllText($new, $json, (New-Object Text.UTF8Encoding $false))
    if (Test-Path -LiteralPath $Path) { [IO.File]::Replace($new, $Path, "$Path.bak") } else { [IO.File]::Move($new, $Path) }
}

function Test-VaultName([string]$Name) {
    return $Name.Length -ge 1 -and $Name.Length -le 100 -and $Name -notmatch '[\x00-\x1f\x7f]'
}

function Find-VaultEntry([string]$Path, [string]$Name) {
    return Read-Vault $Path | Where-Object { $_.name -eq $Name } | Select-Object -First 1
}

# Returns 'OK' or 'EXISTS'. Replaces only with -Replace.
function Set-VaultEntry([string]$Path, [string]$Name, [string]$Login, [Security.SecureString]$Secret, [string]$Source, [switch]$Replace) {
    if (-not (Test-VaultName $Name)) { throw 'Name: 1 to 100 characters in one line.' }
    if ($Secret.Length -eq 0) { throw 'An empty password is not saved.' }
    if ($Login.Length -gt 200 -or $Login -match '[\x00-\x1f\x7f]') { throw 'Login: up to 200 characters in one line.' }
    # The login is seen in the list, so the password must not get there.
    if ($Login -and $Login -ceq (New-Object Net.NetworkCredential('', $Secret)).Password) { throw 'The login is the same as the password. The login is seen in the list, so it is not saved.' }
    # Two windows at the same time must not overwrite the entries of each other.
    $id = [BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash([Text.Encoding]::UTF8.GetBytes($Path.ToLowerInvariant()))).Replace('-', '')
    $lock = New-Object Threading.Mutex($false, "Local\AiRulesKitVault-$id")
    $held = $false
    try {
        try { $held = $lock.WaitOne(15000) } catch [Threading.AbandonedMutexException] { $held = $true }
        if (-not $held) { throw 'Another window is using the vault. Close it and try again.' }
        $entries = @(Read-Vault $Path)
        if (@($entries | Where-Object { $_.name -eq $Name }).Count -and -not $Replace) { return 'EXISTS' }
        $entry = [pscustomobject][ordered]@{
            name = $Name; login = $Login; added = (Get-Date -Format 'yyyy-MM-dd'); source = $Source
            data = (ConvertFrom-SecureString -SecureString $Secret)   # DPAPI, the current user of Windows
        }
        Write-Vault $Path (@($entries | Where-Object { $_.name -ne $Name }) + $entry)
        return 'OK'
    } finally {
        if ($held) { $lock.ReleaseMutex() }
        $lock.Dispose()
    }
}

function Get-VaultPlain($Entry) {
    try { $secure = ConvertTo-SecureString -String $Entry.data } catch {
        throw 'The password does not open: it was saved under another Windows account or on another computer.'
    }
    return (New-Object Net.NetworkCredential('', $secure)).Password
}

# --- Hiding the password in the output of a program ---
# A byte = a character (Latin-1): the output is not distorted, the password is looked for in several encodings at once.
$VaultLatin = [Text.Encoding]::GetEncoding(28591)

function Get-VaultMask([string]$Plain) {
    $forms = New-Object 'Collections.Generic.HashSet[string]' ([StringComparer]::Ordinal)
    $json = (ConvertTo-Json -Compress $Plain).Trim('"')
    # How PowerShell writes CLIXML: "_" before x, control characters and halves of emoji become _xHHHH_.
    $clixml = -join $(for ($i = 0; $i -lt $Plain.Length; $i++) {
            $c = $Plain[$i]
            if (($c -ceq [char]'_' -and $i + 1 -lt $Plain.Length -and 'xX'.Contains([string]$Plain[$i + 1])) -or [char]::IsControl($c) -or [char]::IsSurrogate($c)) {
                '_x{0:X4}_' -f [int]$c
            } else { [string]$c }
        })
    foreach ($form in @($Plain, [Uri]::EscapeDataString($Plain), [Net.WebUtility]::UrlEncode($Plain), [Net.WebUtility]::HtmlEncode($Plain),
            $json, $Plain.Replace('\', '\\').Replace('"', '\"'), $Plain.Replace("'", "''"),
            $clixml, [Net.WebUtility]::HtmlEncode($clixml), $clixml.Replace('&', '&amp;').Replace('<', '&lt;').Replace('>', '&gt;'),
            $Plain.Replace('&', '&amp;').Replace('<', '&lt;').Replace('>', '&gt;'))) { [void]$forms.Add($form) }
    foreach ($encoding in @([Text.Encoding]::UTF8, [Text.Encoding]::Unicode)) {
        $raw = $encoding.GetBytes($Plain)
        $hex = [BitConverter]::ToString($raw)
        foreach ($join in '', '-', ' ', ':') { [void]$forms.Add($hex.Replace('-', $join)) }
        # Base64 depends on the shift. The middle without the outer characters finds the password inside "login:password" too.
        foreach ($shift in 0, 1, 2) {
            $text = [Convert]::ToBase64String([byte[]](@(0) * $shift + $raw)).TrimEnd('=')
            $skip = @(0, 2, 3)[$shift]
            $tail = if (($raw.Length + $shift) % 3) { 1 } else { 0 }
            $core = $text.Substring($skip, $text.Length - $skip - $tail)
            [void]$forms.Add($core); [void]$forms.Add($core.Replace('+', '-').Replace('/', '_'))
        }
    }
    $encodings = @([Text.Encoding]::UTF8, [Text.Encoding]::Unicode, [Text.Encoding]::BigEndianUnicode, [Text.Encoding]::Default,
        [Text.Encoding]::GetEncoding([Globalization.CultureInfo]::CurrentCulture.TextInfo.OEMCodePage))
    $masks = New-Object 'Collections.Generic.HashSet[string]' ([StringComparer]::Ordinal)
    foreach ($form in $forms) { foreach ($encoding in $encodings) { [void]$masks.Add($VaultLatin.GetString($encoding.GetBytes($form))) } }
    # A line break may stand between the characters: the console cuts long lines. The second kind is a break in CLIXML (errors of PowerShell in XML).
    $break = '(?:[\r\n\x00]|_x000[DA]_|</S><S S="\w+">)*'
    $parts = foreach ($mask in ($masks | Sort-Object Length -Descending)) {
        ($mask.ToCharArray() | ForEach-Object { '\x{0:x2}' -f [int]$_ }) -join $break
    }
    return New-Object Text.RegularExpressions.Regex(($parts -join '|'), 'IgnoreCase, CultureInvariant')
}

function Hide-VaultSecret([byte[]]$Bytes, [Text.RegularExpressions.Regex]$Mask) {
    if ($null -eq $Bytes -or -not $Bytes.Length) { return , (New-Object byte[] 0) }
    return , $VaultLatin.GetBytes($Mask.Replace($VaultLatin.GetString($Bytes), '***'))
}
