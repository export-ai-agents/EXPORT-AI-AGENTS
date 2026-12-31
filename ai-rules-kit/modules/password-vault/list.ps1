# List of the entries without the passwords. The assistant may run it.
param([string]$VaultFile, [switch]$Window)
. (Join-Path $PSScriptRoot 'vault-common.ps1')
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$code = 0
try {
    Assert-VaultPlatform
    $items = @(Read-Vault (Get-VaultPath $VaultFile) | Sort-Object name)
    foreach ($item in $items) { Write-Output ("{0} | login: {1} | added: {2}" -f $item.name, $(if ($item.login) { $item.login } else { '—' }), $item.added) }
    Write-Output "Entries in all: $($items.Count)"
} catch { Write-Output "Error: $($_.Exception.Message)"; $code = 1 }
if ($Window) { Read-Host 'Press Enter to close the window' | Out-Null }
exit $code
