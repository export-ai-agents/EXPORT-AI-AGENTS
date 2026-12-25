# Проверка VPN делом: имена сайтов, сами сайты, страна выхода, дорога для голоса, программы мимо VPN. Ничего не меняет.
# Без включённого VPN никуда не обращается: сайты увидели бы обычный адрес человека.
. (Join-Path $PSScriptRoot 'guard-common.ps1')
. (Join-Path $PSScriptRoot 'bypass-common.ps1')
Start-GuardOutput
$script:CheckSites = @('https://www.wikipedia.org/', 'https://github.com/', 'https://www.cloudflare.com/cdn-cgi/trace')

# Имена выдуманные, поэтому Windows не берёт ответ из памяти. «Нет такого имени» — тоже ответ, плохо только молчание.
# Двадцать подряд: сломанная настройка может ответить на первые пять и замереть.
function Test-GuardNames([int]$Count = 20) {
    $silent = 0; $slow = 0
    for ($i = 0; $i -lt $Count; $i++) {
        $clock = [Diagnostics.Stopwatch]::StartNew()
        try { [void](Resolve-DnsName "$([guid]::NewGuid().ToString('N').Substring(0, 12)).example.com" -Type A -DnsOnly -QuickTimeout -ErrorAction Stop) }
        catch { if ("$($_.FullyQualifiedErrorId)" -notmatch 'DNS_ERROR_RCODE_NAME_ERROR|DNS_INFO_NO_RECORDS') { $silent++ } }
        if ($clock.Elapsed.TotalSeconds -gt 2) { $slow++ }
        if ($silent -ge 3) { break }
    }
    return [pscustomobject]@{ Asked = $i + [int]($silent -ge 3); Silent = $silent; Slow = $slow }
}

# Адрес сайта и дорога к нему. VPN-программа может пускать часть адресов мимо себя: такой сайт увидел бы обычный адрес человека.
function Get-GuardSiteWay([string]$Name, [object]$Net) {
    $ip = "$(Resolve-DnsName $Name -Type A -DnsOnly -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress } | Select-Object -First 1 -ExpandProperty IPAddress)"
    if (-not $ip) { return [pscustomobject]@{ Address = ''; Past = $false } }
    try { $i = [int](Find-NetRoute -RemoteIPAddress $ip -ErrorAction Stop | Select-Object -First 1).InterfaceIndex } catch { return [pscustomobject]@{ Address = ''; Past = $false } }
    return [pscustomobject]@{ Address = $ip; Past = $i -ne 1 -and $i -ne $Net.TunnelIndex }
}

