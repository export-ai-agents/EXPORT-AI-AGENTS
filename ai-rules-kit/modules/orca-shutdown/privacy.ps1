#Requires -Version 5.1
<#
.SYNOPSIS
  Отключает телеметрию (отправку статистики и отчётов об ошибках) у Claude Code и Codex.
  Обновления Claude Code НЕ отключаются: в них приходят исправления безопасности.
  Источники: code.claude.com/docs/en/env-vars, developers.openai.com/codex/config-reference.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File privacy.ps1         # включить защиту
  powershell -ExecutionPolicy Bypass -File privacy.ps1 -Undo   # вернуть как было
  powershell -ExecutionPolicy Bypass -File privacy.ps1 -Check  # только показать состояние
#>
[CmdletBinding(PositionalBinding = $false)]
param(
    [switch]$Undo, [switch]$Check,
    [switch]$SkipEnv,                 # для тестов: не трогать переменные Windows
    [string[]]$CodexFiles = @(
        (Join-Path $env:USERPROFILE '.codex\config.toml'),
        (Join-Path $env:APPDATA 'orca\codex-runtime-home\home\config.toml')
    )
)
$ErrorActionPreference = 'Stop'
# При запуске через -File список приходит одной строкой «a,b» — делим по запятым.
$CodexFiles = @($CodexFiles | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$stateFile = Join-Path $dir 'privacy-state.json'

# Claude Code: переменные пользователя Windows. Действуют на программы, запущенные ПОСЛЕ изменения.
$EnvVars = [ordered]@{
    'DISABLE_TELEMETRY'                  = '1'   # статистика использования
    'DISABLE_ERROR_REPORTING'            = '1'   # отчёты об ошибках
    'CLAUDE_CODE_DISABLE_FEEDBACK_SURVEY' = '1'  # опросы «How is Claude doing?»
    'DO_NOT_TRACK'                       = '1'   # общий отказ от слежения
}
# Codex: блок в config.toml (пользовательский и тот, что использует Orca) — см. параметр CodexFiles.
$Begin = '# >>> Выключение Claude Orca: телеметрия выкл'
$End   = '# <<< Выключение Claude Orca'
$Block = @($Begin, '[analytics]', 'enabled = false', '', '[feedback]', 'enabled = false', $End) -join "`n"

function Get-CodexStatus($f) {
    if (-not (Test-Path -LiteralPath $f)) { return 'нет файла' }
    $t = [IO.File]::ReadAllText($f)
    if ($t.Contains($Begin)) { return 'выкл (наш блок)' }
    # Любая своя запись analytics/feedback (таблица, точечный ключ, встроенная таблица) — не трогаем, чтобы не сломать TOML.
    if ($t -match '(?m)^\s*\[\s*(analytics|feedback)\s*[\].]' -or $t -match '(?m)^\s*(analytics|feedback)\s*[.=]') {
        return 'есть свои настройки analytics/feedback — не трогаю'
    }
    return 'ВКЛ (по умолчанию)'
}

if ($Check) {
    foreach ($k in $EnvVars.Keys) { "{0,-38} = {1}" -f $k, [Environment]::GetEnvironmentVariable($k, 'User') }
    foreach ($f in $CodexFiles) { "Codex $f : $(Get-CodexStatus $f)" }
    return
}

if ($Undo) {
    if ($SkipEnv) { 'Переменные Windows пропущены (-SkipEnv)' }
    elseif (Test-Path -LiteralPath $stateFile) {
        $prev = Get-Content -LiteralPath $stateFile -Raw -Encoding UTF8 | ConvertFrom-Json
        foreach ($k in $EnvVars.Keys) {
            $old = $prev.env.$k
            if ([string]::IsNullOrEmpty($old)) { [Environment]::SetEnvironmentVariable($k, $null, 'User') }
            else { [Environment]::SetEnvironmentVariable($k, $old, 'User') }
            "Вернул $k = '$old'"
        }
        # Не удаляем — переименовываем, чтобы следующее включение снова запомнило исходное состояние.
        Move-Item -LiteralPath $stateFile -Destination (Join-Path $dir ("privacy-state.undone-{0}.json" -f (Get-Date -Format 'yyyy-MM-dd_HHmmss')))
    } else { 'Нет privacy-state.json — переменные не трогаю' }
    foreach ($f in $CodexFiles) {
        if (-not (Test-Path -LiteralPath $f)) { continue }
        $t = [IO.File]::ReadAllText($f)
        $i = $t.IndexOf($Begin); $j = $t.IndexOf($End)
        if ($i -ge 0 -and $j -gt $i) {
            $t2 = $t.Remove($i, $j + $End.Length - $i).TrimEnd() + "`n"
            [IO.File]::WriteAllText($f, $t2, (New-Object Text.UTF8Encoding $false))
            "Codex: блок убран из $f"
        }
    }
    'Готово. Перезапусти Orca, чтобы агенты получили прежние настройки.'
    return
}

# --- включить ---
$backup = Join-Path $dir '_backup'
New-Item -ItemType Directory -Force -Path $backup | Out-Null
if (-not $SkipEnv -and -not (Test-Path -LiteralPath $stateFile)) {   # запоминаем только самое первое состояние
    $prevEnv = [ordered]@{}
    foreach ($k in $EnvVars.Keys) { $prevEnv[$k] = [Environment]::GetEnvironmentVariable($k, 'User') }
    [pscustomobject]@{ saved = (Get-Date -Format s); env = $prevEnv } | ConvertTo-Json | Out-File -LiteralPath $stateFile -Encoding utf8
}
foreach ($k in $EnvVars.Keys) {
    if ($SkipEnv) { break }
    [Environment]::SetEnvironmentVariable($k, $EnvVars[$k], 'User')
    "Claude: $k = $($EnvVars[$k])"
}
$stamp = Get-Date -Format 'yyyy-MM-dd_HHmmss'
foreach ($f in $CodexFiles) {
    $st = Get-CodexStatus $f
    if ($st -ne 'ВКЛ (по умолчанию)') { "Codex $f : $st — пропуск"; continue }
    Copy-Item -LiteralPath $f -Destination (Join-Path $backup ("{0}_{1}_{2}" -f (Split-Path -Leaf (Split-Path -Parent $f)), $stamp, 'config.toml'))
    $t = [IO.File]::ReadAllText($f)
    $sep = if ($t.EndsWith("`n")) { "`n" } else { "`n`n" }
    [IO.File]::AppendAllText($f, $sep + $Block + "`n", (New-Object Text.UTF8Encoding $false))
    "Codex: телеметрия выкл в $f (копия в _backup)"
}
'Готово. Новые настройки получат агенты, запущенные после перезапуска Orca.'
