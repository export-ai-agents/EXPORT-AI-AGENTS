# Список записей без самих паролей. Помощнику можно запускать.
param([string]$VaultFile, [switch]$Window)
. (Join-Path $PSScriptRoot 'vault-common.ps1')
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$code = 0
try {
    Assert-VaultPlatform
    $items = @(Read-Vault (Get-VaultPath $VaultFile) | Sort-Object name)
    foreach ($item in $items) { Write-Output ("{0} | логин: {1} | добавлен: {2}" -f $item.name, $(if ($item.login) { $item.login } else { '—' }), $item.added) }
    Write-Output "Всего записей: $($items.Count)"
} catch { Write-Output "Ошибка: $($_.Exception.Message)"; $code = 1 }
if ($Window) { Read-Host 'Нажми Enter, чтобы закрыть окно' | Out-Null }
exit $code