function Get-GuardPage([string]$Url, [string]$Proxy, [string]$Address) {
    $env:NO_PROXY = ''; $env:no_proxy = ''  # иначе часть сайтов открылась бы мимо прокси
    # Адрес уже проверен: открываем именно его и никуда с него не переходим.
    $way = if ($Proxy) { @('--proxy', $Proxy) } else { @('--noproxy', '*', '--resolve', "$(([Uri]$Url).Host):443:$Address") }
    $text = & (Join-Path ([Environment]::SystemDirectory) 'curl.exe') -q -s -4 --max-time 10 -w '\nhttp=%{http_code}' @way $Url
    return "$($text -join "`n")"
}

# Из настроек Windows берём только прокси на этом компьютере: чужой в списке — это не VPN.
function Get-GuardLocalProxy([string]$Setting) {
    foreach ($part in $Setting -split ';') {
        if ($part -notmatch '^(?:(\w+)=)?(?:\w+://)?((?:127\.0\.0\.1|localhost|\[::1\]):\d+)/?$') { continue }
        if ($Matches[1] -eq 'socks') { return 'socks5h' + '://' + $Matches[2] }
        return $Matches[2]
    }
    return ''
}

# Второй вид адресов, IPv6: VPN может пропускать его мимо себя. Смотрим только путь, никуда не обращаемся.
function Test-GuardIPv6Past([object]$Net) {
    try { $i = [int](Find-NetRoute -RemoteIPAddress '2606:4700::1111' -ErrorAction Stop | Select-Object -First 1).InterfaceIndex } catch { return $false }
    return $i -ne 1 -and $i -ne $Net.TunnelIndex
}

if ($MyInvocation.InvocationName -eq '.') { return }
$bad = @(); $voice = ''
try {
    Assert-GuardPlatform
    $net = Get-GuardNetwork
    if ($net.Mode -eq 'none') { Write-Host $net.Problem; Write-Host 'Сайты не проверяю: они увидели бы ваш обычный адрес.'; Exit-Guard 3 }
    Write-Host "VPN: $(if ($net.Mode -eq 'tunnel') { 'включён, весь трафик идёт через него' } else { 'включён как прокси' })"
    $proxy = ''
    if ($net.Mode -eq 'proxy') {
        $proxy = Get-GuardLocalProxy "$((Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings').ProxyServer)"
        if (-not $proxy) { throw 'Не понял настройку прокси Windows. Сайты не проверяю.' }
    } else {
        $n = Test-GuardNames
        if ($n.Silent -or $n.Slow -gt 2) { $bad += "Имена сайтов: из $($n.Asked) без ответа $($n.Silent), медленно $($n.Slow)" } else { Write-Host "Имена сайтов: $($n.Asked) из $($n.Asked) находятся" }
    }
    if ($net.Mode -eq 'tunnel' -and (Test-GuardIPv6Past $net)) { $bad += 'Адреса IPv6 идут мимо VPN: часть сайтов видит ваш обычный адрес. Включите IPv6 в VPN-программе или выключите его в Windows' }
    $open = 0
    foreach ($url in $script:CheckSites) {
        $site = ([Uri]$url).Host; $way = $null
        if (-not $proxy) {
            $way = Get-GuardSiteWay $site $net
            if ($way.Past) { $bad += "Сайт $site идёт мимо VPN и увидел бы ваш обычный адрес. Не открываю"; continue }
            if (-not $way.Address) { $bad += "Не нашёлся адрес сайта $site"; continue }
        }
        $page = Get-GuardPage $url $proxy "$($way.Address)"
        if ($page -match 'http=[23]\d\d$') { $open++ } else { $bad += "Не открылся сайт $site" }
        if ($page -match '(?m)^loc=([A-Z]{2})\s*$') { Write-Host "Сайты видят страну: $($Matches[1])" }
    }
    Write-Host "Сайты: открылось $open из $($script:CheckSites.Count)"
    if (-not $open) { $bad += 'VPN включён, но ни один сайт не открылся. Подождите 5 минут и проверьте ещё раз. Повторяется — загрузите запасной профиль: вход к серверу могут временами отсеивать' }
    if ($open -and $net.Mode -eq 'tunnel') {
        $voice = Test-GuardVoice $net
        $bypass = Get-GuardBypass
        $who = if ($bypass.State -eq 'running') { "Работает $(Get-BypassNames $bypass), он может мешать: «Отключить обход блокировок.cmd»" } elseif ($bypass.State -eq 'unknown') { Get-BypassText $bypass } else { 'Работающих zapret и GoodbyeDPI нет, причина в другом: VPN-программа, сервер или провайдер' }
        switch ($voice) {
            'fine' { Write-Host 'Голос в Discord: дорога для него открыта' }
            'broken' { Write-Host "Голос в Discord: дорога для него закрыта. $who." }
            default { Write-Host "Голос в Discord: проверить не удалось, ответа нет ни на одном порту.$(if ($bypass.State -eq 'running') { " $who." })" }
        }
    }
    $state = Get-GuardState
    $past = @(Get-GuardPastVpn $net | ForEach-Object { Split-Path -Leaf $_ } | Select-Object -Unique)
    if ($state.Rules) {
        $closed = @($state.Programs | ForEach-Object { Split-Path -Leaf $_ })
        $leak = @($past | Where-Object { $_ -in $closed })
        if ($leak) { $bad += "Закрытая программа держит соединение мимо VPN, откройте её заново: $($leak -join ', ')" }
        if (-not $state.Whole) { $bad += 'Kill Switch неполный: причину покажет «Состояние защиты.cmd»' }
    }
    if ($past) { Write-Host "Сейчас выходят мимо VPN: $($past -join ', '). Сама VPN-программа в этом списке — обычное дело." }
} catch { Write-Host "Ошибка: $($_.Exception.Message)"; Exit-Guard 1 }
if ($bad) {
    $bad | ForEach-Object { Write-Host "ПЛОХО: $_" }
    Write-Host 'Началось после загрузки нового профиля? Верните прежний: папка %LOCALAPPDATA%\AiRulesKit\vpn-profile\Версии.'
    Exit-Guard 4
}
if ($voice -eq 'broken') { Write-Host 'Итог: VPN работает, но голос в Discord может не идти.'; Exit-Guard 5 }
Write-Host 'Итог: VPN работает.'
Exit-Guard 0
