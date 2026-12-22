# Добавить пароль. Человек вводит его сам в этом окне, ввод не виден.
# Помощник может открыть окно с готовым названием, команда — в README.md.
param([string]$Name, [string]$VaultFile, [switch]$Window)
. (Join-Path $PSScriptRoot 'vault-common.ps1')
function Stop-Here([string]$Text, [int]$Code) {
    Write-Host $Text
    if ($Window) { Read-Host 'Нажми Enter, чтобы закрыть окно' | Out-Null }
    exit $Code
}
try {
    Assert-VaultPlatform
    if ([Console]::IsInputRedirected) { throw 'Пароль вводит только человек в окне. Открой «Добавить пароль.cmd» двойным щелчком.' }
    $path = Get-VaultPath $VaultFile
    Write-Host '=== Добавить пароль ==='
    if ($Name) { Write-Host "Название: $Name" } else { $Name = Read-Host 'Название, например Почта' }
    $Name = $Name.Trim()
    if (-not (Test-VaultName $Name)) { Stop-Here 'Название: от 1 до 100 символов. Ничего не сохранено.' 3 }
    $replace = $false
    if (Find-VaultEntry $path $Name) {
        $replace = (Read-Host "Запись «$Name» уже есть. Заменить пароль? (да/нет)").Trim().ToLower() -eq 'да'
        if (-not $replace) { Stop-Here 'Ничего не изменено.' 2 }
    }
    $login = (Read-Host 'Логин или почта, не пароль (можно пропустить: Enter)').Trim()
    $secret = Read-Host 'Пароль (при вводе его не видно)' -AsSecureString
    if ($secret.Length -eq 0) { Stop-Here 'Пароль пустой. Ничего не сохранено.' 3 }
    $result = Set-VaultEntry -Path $path -Name $Name -Login $login -Secret $secret -Source 'human' -Replace:$replace
    if ($result -ne 'OK') { Stop-Here "Запись «$Name» только что появилась. Ничего не изменено." 2 }
} catch { Stop-Here "Ошибка: $($_.Exception.Message)" 1 }
Stop-Here "Готово: «$Name» сохранён и зашифрован." 0
