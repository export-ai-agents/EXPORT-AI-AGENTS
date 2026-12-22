# Общие функции модуля паролей. Сам по себе ничего не делает.
# Хранилище — один файл. Каждый пароль в нём зашифрован встроенной защитой Windows (DPAPI)
# и открывается только под той же учётной записью Windows на этом же компьютере.
$ErrorActionPreference = 'Stop'

function Assert-VaultPlatform([string]$Platform = [Environment]::OSVersion.Platform) {
    if ($Platform -ne 'Win32NT') {
        throw 'Модуль паролей работает только в Windows. В macOS используй приложение «Пароли», в Linux — свой менеджер паролей.'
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
        throw "Файл хранилища повреждён, я его не меняю: $Path. Рядом лежит прошлая копия с окончанием .bak."
    }
    return @($data.entries)
}

function Write-Vault([string]$Path, [object[]]$Entries) {
    $folder = Split-Path -Parent $Path
    if (-not (Test-Path -LiteralPath $folder)) { New-Item -ItemType Directory -Force -Path $folder | Out-Null }
    $json = ConvertTo-Json -Depth 4 -InputObject ([ordered]@{ schema = 1; entries = @($Entries) })
    # Сначала новый файл рядом, потом замена: обрыв посередине не портит хранилище.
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

# Возвращает 'OK' или 'EXISTS'. Замена — только с -Replace.
function Set-VaultEntry([string]$Path, [string]$Name, [string]$Login, [Security.SecureString]$Secret, [string]$Source, [switch]$Replace) {
    if (-not (Test-VaultName $Name)) { throw 'Название: от 1 до 100 символов в одну строку.' }
    if ($Secret.Length -eq 0) { throw 'Пустой пароль не сохраняю.' }
    if ($Login.Length -gt 200 -or $Login -match '[\x00-\x1f\x7f]') { throw 'Логин: до 200 символов в одну строку.' }
    # Логин виден в списке, поэтому пароль туда попасть не должен.
    if ($Login -and $Login -ceq (New-Object Net.NetworkCredential('', $Secret)).Password) { throw 'Логин совпадает с паролем. Логин виден в списке, поэтому не сохраняю.' }
    # Два окна одновременно не должны затереть записи друг друга.
    $id = [BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash([Text.Encoding]::UTF8.GetBytes($Path.ToLowerInvariant()))).Replace('-', '')
    $lock = New-Object Threading.Mutex($false, "Local\AiRulesKitVault-$id")
    $held = $false
    try {
        try { $held = $lock.WaitOne(15000) } catch [Threading.AbandonedMutexException] { $held = $true }
        if (-not $held) { throw 'Хранилище занято другим окном. Закрой его и повтори.' }
        $entries = @(Read-Vault $Path)
        if (@($entries | Where-Object { $_.name -eq $Name }).Count -and -not $Replace) { return 'EXISTS' }
        $entry = [pscustomobject][ordered]@{
            name = $Name; login = $Login; added = (Get-Date -Format 'yyyy-MM-dd'); source = $Source
            data = (ConvertFrom-SecureString -SecureString $Secret)   # DPAPI, текущий пользователь Windows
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
        throw 'Пароль не открывается: он сохранён под другой учётной записью Windows или на другом компьютере.'
    }
    return (New-Object Net.NetworkCredential('', $secure)).Password
}

# --- Скрытие пароля в выводе программы ---
# Байт = символ (Latin-1): вывод не искажается, пароль ищется сразу в нескольких кодировках.
$VaultLatin = [Text.Encoding]::GetEncoding(28591)

function Get-VaultMask([string]$Plain) {
    $forms = New-Object 'Collections.Generic.HashSet[string]' ([StringComparer]::Ordinal)
    $json = (ConvertTo-Json -Compress $Plain).Trim('"')
    # Запись PowerShell в CLIXML: «_» перед x, управляющие знаки и половинки эмодзи становятся _xHHHH_.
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
        # Base64 зависит от сдвига. Середина без крайних знаков находит пароль и внутри «логин:пароль».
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
    # Между знаками допускается перенос строки: консоль режет длинные строки. Второй вид — перенос в CLIXML (ошибки PowerShell в XML).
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
