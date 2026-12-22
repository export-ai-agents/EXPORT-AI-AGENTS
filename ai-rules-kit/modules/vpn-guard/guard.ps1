# Защита «только через VPN»: on — включить, off — выключить, status — состояние, check — проверить запрет делом.
# Номера программ спрашивает это окно. -Pick "Google Chrome,Claude" — выбрать заранее, -Program — добавить свою программу.
param(
    [Parameter(Mandatory = $true)][ValidateSet('on', 'off', 'status', 'check', 'apply', 'remove')][string]$Action,
    [string]$Pick, [string[]]$Program, [string]$List, [ValidateSet('', 'tunnel', 'proxy')][string]$Net = '', [switch]$Window
)
. (Join-Path $PSScriptRoot 'guard-common.ps1')
$code = 0
Start-GuardOutput

function Start-GuardElevated([string]$What, [string]$Data, [string]$Mode) {
    $line = "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`" -Action $What -Window"
    if ($Data) { $line += " -List $Data -Net $Mode" }
    Write-Host 'Windows спросит разрешение администратора. Нажмите «Да» сами.'
    try { $p = Start-Process -FilePath (Join-Path $PSHOME 'powershell.exe') -Verb RunAs -ArgumentList $line -Wait -PassThru }
    catch { throw 'Разрешение не дано. Ничего не изменено.' }
    return $p.ExitCode
}

function Select-GuardPrograms {
    param([object]$State)
    $all = @(Get-GuardPrograms)
    $out = @($Program | Where-Object { $_ })
    if ($Pick) {
        foreach ($name in $Pick -split ',') {
            $hit = @($all | Where-Object { $_.Name -eq $name.Trim() })
            if (-not $hit) { throw "Программа не найдена: $($name.Trim())" }
            $out += $hit | ForEach-Object { $_.Paths }
        }
        return $out
    }
    if (-not $all) { if ($out) { return $out } else { throw 'Программы не найдены. Укажите свою ключом -Program.' } }
    $past = @(Get-GuardPastVpn (Get-GuardNetwork))
    Write-Host 'Какие программы пускать в интернет только через VPN?'
    for ($i = 0; $i -lt $all.Count; $i++) {
        $b = $all[$i]
        Write-Host "  $($i + 1). $($b.Name) — $((Get-GuardMarks $b $past $State.Programs) -join ', ')"
    }
    Write-Host 'ИИ и чат в закрытой программе без VPN остановятся: так и задумано.'
    Write-Host 'Совет: один браузер оставьте без защиты, для сайтов, которые не открываются через VPN.'
    $answer = Read-Host 'Номера через запятую. Пустой ответ — отмена'
    if (-not $answer.Trim()) { throw 'Отменено. Ничего не изменено.' }
    foreach ($n in $answer -split '[,\s]+' | Where-Object { $_ }) {
        if ($n -notmatch '^\d{1,2}$' -or [int]$n -lt 1 -or [int]$n -gt $all.Count) { throw "Нет такого номера: $n" }
        $out += $all[[int]$n - 1].Paths
    }
    return $out
}

# Новый выбор заменяет прежний целиком. Без этого вопроса остальные закрытые программы молча открылись бы.
function Add-GuardKept([object]$State, [string[]]$Chosen) {
    $kept = @(Get-GuardKept $State $Chosen)
    if (-not $kept) { return $Chosen }
    Write-Host 'Сейчас закрыты и не выбраны (или обновились):'
    $kept | ForEach-Object { Write-Host "  $_" }
    if ($Pick -or $Program) { Write-Host 'Оставляю их закрытыми. Чтобы открыть — «Выключить защиту.cmd», потом включите заново.' }
    elseif ((Read-Host 'Оставить их закрытыми? Enter — да, «нет» — открыть им выход мимо VPN').Trim() -in 'нет', 'н', 'no', 'n') { return $Chosen }
    return @($Chosen) + $kept
}

