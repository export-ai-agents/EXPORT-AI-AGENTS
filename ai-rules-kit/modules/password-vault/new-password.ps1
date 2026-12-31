# Makes a random password and saves it at once. The password itself is not shown. For the assistant only after a "yes" of the person.
param(
    [Parameter(Mandatory)][string]$Name, [string]$Login = '',
    [ValidateRange(12, 64)][int]$Length = 16, [switch]$NoSymbols, [string]$VaultFile
)
. (Join-Path $PSScriptRoot 'vault-common.ps1')
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
try {
    Assert-VaultPlatform
    $sets = @('ABCDEFGHJKLMNPQRSTUVWXYZ', 'abcdefghijkmnopqrstuvwxyz', '23456789')   # without the similar 0/O, 1/l/I
    if (-not $NoSymbols) { $sets += '!@#$%^&*-_=+?' }
    $all = -join $sets
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    function Get-Index([int]$Max) {
        $byte = New-Object byte[] 1
        $limit = 256 - (256 % $Max)   # the tail is dropped, so that all characters are equally likely
        do { $rng.GetBytes($byte) } while ($byte[0] -ge $limit)
        return $byte[0] % $Max
    }
    $chars = New-Object 'Collections.Generic.List[char]'
    foreach ($set in $sets) { $chars.Add($set[(Get-Index $set.Length)]) }
    while ($chars.Count -lt $Length) { $chars.Add($all[(Get-Index $all.Length)]) }
    for ($i = $chars.Count - 1; $i -gt 0; $i--) { $j = Get-Index ($i + 1); $t = $chars[$i]; $chars[$i] = $chars[$j]; $chars[$j] = $t }
    $secure = New-Object Security.SecureString
    foreach ($char in $chars) { $secure.AppendChar($char) }
    $chars.Clear()
    $Name = $Name.Trim()
    if ((Set-VaultEntry -Path (Get-VaultPath $VaultFile) -Name $Name -Login $Login -Secret $secure -Source 'generated') -eq 'EXISTS') {
        Write-Output "Stop: the entry `"$Name`" exists already. Only the person can replace it, with `"Add a password.cmd`"."
        exit 2
    }
    Write-Output "Done: `"$Name`", $Length characters, saved. To see it: `"Show a password.cmd`"."
} catch { Write-Output "Error: $($_.Exception.Message)"; exit 1 }
