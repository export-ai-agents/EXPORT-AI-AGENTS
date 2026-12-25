# Программы обхода блокировок, которые мешают голосу в Discord: ask — спросить и отключить, off — отключить, on — вернуть,
# novoice — вернуть без правила для голоса. apply-* запускает само окно администратора.
param(
    [Parameter(Mandatory = $true)][ValidateSet('ask', 'off', 'on', 'novoice', 'apply-off', 'apply-on', 'apply-novoice')][string]$Action,
    [string]$List, [switch]$Window
)
. (Join-Path $PSScriptRoot 'guard-common.ps1')
. (Join-Path $PSScriptRoot 'bypass-common.ps1')
$code = 0
Start-GuardOutput

function Start-BypassElevated([string]$What, [string[]]$Names) {
    $line = "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`" -Action apply-$What -Window"
    if ($Names) { $line += " -List $(ConvertTo-GuardList $Names)" }
    Write-Host 'Windows спросит разрешение администратора. Нажмите «Да» сами.'
    try { $p = Start-Process -FilePath (Join-Path $PSHOME 'powershell.exe') -Verb RunAs -ArgumentList $line -Wait -PassThru }
    catch { throw 'Разрешение не дано. Ничего не изменено.' }
    return $p.ExitCode
}
function Read-BypassYes([string]$Question) { return "$(Read-Host $Question)".Trim() -in 'да', 'д', 'yes', 'y' }

function Invoke-BypassBack([string]$What) {
    if ((Start-BypassElevated $What) -ne 0) { throw 'Вернуть не вышло: причина была в окне администратора.' }
    Write-Host $(if ($What -eq 'on') { 'Возвращено, как было.' } else { 'Возвращено без правила, которое ломает голос. Проверьте разговор в Discord.' })
}

# Работающее соединение VPN ничего не доказывает: без zapret может не открыться только новое.
function Confirm-BypassVpn([string]$Before) {
    Write-Host ''
    if ($Before -eq 'none') { Write-Host 'VPN сейчас выключен, поэтому его не проверяю. Включите VPN и запустите «Проверить VPN.cmd». Не открывается — «Вернуть обход блокировок.cmd».'; return }
    Write-Host 'Теперь выключите и снова включите VPN в своей программе: только так видно, открывается ли он без этой помощи.'
    Write-Host 'Чат с ИИ на это время может остановиться.'
    [void](Read-Host 'VPN включён снова? Нажмите Enter, начну проверку')
    & (Join-Path $PSHOME 'powershell.exe') -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'vpn-check.ps1') | Out-Host
    $result = $LASTEXITCODE
    if ($result -in 0, 5) { return }
    if ($result -notin 3, 4) { Write-Host 'Проверка не прошла до конца, поэтому о VPN ничего не известно. Запустите «Проверить VPN.cmd» позже.'; return }
    $soft = [bool]@(Get-BypassSaved | Where-Object { $_.Active -and $_.NoVoicePath })
    Write-Host ''
    Write-Host $(if ($result -eq 3) { 'Включённый VPN не найден. Не включается, хотя раньше включался, — ему могла помогать отключённая программа.' } else { 'VPN включён, но есть сбой, он назван выше. Раньше его не было — VPN могла помогать отключённая программа.' })
    Write-Host '  1 — вернуть, как было'
    if ($soft) { Write-Host '  2 — вернуть, но без правила, которое ломает голос' }
    $answer = "$(Read-Host 'Номер. Пустой ответ — оставить выключенной')".Trim()
    if ($answer -eq '1') { Invoke-BypassBack 'on' } elseif ($answer -eq '2' -and $soft) { Invoke-BypassBack 'novoice' }
    else { Write-Host 'Оставляю выключенной. Вернуть можно в любой момент: «Вернуть обход блокировок.cmd».' }
}

