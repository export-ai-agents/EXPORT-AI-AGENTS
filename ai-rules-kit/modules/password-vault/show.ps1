# Показать пароль человеку на экране. Помощнику запускать нельзя: при перехвате вывода скрипт отказывает.
param([string]$Name, [string]$VaultFile)
. (Join-Path $PSScriptRoot 'vault-common.ps1')
if ([Console]::IsOutputRedirected -or [Console]::IsInputRedirected -or [Console]::IsErrorRedirected) {
    Write-Output 'Отказ: пароль показываю только в окне человека. Открой «Показать пароль.cmd» двойным щелчком.'
    exit 4
}
$code = 0
try {
    Assert-VaultPlatform
    Write-Host '=== Показать пароль ==='
    if (-not $Name) { $Name = Read-Host 'Название записи' }
    $entry = Find-VaultEntry (Get-VaultPath $VaultFile) $Name.Trim()
    if (-not $entry) { Write-Host "Записи «$Name» нет."; $code = 2 } else {
        $plain = Get-VaultPlain $entry
        Write-Host "Логин:  $($entry.login)"
        [Console]::WriteLine('Пароль: ' + $plain)   # мимо журнала PowerShell (Start-Transcript)
        $plain = $null
    }
} catch { Write-Host "Ошибка: $($_.Exception.Message)"; $code = 1 }
Read-Host 'Нажми Enter: экран очистится, окно закроется' | Out-Null
Clear-Host
exit $code