try {
    Assert-GuardPlatform
    if ($Action -in 'apply', 'remove') { $env:PSModulePath = Join-Path $PSHOME 'Modules' }  # только системные команды
    switch ($Action) {
        'on' {
            $wall = Get-GuardFirewallProblem
            if ($wall) { throw $wall }
            $seen = Get-GuardNetwork
            if ($seen.Mode -eq 'none') { throw $seen.Problem }
            $was = Get-GuardState
            $chosen = @(Add-GuardKept $was @(Select-GuardPrograms $was))
            if ($chosen.Count -gt $script:GuardMaxFiles) { throw "Слишком много: $($chosen.Count) файлов, можно $($script:GuardMaxFiles). Выберите меньше программ." }
            foreach ($p in $chosen) { $bad = Get-GuardPathProblem $p; if ($bad) { throw "${p}: $bad" } }
            $code = Start-GuardElevated 'apply' (ConvertTo-GuardList $chosen) $seen.Mode
            if ($code -notin 0, 1, 2, 6) {  # окно закрыли крестиком: смотрим, что получилось на деле
                $now = Get-GuardState
                $open = @($chosen | Where-Object { $_ -notin $now.Programs })
                $code = if ($now.Pending) { 7 } elseif ($now.Whole -and -not $open) { 0 } elseif ($now.On) { 6 } else { 2 }
            }
            Write-Host $(switch ($code) {
                    0 { 'Защита включена. Выключить: «Выключить защиту.cmd».' }
                    1 { 'Защита не включена: причина была в окне администратора.' }
                    2 { 'Защита не включена. Новые правила сняты.' }
                    6 { 'Новое не включено. Что закрыто сейчас, покажет «Состояние защиты.cmd».' }
                    default { 'Окно закрыли без ответа. Новые правила снимутся сами, не позже чем через 6 минут. Быстрее — «Выключить защиту.cmd».' }
                })
        }
        'apply' {
            $paths = @(ConvertFrom-GuardList $List)
            Write-Host 'Закрываю выход мимо VPN для программ:'
            $paths | ForEach-Object { Write-Host "  $_" }
            switch (Enable-Guard $paths $Net) {
                'on' { Write-Host 'Готово: защита включена.' }
                'kept' { Write-Host 'Новые правила сняты. Прежняя защита осталась.'; $code = 6 }
                default { Write-Host 'Правила сняты. Защита выключена, сеть как раньше.'; $code = 2 }
            }
        }
        'off' {
            $code = Start-GuardElevated 'remove' '' ''
            if ($code -ne 0 -and -not (Get-GuardState).Rules) { $code = 0 }
            Write-Host $(if ($code -eq 0) { 'Защита выключена. Программы работают и без VPN.' } else { 'Не удалось выключить. Запустите ещё раз.' })
        }
        'remove' { Write-Host "Снято правил: $(Disable-Guard). Осталось: 0." }
        'status' {
            $s = Get-GuardState
            if ($s.On) {
                Write-Host $(if ($s.Whole) { 'Защита включена. Только через VPN выходят:' } else { 'Защита неполная, причина ниже. Правила есть для программ:' })
                $s.Programs | ForEach-Object { Write-Host "  $_" }
            } elseif ($s.Programs -or ($s.Rules -and -not $s.Pending)) { Write-Host 'Защита неполная: часть правил выключена или пропала. Включите её заново.' }
            elseif (-not $s.Rules) { Write-Host 'Защита выключена.' }
            if ($s.Bare) { Write-Host "Появился сетевой адаптер, который защита не перекрывает. Включите заново: $($s.Bare -join '; ')" }
            if ($s.Missing) { Write-Host "Программа переехала после обновления, защита её не видит. Включите заново: $($s.Missing -join '; ')" }
            if ($s.Fresh) { Write-Host "Есть новая версия или вторая копия закрытой программы, она открыта. Включите заново: $($s.Fresh -join '; ')" }
            if ($s.Old) { Write-Host 'Защиту включал прежний модуль. Включите заново: новый следит и за сетевыми адаптерами.' }
            if ($s.Pending) { Write-Host $(if ($s.Programs) { 'Есть ещё неподтверждённые правила: открыто окно включения или осталось лишнее. Окна нет — включите защиту заново.' } else { 'Включение не подтверждено: правила скоро снимутся сами.' }) }
            if ($s.Wall) { Write-Host $s.Wall }
            $past = @(if ($s.Rules) { Get-GuardPastVpn (Get-GuardNetwork) | Where-Object { $_ -in $s.Programs } })
            if ($past) { Write-Host "Есть старое соединение мимо VPN. Закройте и откройте программу: $($past -join '; ')" }
            $code = if (-not $s.Rules) { 3 } elseif (-not $s.Whole -or $past) { 4 } else { 0 }
        }
        'check' {
            $s = Get-GuardState
            if (-not $s.Rules) { Write-Host 'Защита выключена, проверять нечего.'; $code = 3; break }
            # Проверочная копия может быть закрыта, а выбранная программа — нет. Поэтому сначала сверяем правила всех программ.
            if (-not $s.Whole) { Write-Host 'Защита неполная. Причину покажет «Состояние защиты.cmd».'; $code = 4; break }
            $proof = Test-GuardBlock (Get-GuardNetwork) (Get-GuardUsedPaths (Get-GuardRunRules (Get-GuardConfirmed).Stamp) | Where-Object { $_ -in @(Get-GuardProbes) } | Select-Object -First 1)
            Write-Host @{ proven = 'Проверено: в обход VPN закрытая программа не выходит.'; leak = 'ОПАСНО: закрытая программа вышла мимо VPN. Правила не действуют.'; unknown = 'Проверить не удалось: обычная сеть уже закрыта вашим VPN или занята.' }[$proof]
            $code = @{ proven = 0; leak = 4; unknown = 5 }[$proof]
        }
    }
} catch { Write-Host "Ошибка: $($_.Exception.Message)"; $code = 1 }
if ($Window) { Write-Host ''; [void](Read-Host 'Нажмите Enter, чтобы закрыть окно') }
Exit-Guard $code