function Invoke-BypassOff([object]$Found) {
    $before = (Get-GuardNetwork).Mode
    $names = @($Found.Items | Where-Object { $_.Kind -eq 'service' -and ($_.Running -or $_.Start -eq 'Auto') } | ForEach-Object { $_.Name })
    $hand = @($Found.Items | Where-Object { $_.Kind -eq 'window' })
    if ($names) {
        if ((Start-BypassElevated 'off' $names) -ne 0) { throw 'Отключить не вышло: причина была в окне администратора.' }
        $now = Get-GuardBypass
        if (@($now.Items | Where-Object { $_.Name -in $names -and ($_.Running -or $_.Start -eq 'Auto') }) -or $now.State -eq 'unknown') { throw 'Не вижу, что программа отключилась. Запустите ещё раз.' }
        Write-Host 'Отключено. Вернуть: «Вернуть обход блокировок.cmd». Без VPN Discord и YouTube могут не открываться, тогда верните.'
    }
    if ($hand) {
        Write-Host "$(@($hand | ForEach-Object { $_.Title }) -join ', ') запущен не службой, а отдельно. Закройте его окно сами: чужие программы я не закрываю."
        [void](Read-Host 'Закрыли? Нажмите Enter')
        if (@((Get-GuardBypass).Items | Where-Object { $_.Kind -eq 'window' })) { Write-Host 'Программа ещё работает. Голос в Discord может не идти.'; return }
    }
    Confirm-BypassVpn $before
}

try {
    Assert-GuardPlatform
    if ($Action -like 'apply-*') { $env:PSModulePath = Join-Path $PSHOME 'Modules' }  # только системные команды
    switch ($Action) {
        'ask' {
            $found = Get-GuardBypass
            if ($found.State -eq 'unknown') { Write-Host "$(Get-BypassText $found). Если стоит zapret или GoodbyeDPI, голос в Discord через VPN может не идти." }
            if (-not $found.Ask) { break }
            Write-Host "У вас $(if ($found.State -eq 'running') { 'работает' } else { 'включается вместе с Windows' }) $(Get-BypassNames $found). Вместе с VPN он может ломать голос в Discord."
            if (Read-BypassYes 'Отключить? Вернуть можно в любой момент (да / нет)') { Invoke-BypassOff $found } else { Write-Host 'Ничего не меняю.' }
            Write-Host ''
        }
        'off' {
            $found = Get-GuardBypass
            if (-not $found.Ask) { Write-Host "Программы обхода блокировок: $(Get-BypassText $found). Отключать нечего."; $code = if ($found.State -eq 'unknown') { 1 } else { 3 }; break }
            Write-Host "Отключаю: $(Get-BypassNames $found). Файлы программы остаются на месте."
            if (Read-BypassYes 'Продолжить? (да / нет)') { Invoke-BypassOff $found } else { Write-Host 'Ничего не меняю.'; $code = 3 }
        }
        { $_ -in 'on', 'novoice' } {
            $saved = @(Get-BypassSaved | Where-Object { $_.Active -and ($Action -eq 'on' -or $_.NoVoicePath) })
            if (-not $saved) { Write-Host 'Возвращать нечего: этот модуль ничего не отключал или уже всё вернул.'; $code = 3; break }
            Invoke-BypassBack $Action
        }
        'apply-off' {
            $names = @(ConvertFrom-GuardList $List)
            Write-Host "Отключаю службы: $($names -join ', ')"
            Write-Host "Отключено: $(Disable-GuardBypass $names). Копия настроек: $(Get-BypassFile)"
        }
        'apply-on' { Write-Host "Возвращено служб: $(Restore-GuardBypass)" }
        'apply-novoice' { Write-Host "Возвращено служб без правила голоса: $(Restore-GuardBypass -NoVoice)" }
    }
} catch { Write-Host "Ошибка: $($_.Exception.Message)"; $code = 1 }
if ($Window) { Write-Host ''; [void](Read-Host 'Нажмите Enter, чтобы закрыть окно') }
Exit-Guard $code
