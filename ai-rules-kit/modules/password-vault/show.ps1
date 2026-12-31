# Shows a password to the person on the screen. The assistant must not run it: when the output is captured the script refuses.
param([string]$Name, [string]$VaultFile)
. (Join-Path $PSScriptRoot 'vault-common.ps1')
if ([Console]::IsOutputRedirected -or [Console]::IsInputRedirected -or [Console]::IsErrorRedirected) {
    Write-Output 'Refused: a password is shown only in the window of the person. Open "Show a password.cmd" with a double click.'
    exit 4
}
$code = 0
try {
    Assert-VaultPlatform
    Write-Host '=== Show a password ==='
    if (-not $Name) { $Name = Read-Host 'Name of the entry' }
    $entry = Find-VaultEntry (Get-VaultPath $VaultFile) $Name.Trim()
    if (-not $entry) { Write-Host "There is no entry `"$Name`"."; $code = 2 } else {
        $plain = Get-VaultPlain $entry
        Write-Host "Login:  $($entry.login)"
        [Console]::WriteLine('Password: ' + $plain)   # past the log of PowerShell (Start-Transcript)
        $plain = $null
    }
} catch { Write-Host "Error: $($_.Exception.Message)"; $code = 1 }
Read-Host 'Press Enter: the screen is cleared, the window closes' | Out-Null
Clear-Host
exit $code
