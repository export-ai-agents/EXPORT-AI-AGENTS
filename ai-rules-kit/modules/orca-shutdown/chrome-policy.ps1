#Requires -Version 5.1
<#
.SYNOPSIS
  Политики Chrome для приватности (уровень пользователя, HKCU):
  - DefaultGeolocationSetting = 2   — сайтам и расширениям местоположение запрещено, без вопросов.
  - WebRtcIPHandling = default_public_interface_only — WebRTC не показывает адреса домашней сети.
  - BackgroundModeEnabled = 0       — после закрытия Chrome расширения не работают в фоне.
  Источник: https://chromeenterprise.google/policies/
  Действует после перезапуска Chrome. Проверка в самом Chrome: адрес chrome://policy
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File chrome-policy.ps1          # включить
  powershell -ExecutionPolicy Bypass -File chrome-policy.ps1 -Check   # показать
  powershell -ExecutionPolicy Bypass -File chrome-policy.ps1 -Undo    # вернуть как было
#>
[CmdletBinding(PositionalBinding = $false)]
param([switch]$Undo, [switch]$Check, [string]$Key = 'HKCU:\Software\Policies\Google\Chrome', [string]$StateFile = '')
$ErrorActionPreference = 'Stop'
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$stateFile = if ($StateFile) { $StateFile } else { Join-Path $dir 'chrome-policy-state.json' }
$Policies = [ordered]@{
    'DefaultGeolocationSetting' = @{ Type = 'DWord';  Value = 2 }
    'WebRtcIPHandling'          = @{ Type = 'String'; Value = 'default_public_interface_only' }
    'BackgroundModeEnabled'     = @{ Type = 'DWord';  Value = 0 }
}
function Get-Cur([string]$Name) {
    if (-not (Test-Path -LiteralPath $Key)) { return $null }
    $p = Get-ItemProperty -LiteralPath $Key -Name $Name -ErrorAction SilentlyContinue
    if ($p) { return $p.$Name } else { return $null }
}

if ($Check) {
    foreach ($n in $Policies.Keys) { "{0,-27} = {1}" -f $n, $(if ($null -eq (Get-Cur $n)) { '(не задано)' } else { Get-Cur $n }) }
    return
}

if ($Undo) {
    if (-not (Test-Path -LiteralPath $stateFile)) { 'Нет chrome-policy-state.json — нечего возвращать'; return }
    $prev = Get-Content -LiteralPath $stateFile -Raw -Encoding UTF8 | ConvertFrom-Json
    foreach ($n in $Policies.Keys) {
        $old = $prev.$n
        if ($null -eq $old) { Remove-ItemProperty -LiteralPath $Key -Name $n -ErrorAction SilentlyContinue; "$n — убрано" }
        else { Set-ItemProperty -LiteralPath $Key -Name $n -Value $old -Type $Policies[$n].Type; "$n = $old (как было)" }
    }
    Move-Item -LiteralPath $stateFile -Destination (Join-Path $dir ("chrome-policy-state.undone-{0}.json" -f (Get-Date -Format 'yyyy-MM-dd_HHmmss')))
    'Готово. Перезапусти Chrome.'
    return
}

if (-not (Test-Path -LiteralPath $stateFile)) {   # запоминаем только самое первое состояние
    $prev = [ordered]@{}
    foreach ($n in $Policies.Keys) { $prev[$n] = Get-Cur $n }
    $prev | ConvertTo-Json | Out-File -LiteralPath $stateFile -Encoding utf8
}
if (-not (Test-Path -LiteralPath $Key)) { New-Item -Path $Key -Force | Out-Null }
foreach ($n in $Policies.Keys) {
    Set-ItemProperty -LiteralPath $Key -Name $n -Value $Policies[$n].Value -Type $Policies[$n].Type
    "$n = $($Policies[$n].Value)"
}
'Готово. Политики заработают после перезапуска Chrome.'
