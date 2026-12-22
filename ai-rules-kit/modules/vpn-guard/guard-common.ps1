# Общие функции защиты «только через VPN». Сам по себе файл ничего не меняет.
# Защита — запрещающие правила брандмауэра Windows для выбранных программ на обычной сети.
# Свои правила помечены группой. Чужие правила, DNS, файл hosts и настройки VPN модуль не меняет.
$ErrorActionPreference = 'Stop'
$script:GuardGroup = 'AiRulesKitVpnGuard'
$script:GuardTask = 'AiRulesKitVpnGuardUndo'
$script:GuardWaitSeconds = 180
$script:GuardUndoMinutes = 6
# Проверка один раз выходит по обычной сети, поэтому адрес один и без имени сайта: публичный сервер имён.
# Сайты, которыми человек пользуется через VPN, так проверять нельзя: они увидели бы его обычный адрес.
$script:GuardProbeUrls = @('http://1.1.1.1/')
# Все публичные адреса. Домашняя сеть, принтеры и сам компьютер остаются доступны.
$script:GuardPublic = @(
    '1.0.0.0-9.255.255.255', '11.0.0.0-100.63.255.255', '100.128.0.0-126.255.255.255',
    '128.0.0.0-169.253.255.255', '169.255.0.0-172.15.255.255', '172.32.0.0-192.167.255.255',
    '192.169.0.0-223.255.255.255', '2000::/3', '64:ff9b::/96')
# Пять чужих адресов: VPN может пускать отдельные адреса мимо себя, поэтому одного мало.
$script:GuardSample = @('9.9.9.9', '93.184.216.34', '142.250.74.46', '104.16.132.229', '151.101.1.140')
$script:GuardNotVpn = 'Multiplexor|Network Bridge|Hyper-V|VirtualBox|VMware|Bluetooth|Wi-Fi Direct|WAN Miniport|Loopback'
$script:GuardBrowserIds = @{
    chrome = @('Google Chrome', 'Chrome'); msedge = @('Microsoft Edge', 'MSEdge'); browser = @('Яндекс Браузер', 'Yandex')
    firefox = @('Firefox', ''); opera = @('Opera', 'Opera'); brave = @('Brave', 'Brave'); vivaldi = @('Vivaldi', 'Vivaldi')
}

# Известные программы, которым тоже нужен VPN. Files — полные пути, «*» заменяет имя одной папки. Package — приложение из Microsoft Store.
# Exe — имя файла: программа, открытая из другой папки, тоже найдётся.
$script:GuardAppList = @(
    @{ Name = 'Claude'; Kind = 'ИИ'; Exe = @('claude.exe'); Package = @('Claude'); Inside = @('app\claude.exe', 'app\resources\cowork-svc.exe')
        Files = @('%USERPROFILE%\.local\bin\claude.exe', '%LOCALAPPDATA%\AnthropicClaude\app-*\claude.exe', '%LOCALAPPDATA%\Packages\Claude_*\LocalCache\Roaming\Claude\claude-code\*\claude.exe') }
    @{ Name = 'ChatGPT и Codex'; Kind = 'ИИ'; Exe = @('ChatGPT.exe', 'codex.exe'); Package = @('OpenAI.Codex', 'OpenAI.ChatGPT-Desktop')
        Inside = @('app\ChatGPT.exe', 'app\Codex.exe', 'app\resources\codex.exe', 'app\resources\skydive\Skydive.exe')
        Files = @('%APPDATA%\npm\node_modules\@openai\codex\node_modules\@openai\*\vendor\*\bin\codex.exe', '%USERPROFILE%\.codex\.sandbox-bin\codex.exe') }
    @{ Name = 'Antigravity'; Kind = 'ИИ'; Exe = @('Antigravity.exe', 'agy.exe')
        Files = @('%LOCALAPPDATA%\Programs\Antigravity\Antigravity.exe', '%LOCALAPPDATA%\Programs\Antigravity\resources\bin\language_server.exe', '%LOCALAPPDATA%\Microsoft\WinGet\Packages\Google.AntigravityCLI_*\agy.exe') }
    @{ Name = 'Cursor'; Kind = 'ИИ'; Exe = @('Cursor.exe'); Files = @('%LOCALAPPDATA%\Programs\cursor\Cursor.exe', '%ProgramFiles%\cursor\Cursor.exe') }
    @{ Name = 'Orca'; Kind = 'ИИ'; Exe = @('Orca.exe', 'orca-sidecar.exe'); Files = @('%LOCALAPPDATA%\Programs\Orca\Orca.exe', '%LOCALAPPDATA%\Programs\Orca\resources\bin\orca-sidecar.exe') }
    @{ Name = 'Discord'; Kind = 'общение'; Exe = @('Discord.exe'); Files = @('%LOCALAPPDATA%\Discord\Discord.exe', '%LOCALAPPDATA%\Discord\Update.exe', '%LOCALAPPDATA%\Discord\*\Discord.exe', '%LOCALAPPDATA%\Discord\*\discord_media.exe') }
    @{ Name = 'Telegram'; Kind = 'общение'; Exe = @('Telegram.exe'); Package = @('TelegramMessengerLLP.TelegramDesktop'); Inside = @('Telegram.exe'); Files = @('%APPDATA%\Telegram Desktop\Telegram.exe') }
    @{ Name = 'Spotify'; Kind = 'музыка'; Exe = @('Spotify.exe'); Package = @('SpotifyAB.SpotifyMusic'); Inside = @('Spotify.exe'); Files = @('%APPDATA%\Spotify\Spotify.exe') }
)
# В папке с «*» может лежать сколько угодно старых версий: берём самые новые.
$script:GuardNewest = 5
$script:GuardMaxFiles = 80

# Помощник читает вывод через перенаправление: ему нужен UTF-8. Кодировку окна потом возвращаем.
$script:GuardEncoding = [Console]::OutputEncoding
function Start-GuardOutput { if ([Console]::IsOutputRedirected) { [Console]::OutputEncoding = New-Object Text.UTF8Encoding $false } }
function Exit-Guard([int]$Code) { if ([Console]::IsOutputRedirected) { [Console]::OutputEncoding = $script:GuardEncoding }; exit $Code }

function Test-GuardAdmin {
    return ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Assert-GuardPlatform([string]$Platform = [Environment]::OSVersion.Platform) {
    if ($Platform -ne 'Win32NT') { throw 'Модуль работает только в Windows 10 и 11.' }
}

function Get-GuardDataDir { return Join-Path ([Environment]::GetFolderPath('CommonApplicationData')) 'AiRulesKitVpnGuard' }


# ---------- сеть ----------

# Mode: tunnel (весь трафик через VPN), proxy (VPN работает как прокси на этом компьютере), none.
function Get-GuardNetwork {
    $adapters = @(Get-NetAdapter -IncludeHidden -ErrorAction Stop | Where-Object { "$($_.Status)" -eq 'Up' })
    $hits = @{}
    foreach ($ip in $script:GuardSample) {
        try { $i = [int](Find-NetRoute -RemoteIPAddress $ip -ErrorAction Stop | Select-Object -First 1).InterfaceIndex } catch { continue }
        $hits[$i] = 1 + [int]$hits[$i]
    }
    $result = [pscustomobject]@{ Mode = 'none'; Tunnel = ''; TunnelIndex = 0; EthernetLike = $false; Problem = ''; Unknown = $false }
    $best = $hits.GetEnumerator() | Sort-Object Value -Descending | Select-Object -First 1
    if ($best -and $best.Value -ge 3) {
        $a = $adapters | Where-Object { [int]$_.ifIndex -eq $best.Key } | Select-Object -First 1
        if ($a) {
            if (-not $a.HardwareInterface -and "$($a.InterfaceDescription)" -notmatch $script:GuardNotVpn) {
                $result.Mode = 'tunnel'; $result.Tunnel = "$($a.Name)"; $result.TunnelIndex = [int]$best.Key
                $result.EthernetLike = [int]$a.InterfaceType -eq 6
            }
        } else {
            # Соединение без адаптера: встроенный VPN Windows или PPPoE — обычный интернет по логину.
            $vpn = @(Get-VpnConnection -ErrorAction SilentlyContinue) + @(Get-VpnConnection -AllUserConnection -ErrorAction SilentlyContinue)
            $up = $vpn | Where-Object { "$($_.ConnectionStatus)" -eq 'Connected' } | Select-Object -First 1
            if ($up) { $result.Mode = 'tunnel'; $result.Tunnel = "$($up.Name)"; $result.TunnelIndex = [int]$best.Key }
            else { $result.Unknown = $true }
        }
    }
    # Путь в интернет без адаптера рядом с VPN — PPPoE. Правила «кабель и Wi-Fi» его не закрывают.
    $known = @($adapters | ForEach-Object { [int]$_.ifIndex }) + $result.TunnelIndex + 1  # 1 — сам компьютер
    foreach ($r in @(Get-NetRoute -DestinationPrefix '0.0.0.0/0', '::/0' -ErrorAction SilentlyContinue)) {
        if ([int]$r.InterfaceIndex -notin $known) { $result.Unknown = $true }
    }
    if ($result.Unknown) {
        $result.Mode = 'none'
        $result.Problem = 'Интернет идёт через соединение, которое я не узнал (возможно, PPPoE на самом компьютере). Защита для него не подходит.'
    }
    if ($result.Mode -eq 'none' -and -not $result.Problem) {
        $p = Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings' -ErrorAction SilentlyContinue
        if ($p.ProxyEnable -eq 1 -and "$($p.ProxyServer)" -match '(^|=|//)(127\.0\.0\.1|localhost|\[::1\]):\d+') { $result.Mode = 'proxy' }
        else { $result.Problem = 'Включённый VPN не найден. Включите свой VPN и повторите. VPN-расширение внутри браузера не подходит: оно работает только в самом браузере.' }
    }
    return $result
}

# На каких адаптерах запрещать. Обычно — по типу «кабель и Wi-Fi»: новый адаптер тоже попадёт под запрет.
# VPN, похожий на кабель, так перекрыть нельзя: закрылся бы и он. Тогда — по именам остальных адаптеров.
function Get-GuardPlainAdapters([object]$Net) {
    return @(Get-NetAdapter -IncludeHidden -ErrorAction Stop | Where-Object {
            [int]$_.ifIndex -ne $Net.TunnelIndex -and ($_.HardwareInterface -or "$($_.InterfaceDescription)" -match 'Hyper-V|Bluetooth|Multiplexor|Network Bridge') })
}
function Get-GuardBindings([object]$Net) {
    $plain = @(Get-GuardPlainAdapters $Net)
    if ($Net.EthernetLike) {
        $names = @($plain | ForEach-Object { "$($_.Name)" } | Select-Object -Unique)
        if (-not $names) { throw 'Не нашёл обычных сетевых адаптеров.' }
        return @($names | ForEach-Object { @{ InterfaceAlias = $_ } })
    }
    $out = @(@{ InterfaceType = @('Wired', 'Wireless') })
    foreach ($a in $plain) { if ([int]$a.InterfaceType -notin 6, 71) { $out += @{ InterfaceAlias = "$($a.Name)" } } }
    return $out
}

function Get-GuardFirewallProblem {
    $svc = Get-Service -Name MpsSvc -ErrorAction SilentlyContinue
    if (-not $svc -or "$($svc.Status)" -ne 'Running') { return 'Служба брандмауэра Windows не работает. Защита не сработает.' }
    foreach ($p in @(Get-NetFirewallProfile -PolicyStore ActiveStore -ErrorAction Stop)) {
        if ("$($p.Enabled)" -ne 'True') { return "Брандмауэр Windows выключен (профиль $($p.Name)). Защита не сработает." }
        if ("$($p.AllowLocalFirewallRules)" -eq 'False') { return 'Компьютером управляет организация: свои правила брандмауэра запрещены.' }
    }
    return ''
}

# ---------- браузеры ----------

# Короткое имя папки (PROGRA~1) раскрываем: брандмауэр и список открытых программ знают только полное.
function Get-GuardLongPath([string]$Path) {
    $full = [Environment]::ExpandEnvironmentVariables($Path)
    if ($full -match '~\d') {
        # «*» .NET в пути не принимает: раскрываем целые папки до неё.
        $star = $full.IndexOf('*')
        $cut = if ($star -lt 0) { $full.Length } else { $full.LastIndexOf('\', $star) }
        if ($full.Substring(0, $cut) -match '~\d') { try { $full = [IO.Path]::GetFullPath($full.Substring(0, $cut)) + $full.Substring($cut) } catch {} }
    }
    return $full
}
function Get-GuardCommandPath([string]$Command) {
    if ($Command -match '^\s*"([^"]+\.exe)"') { return Get-GuardLongPath $Matches[1] }
    if ($Command -match '^\s*(.+?\.exe)(\s|$)') { return Get-GuardLongPath $Matches[1] }
    return ''
}

# Возвращает $null или причину отказа. Системные программы закрывать нельзя: сломается не браузер, а Windows.
function Get-GuardPathProblem([string]$Path) {
    if ($Path -notmatch '^[A-Za-z]:\\[^"*?<>|]+\.exe$') { return 'нужен полный путь к файлу .exe на этом компьютере' }
    try { $full = [IO.Path]::GetFullPath($Path) } catch { return 'неверный путь' }
    if ($full -ne $Path) { return 'путь должен быть полным, без «..»' }
    $win = [Environment]::GetFolderPath('Windows').TrimEnd('\') + '\'
    if ($full.StartsWith($win, [StringComparison]::OrdinalIgnoreCase)) { return 'это программа Windows, её закрывать нельзя' }
    if (-not (Test-Path -LiteralPath $full -PathType Leaf)) { return 'файл не найден' }
    return $null
}

function ConvertFrom-Rot13([string]$Text) {
    return -join ($Text.ToCharArray() | ForEach-Object {
            if ($_ -cmatch '[a-z]') { [char](97 + (([int]$_ - 97 + 13) % 26)) }
            elseif ($_ -cmatch '[A-Z]') { [char](65 + (([int]$_ - 65 + 13) % 26)) } else { $_ } })
}

# Windows сама считает, сколько времени программа была на экране. Берём только строки найденных браузеров.
function Get-GuardUsage([object[]]$Browsers) {
    $total = @{}
    $key = Get-Item 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\UserAssist\{CEBFF5CD-ACE2-4F4F-9178-9926F41749EA}\Count' -ErrorAction SilentlyContinue
    if (-not $key) { return $total }
    foreach ($raw in $key.GetValueNames()) {
        $name = ConvertFrom-Rot13 $raw
        foreach ($b in $Browsers) {
            $tail = ($b.Path -split '\\' | Select-Object -Last 3) -join '\'
            $mine = $name.EndsWith("\$tail", [StringComparison]::OrdinalIgnoreCase)
            foreach ($id in $b.Ids) {
                if ($id -and ($name -eq $id -or $name.StartsWith("$id.", [StringComparison]::OrdinalIgnoreCase)) -and $name -notmatch 'Telemost') { $mine = $true }
            }
            if (-not $mine) { continue }
            $data = [byte[]]$key.GetValue($raw)
            if ($data.Length -ge 16) { $total[$b.Path] = [long]$total[$b.Path] + [Math]::Max(0, [BitConverter]::ToInt32($data, 12)) }
        }
    }
    return $total
}

function Get-GuardBrowsers {
    $found = [ordered]@{}
    foreach ($root in 'HKLM:\SOFTWARE\Clients\StartMenuInternet', 'HKCU:\SOFTWARE\Clients\StartMenuInternet', 'HKLM:\SOFTWARE\WOW6432Node\Clients\StartMenuInternet') {
        foreach ($k in @(Get-ChildItem $root -ErrorAction SilentlyContinue)) {
            $path = Get-GuardCommandPath "$((Get-ItemProperty "$($k.PSPath)\shell\open\command" -ErrorAction SilentlyContinue).'(default)')"
            if (-not $path -or $path -match '\\iexplore\.exe$') { continue }
            # Opera: в списке Windows стоит программа запуска, а сеть открывает opera.exe рядом с ней.
            $files = @($path)
            if ($path -match '\\launcher\.exe$') {
                $dir = Split-Path -Parent $path
                $files = @(Get-ChildItem -LiteralPath $dir -Filter opera.exe -File -Recurse -Depth 1 -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName })
            }
            foreach ($f in $files) {
                if (Get-GuardPathProblem $f) { continue }
                if ($found.Contains($f.ToLowerInvariant())) { continue }
                $exe = [IO.Path]::GetFileNameWithoutExtension($f).ToLowerInvariant()
                $known = $script:GuardBrowserIds[$exe]
                $title = if ($known) { $known[0] } else { "$([Diagnostics.FileVersionInfo]::GetVersionInfo($f).ProductName)" }
                if (-not $title) { $title = $exe }
                $ids = @(if ($known) { $known[1] })
                if ($k.PSChildName -match '^Firefox-([0-9A-F]{8,})$') { $ids += $Matches[1] }
                $found[$f.ToLowerInvariant()] = [pscustomobject]@{ Name = $title; Path = $f; Ids = $ids; Main = $false; Running = $false; Percent = 0 }
            }
        }
    }
    $list = @($found.Values)
    $prog = "$((Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice' -ErrorAction SilentlyContinue).ProgId)"
    $main = ''
    if ($prog -match '^[\w.\-]+$') { $main = Get-GuardCommandPath "$((Get-ItemProperty "Registry::HKEY_CLASSES_ROOT\$prog\shell\open\command" -ErrorAction SilentlyContinue).'(default)')" }
    $running = @(Get-Process -ErrorAction SilentlyContinue | ForEach-Object { try { $_.Path } catch {} } | Where-Object { $_ } | Select-Object -Unique)
    $usage = Get-GuardUsage $list
    $sum = [long](($usage.Values | Measure-Object -Sum).Sum)
    foreach ($b in $list) {
        $b.Main = [bool]$main -and ($b.Path -eq $main -or ($main -match '\\launcher\.exe$' -and $b.Path.StartsWith((Split-Path -Parent $main) + '\', [StringComparison]::OrdinalIgnoreCase)))
        $b.Running = $running -contains $b.Path
        if ($sum -gt 0) { $b.Percent = [int][Math]::Round(100 * [long]$usage[$b.Path] / $sum) }
    }
    return @($list | Sort-Object @{ Expression = 'Main'; Descending = $true }, @{ Expression = 'Percent'; Descending = $true }, Name)
}

# ---------- другие программы ----------

function Get-GuardRunning { return @(Get-Process -ErrorAction SilentlyContinue | ForEach-Object { try { $_.Path } catch {} } | Where-Object { $_ } | Select-Object -Unique) }

function Get-GuardAppFiles([hashtable]$App, [string[]]$Running) {
    $files = @()
    foreach ($p in @($App.Files)) {
        $files += @(Get-Item -Path (Get-GuardLongPath $p) -ErrorAction SilentlyContinue | Where-Object { -not $_.PSIsContainer } |
                Sort-Object LastWriteTime -Descending | Select-Object -First $script:GuardNewest | ForEach-Object { $_.FullName })
    }
    foreach ($name in @($App.Package | Where-Object { $_ })) {
        foreach ($place in @(Get-AppxPackage -Name $name -ErrorAction SilentlyContinue | ForEach-Object { $_.InstallLocation } | Where-Object { $_ })) {
            $files += @($App.Inside | ForEach-Object { Join-Path $place $_ })
        }
    }
    $files += @($Running | Where-Object { (Split-Path -Leaf $_) -in $App.Exe })
    return @($files | Where-Object { -not (Get-GuardPathProblem $_) } | Sort-Object -Unique)
}

# Браузеры и другие программы одним списком. У одной программы может быть несколько файлов: закрываются все.
function Get-GuardPrograms {
    # Две копии одного браузера — один пункт: иначе вторая осталась бы открытой, а человек об этом не узнал.
    $web = [ordered]@{}
    foreach ($b in @(Get-GuardBrowsers)) {
        $one = $web["$($b.Name)"]
        if (-not $one) { $web["$($b.Name)"] = [pscustomobject]@{ Name = $b.Name; Kind = 'браузер'; Paths = @($b.Path); Main = $b.Main; Running = $b.Running; Percent = $b.Percent }; continue }
        $one.Paths += $b.Path; $one.Main = $one.Main -or $b.Main; $one.Running = $one.Running -or $b.Running; $one.Percent += $b.Percent
    }
    $list = @($web.Values)
    $running = @(Get-GuardRunning)
    foreach ($app in $script:GuardAppList) {
        $files = @(Get-GuardAppFiles $app $running)
        if ($files) { $list += [pscustomobject]@{ Name = $app.Name; Kind = $app.Kind; Paths = $files; Main = $false; Running = [bool]@($files | Where-Object { $_ -in $running }).Count; Percent = 0 } }
    }
    return $list
}

# Пометки для списка: вид, основной ли, открыта ли, выходит ли сейчас мимо VPN, закрыта ли уже защитой.
function Get-GuardMarks([object]$Item, [string[]]$Past, [string[]]$Closed) {
    return @($Item.Kind; if (@($Item.Paths | Where-Object { $_ -in $Closed }).Count) { 'есть правило защиты' }; if ($Item.Kind -eq 'браузер' -and $Item.Paths.Count -gt 1) { "копий: $($Item.Paths.Count)" }; if ($Item.Main) { 'основной' }; if ($Item.Percent) { "≈$($Item.Percent) % времени" }; if ($Item.Running) { 'открыта сейчас' }
        if (@($Item.Paths | Where-Object { $_ -in $Past }).Count) { 'сейчас выходит мимо VPN' })
}

function Test-GuardPublicAddress([string]$Ip) {
    if ($Ip -match ':') { return $Ip -match '^([23][0-9a-f]{3}:|64:ff9b:)' }
    return $Ip -match '^\d+(\.\d+){3}$' -and $Ip -notmatch '^(0|10|127|22[4-9]|2[3-5]\d)\.|^169\.254\.|^192\.168\.|^172\.(1[6-9]|2\d|3[01])\.|^100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.'
}

# Файлы программ, у которых прямо сейчас открыто соединение с интернетом мимо VPN. Адреса сайтов не показываем.
function Get-GuardPastVpn([object]$Net) {
    $plain = @(Get-NetAdapter -ErrorAction SilentlyContinue | Where-Object { "$($_.Status)" -eq 'Up' -and $_.HardwareInterface -and [int]$_.ifIndex -ne $Net.TunnelIndex } | ForEach-Object { [int]$_.ifIndex })
    $own = @(Get-NetIPAddress -ErrorAction SilentlyContinue | Where-Object { [int]$_.InterfaceIndex -in $plain } | ForEach-Object { "$($_.IPAddress)" -replace '%.*$' })
    $ids = @(Get-NetTCPConnection -State Established -ErrorAction SilentlyContinue | Where-Object { "$($_.LocalAddress)" -in $own -and (Test-GuardPublicAddress "$($_.RemoteAddress)") } | ForEach-Object { [int]$_.OwningProcess } | Select-Object -Unique)
    return @($ids | ForEach-Object { try { (Get-Process -Id $_ -ErrorAction Stop).Path } catch {} } | Where-Object { $_ } | Select-Object -Unique)
}

# ---------- правила ----------

# Проверочная программа — одна из двух копий curl. Новое включение берёт свободную: на ней нет прежнего запрета.
function Get-GuardProbes { return @('probe-a.exe', 'probe-b.exe' | ForEach-Object { Join-Path (Get-GuardDataDir) $_ }) }
function Get-GuardUsedPaths([object[]]$Rules = @(Get-GuardRules)) {
    if (-not $Rules) { return @() }
    return @($Rules | Get-NetFirewallApplicationFilter | ForEach-Object { "$($_.Program)" } | Where-Object { $_ } | Select-Object -Unique)
}
function Get-GuardFreeProbe { $used = @(Get-GuardUsedPaths); return Get-GuardProbes | Where-Object { $_ -notin $used } | Select-Object -First 1 }

# Ошибка чтения — не «правил нет»: иначе выключение сообщило бы об успехе, а запрет остался.
function Get-GuardRules {
    $why = $null
    $rules = @(Get-NetFirewallRule -Group $script:GuardGroup -ErrorAction SilentlyContinue -ErrorVariable why)
    $bad = @($why | Where-Object { $_ -and "$($_.FullyQualifiedErrorId)" -notmatch 'NotFound' })
    if ($bad) { throw "Не удалось прочитать правила брандмауэра: $($bad[0].Exception.Message)" }
    return $rules
}

# Обновление может положить браузер в новую папку рядом со старой. Старый путь тогда ещё есть, а новый не закрыт.
function Get-GuardFresh([string[]]$Protected, [string[]]$Current) {
    # Папка с номером версии: номер убираем и сравниваем остальной путь. Без номера это другая программа.
    $family = { param($p) (Split-Path -Parent $p) -replace '\d+(\.\d+)+[^\\]*(?=\\|$)', '#' }
    $families = @($Protected | ForEach-Object { (& $family $_) + '|' + (Split-Path -Leaf $_) } | Where-Object { $_ -match '#' })
    return @($Current | Where-Object { $_ -notin $Protected -and ((& $family $_) + '|' + (Split-Path -Leaf $_)) -in $families })
}

# Незакрытые файлы закрытых программ: новая версия в другой папке или вторая копия той же программы.
function Get-GuardOpenFiles([string[]]$Protected, [object[]]$Items) {
    $more = @($Items | Where-Object { @($_.Paths | Where-Object { $_ -in $Protected }).Count } | ForEach-Object { $_.Paths } | Where-Object { $_ -notin $Protected })
    return @(@(Get-GuardFresh $Protected @($Items | ForEach-Object { $_.Paths })) + $more | Select-Object -Unique)
}

# Что закрыто сейчас останется закрытым и при новом выборе: закрытые программы, их новые версии и вторые копии.
function Get-GuardKept([object]$State, [string[]]$Chosen) {
    return @(@($State.Programs | Where-Object { $_ -notin $State.Missing }) + @($State.Fresh) | Where-Object { $_ -and $_ -notin $Chosen } | Select-Object -Unique)
}

# Какие адаптеры перекрыты: имена и отдельная пометка «кабель и Wi-Fi». Записывается при подтверждении.
$script:GuardByType = '*'
function ConvertTo-GuardCover([object[]]$Bindings) { return ConvertTo-GuardList @($Bindings | ForEach-Object { if ($_.InterfaceType) { $script:GuardByType } else { "$($_.InterfaceAlias)" } }) }

# Обычные адаптеры, которых защита не перекрывает: появились или переименованы после включения.
function Get-GuardBare([string[]]$Cover, [object]$Net) {
    if (-not $Cover) { return @() }
    return @(Get-GuardPlainAdapters $Net | Where-Object { "$($_.Name)" -notin $Cover -and -not ($script:GuardByType -in $Cover -and [int]$_.InterfaceType -in 6, 71) } | ForEach-Object { "$($_.Name)" } | Select-Object -Unique)
}

# On — подтверждённые правила целы. Whole — защита действительно полная: только это слово можно показывать как «включена».
function Get-GuardState {
    $rules = @(Get-GuardRules)
    $probes = @(Get-GuardProbes)
    # Считаются только подтверждённые правила: остальные скоро снимутся сами.
    $yes = Get-GuardConfirmed
    $sure = @(if ($yes.Stamp) { $rules | Where-Object { "$($_.Name)" -like "$($script:GuardGroup)-$($yes.Stamp)-*" } })
    $paths = @(Get-GuardUsedPaths $sure | Where-Object { $_ -notin $probes })
    $off = @($sure | Where-Object { "$($_.Enabled)" -ne 'True' -or "$($_.Action)" -ne 'Block' })
    # Сколько правил подтвердил человек, столько и должно быть. Пропало одно — какая-то программа открыта.
    $lost = [Math]::Max(0, $yes.Count - $sure.Count)
    if (-not $rules) { $lost = 0 }
    $state = [pscustomobject]@{
        On = [bool]$paths -and -not $off -and -not $lost; Whole = $false; Rules = $rules.Count; Programs = $paths; Damaged = $off.Count; Lost = $lost
        Missing = @($paths | Where-Object { -not (Test-Path -LiteralPath $_ -PathType Leaf) })
        Fresh = @(if ($paths) { Get-GuardOpenFiles $paths @(Get-GuardPrograms) })
        Bare = @(if ($paths) { Get-GuardBare $yes.Cover (Get-GuardNetwork) })
        Old = [bool]$paths -and -not $yes.Cover  # включена модулем 1.0 или 1.1.0: какие адаптеры перекрыты, не записано
        Wall = $(if ($rules) { Get-GuardFirewallProblem } else { '' })
        Pending = $rules.Count -gt $sure.Count
    }
    $state.Whole = $state.On -and -not $state.Missing -and -not $state.Fresh -and -not $state.Bare -and -not $state.Old -and -not $state.Wall
    return $state
}

# Правила одного включения помечены своим номером. Прежние остаются, пока человек не подтвердил новые.
function New-GuardStamp { return [guid]::NewGuid().ToString('N').Substring(0, 8) }
function Get-GuardRunRules([string]$Stamp) { return @(Get-GuardRules | Where-Object { "$($_.Name)" -like "$($script:GuardGroup)-$Stamp-*" }) }

function Add-GuardRules([string]$Stamp, [string[]]$Programs, [object[]]$Bindings) {
    $n = 0
    foreach ($p in $Programs) {
        foreach ($b in $Bindings) {
            New-NetFirewallRule -Name "$($script:GuardGroup)-$Stamp-$n" -Group $script:GuardGroup `
                -DisplayName "Только через VPN: $([IO.Path]::GetFileName($p))" -Description 'Модуль VPN набора правил ИИ. Снимается файлом «Выключить защиту.cmd».' `
                -Direction Outbound -Action Block -Program $p -RemoteAddress $script:GuardPublic -Profile Any -Enabled True -ErrorAction Stop @b | Out-Null
            $n++
        }
    }
    return $n
}

function Assert-GuardRun([string]$Stamp, [int]$Count) {
    $live = @(Get-GuardRunRules $Stamp | Where-Object { "$($_.Enabled)" -eq 'True' })
    if ($live.Count -ne $Count) { throw 'Пока окно ждало ответа, правила уже сняты. Включите защиту ещё раз.' }
}

function Remove-GuardRun([string]$Stamp) {
    $mine = @(Get-GuardRunRules $Stamp)
    if ($mine) { $mine | Remove-NetFirewallRule -ErrorAction Stop }
    if (@(Get-GuardRunRules $Stamp).Count) { throw 'Не удалось снять новые правила. Запустите «Выключить защиту.cmd».' }
}

function Remove-GuardRules {
    $rules = @(Get-GuardRules)
    if ($rules) { $rules | Remove-NetFirewallRule -ErrorAction Stop }
    $left = @(Get-GuardRules).Count
    if ($left) { throw "Осталось правил: $left. Откройте «Монитор брандмауэра Защитника Windows», группа $($script:GuardGroup)." }
    return @($rules).Count
}

# ---------- страховка ----------

# Папка, куда пишет только администратор: оттуда запускается проверочная программа.
function Initialize-GuardDataDir([string]$Path = (Get-GuardDataDir)) {
    $admins = New-Object Security.Principal.SecurityIdentifier 'S-1-5-32-544'
    $system = New-Object Security.Principal.SecurityIdentifier 'S-1-5-18'
    $users = New-Object Security.Principal.SecurityIdentifier 'S-1-5-32-545'
    if (-not (Test-Path -LiteralPath $Path)) {
        $acl = New-Object Security.AccessControl.DirectorySecurity
        $acl.SetAccessRuleProtection($true, $false)
        $acl.SetOwner($admins)
        foreach ($who in @($admins, 'FullControl'), @($system, 'FullControl'), @($users, 'ReadAndExecute')) {
            $acl.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule($who[0], $who[1], 'ContainerInherit,ObjectInherit', 'None', 'Allow')))
        }
        [void][IO.Directory]::CreateDirectory($Path, $acl)
    }
    $item = Get-Item -LiteralPath $Path -Force
    $owner = $item.GetAccessControl('Owner').GetOwner([Security.Principal.SecurityIdentifier]).Value
    if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -or $owner -notin 'S-1-5-32-544', 'S-1-5-18') {
        throw "Папку $Path создал не администратор. Не пользуюсь ею."
    }
    return $Path
}

function Save-GuardFirewallCopy([string]$Folder) {
    $file = Join-Path $Folder ("firewall-{0:yyyyMMdd-HHmmss}.wfw" -f (Get-Date))
    & (Join-Path ([Environment]::SystemDirectory) 'netsh.exe') advfirewall export $file | Out-Null
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $file)) { throw 'Не удалось сохранить копию брандмауэра. Ничего не меняю.' }
    return $file
}

# Одноразовая задача: снимет новые правила сама, если окно закрыли, компьютер перезагрузили или человек не ответил.
# Команда записана прямо в задаче, поэтому подменить файл нельзя.
# Не вышло (служба брандмауэра ещё не запустилась) — пробует десять раз, а сама задача остаётся до следующего запуска компьютера.
# Задачу более нового включения не трогает: в ней другой номер.
function Register-GuardUndo([string]$Stamp) {
    $cmd = "foreach (`$i in 1..10) { try { Get-NetFirewallRule -ErrorAction Stop | Where-Object { `$_.Name -like '$($script:GuardGroup)-$Stamp-*' } | Remove-NetFirewallRule -ErrorAction Stop; if (@(Get-ScheduledTask -TaskName '$($script:GuardTask)' | ForEach-Object { `$_.Actions } | Where-Object { `$_.Arguments -like '*$Stamp*' }).Count) { Unregister-ScheduledTask -TaskName '$($script:GuardTask)' -Confirm:`$false -ErrorAction Stop }; break } catch { Start-Sleep -Seconds 30 } }"
    $exe = Join-Path ([Environment]::SystemDirectory) 'WindowsPowerShell\v1.0\powershell.exe'
    $action = New-ScheduledTaskAction -Execute $exe -Argument "-NoProfile -NonInteractive -WindowStyle Hidden -Command `"$cmd`""
    $triggers = @((New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes($script:GuardUndoMinutes)), (New-ScheduledTaskTrigger -AtStartup))
    $set = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
    $who = New-ScheduledTaskPrincipal -UserId 'S-1-5-18' -LogonType ServiceAccount -RunLevel Highest
    Register-ScheduledTask -TaskName $script:GuardTask -Action $action -Trigger $triggers -Settings $set -Principal $who -Force -ErrorAction Stop | Out-Null
}

# Номер включения, на которое человек ответил «да». Задачу администратора обычный пользователь может не видеть, а этот файл видит.
function Get-GuardConfirmFile { return Join-Path (Get-GuardDataDir) 'confirmed.txt' }
# Первая строка — номер, вторая — число правил, третья — перекрытые адаптеры.
# Модуль 1.0 писал только номер, 1.1.0 — без адаптеров: число тогда не сверяем, а защиту просим включить заново.
function Get-GuardConfirmed {
    $file = Get-GuardConfirmFile
    $lines = @(if (Test-Path -LiteralPath $file) { [IO.File]::ReadAllText($file) -split '\s+' | Where-Object { $_ } })
    return [pscustomobject]@{ Stamp = "$($lines | Select-Object -First 1)"; Count = [int]("$($lines | Select-Object -Skip 1 -First 1)" -replace '\D')
        Cover = @($lines | Select-Object -Skip 2 -First 1 | ForEach-Object { ConvertFrom-GuardList $_ }) }
}
function Save-GuardConfirmed([string]$Stamp, [int]$Count, [object[]]$Bindings) {
    $file = Get-GuardConfirmFile
    [IO.File]::WriteAllText("$file.new", "$Stamp`r`n$Count`r`n$(ConvertTo-GuardCover $Bindings)")
    Move-Item -LiteralPath "$file.new" -Destination $file -Force  # целый файл или прежний, но не половина
}
function Get-GuardUnanswered {
    $yes = (Get-GuardConfirmed).Stamp
    return @(Get-GuardRules | Where-Object { -not $yes -or "$($_.Name)" -notlike "$($script:GuardGroup)-$yes-*" })
}
# Прошлое окно закрыли без ответа: его правила снимаем сейчас, иначе новая страховка о них не узнает.
function Clear-GuardUnanswered {
    $rules = @(Get-GuardUnanswered)
    if ($rules) { $rules | Remove-NetFirewallRule -ErrorAction Stop }
    Unregister-GuardUndo
}

function Unregister-GuardUndo {
    if (Get-ScheduledTask -TaskName $script:GuardTask -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $script:GuardTask -Confirm:$false -ErrorAction Stop
    }
}

# ---------- проверка делом ----------

function Invoke-GuardCurl([string]$Exe, [string]$Url, [string]$Address) {
    $code = & $Exe -q -s -o NUL -w '%{http_code}' --max-time 5 --noproxy '*' --interface $Address $Url
    return $LASTEXITCODE -eq 0 -and "$code" -match '^[23]\d\d$'
}

function Get-GuardPlainAddress([int]$TunnelIndex) {
    foreach ($a in @(Get-NetAdapter -ErrorAction SilentlyContinue | Where-Object { "$($_.Status)" -eq 'Up' -and $_.HardwareInterface -and [int]$_.ifIndex -ne $TunnelIndex })) {
        if (-not (Get-NetRoute -InterfaceIndex $a.ifIndex -DestinationPrefix '0.0.0.0/0' -ErrorAction SilentlyContinue)) { continue }
        $ip = Get-NetIPAddress -InterfaceIndex $a.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($ip) { return "$($ip.IPAddress)" }
    }
    return ''
}

# Копия curl закрыта теми же правилами, что и браузер. Обычный curl — для сравнения: у него запрета нет.
# proven — запрет виден; leak — правила не действуют; unknown — сравнить не удалось.
function Test-GuardBlock([object]$Net, [string]$Probe) {
    $curl = Join-Path ([Environment]::SystemDirectory) 'curl.exe'
    $ip = Get-GuardPlainAddress $Net.TunnelIndex
    if (-not $ip -or -not $Probe -or -not (Test-Path -LiteralPath $probe) -or -not (Test-Path -LiteralPath $curl)) { return 'unknown' }
    $proven = $false
    foreach ($url in $script:GuardProbeUrls) {
        if (Invoke-GuardCurl $probe $url $ip) { return 'leak' }
        if (Invoke-GuardCurl $curl $url $ip) { $proven = $true }
    }
    return $(if ($proven) { 'proven' } else { 'unknown' })
}

function Read-GuardAnswer([int]$Seconds) {
    $text = ''
    $end = (Get-Date).AddSeconds($Seconds)
    while ((Get-Date) -lt $end) {
        if ([Console]::KeyAvailable) {
            $k = [Console]::ReadKey($true)
            if ($k.Key -eq 'Enter') { Write-Host ''; return $text.Trim() }
            if ($k.Key -eq 'Backspace') { if ($text) { $text = $text.Substring(0, $text.Length - 1); Write-Host "`b `b" -NoNewline } }
            elseif (-not [char]::IsControl($k.KeyChar)) { $text += $k.KeyChar; Write-Host $k.KeyChar -NoNewline }
        } else { Start-Sleep -Milliseconds 100 }
    }
    Write-Host ''
    return ''
}

# ---------- включить и выключить ----------

# Список программ передаётся в окно администратора одной строкой без кавычек и пробелов.
function ConvertTo-GuardList([string[]]$Paths) { return [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes(($Paths -join "`n"))) }
function ConvertFrom-GuardList([string]$Text) {
    if ($Text -notmatch '^[A-Za-z0-9+/=]{4,24000}$') { throw 'Неверный список программ.' }
    return @([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($Text)) -split "`n" | Where-Object { $_ })
}

# Возвращает on (включена), kept (новое отменено, прежняя защита осталась) или off (защиты нет).
# UserMode — что увидел обычный пользователь: под другой учётной записью администратора его прокси не видно.
function Enable-Guard([string[]]$Programs, [string]$UserMode) {
    if (-not (Test-GuardAdmin)) { throw 'Нужны права администратора.' }
    $Programs = @($Programs | Where-Object { $_ } | Select-Object -Unique)
    if (-not $Programs -or $Programs.Count -gt $script:GuardMaxFiles) { throw "Можно закрыть от 1 до $($script:GuardMaxFiles) файлов программ. Выберите меньше." }
    foreach ($p in $Programs) { $bad = Get-GuardPathProblem $p; if ($bad) { throw "${p}: $bad" } }
    $why = Get-GuardFirewallProblem
    if ($why) { throw $why }
    $net = Get-GuardNetwork
    if ($net.Mode -eq 'none' -and $UserMode -eq 'proxy' -and -not $net.Unknown) { $net.Mode = 'proxy' }
    if ($net.Mode -eq 'none') { throw $net.Problem }
    $bindings = @(Get-GuardBindings $net)
    $dir = Initialize-GuardDataDir

    # Второе окно включения одновременно с первым запутало бы страховку.
    $lock = New-Object Threading.Mutex($false, 'Global\AiRulesKitVpnGuard')
    $held = $false
    try { $held = $lock.WaitOne(0) } catch [Threading.AbandonedMutexException] { $held = $true }
    if (-not $held) { throw 'Уже открыто другое окно включения. Закончите в нём.' }
    $stamp = New-GuardStamp
    $keep = $false
    try {
        Clear-GuardUnanswered
        $before = @(Get-GuardRules)
        $probe = Get-GuardFreeProbe
        $curl = Join-Path ([Environment]::SystemDirectory) 'curl.exe'
        if (Test-Path -LiteralPath $curl) { Copy-Item -LiteralPath $curl -Destination $probe -Force }
        Write-Host "Копия брандмауэра: $(Save-GuardFirewallCopy $dir)"
        Register-GuardUndo $stamp
        $count = Add-GuardRules $stamp (@($Programs) + $probe) $bindings
        Register-GuardUndo $stamp  # много правил ставятся долго: отсчёт страховки начинаем заново
        Write-Host "Правил: $count. Проверяю, что запрет действует…"
        $proof = Test-GuardBlock $net $probe
        if ($proof -eq 'leak') { throw 'Правила созданы, но не действуют. Обычно мешает брандмауэр антивируса.' }
        if ($proof -eq 'proven') { Write-Host 'Проверено: в обход VPN закрытая программа не выходит.' }
        else { Write-Host 'Сам проверить запрет не смог: обычная сеть уже закрыта вашим VPN или занята.' }
        Write-Host ''
        Write-Host 'Проверьте каждую выбранную программу: откройте сайт, чат или музыку. Не работает — закройте её и откройте снова.'
        Write-Host "Всё работает? Напишите «да» (или 1) и нажмите Enter. Через $([int]($script:GuardWaitSeconds / 60)) мин без ответа новые правила снимутся."
        if ((Read-GuardAnswer $script:GuardWaitSeconds) -in 'да', 'д', 'yes', 'y', '1') {
            Assert-GuardRun $stamp $count
            Unregister-GuardUndo
            Assert-GuardRun $stamp $count  # страховка могла сработать в последний миг
            Save-GuardConfirmed $stamp $count $bindings
            $keep = $true
            if ($before) { $before | Remove-NetFirewallRule -ErrorAction SilentlyContinue }
        }
    } catch {
        Write-Host "Ошибка: $($_.Exception.Message)"
    } finally {
        try { if (-not $keep) { Remove-GuardRun $stamp; Unregister-GuardUndo } }
        finally { $lock.ReleaseMutex(); $lock.Dispose() }
    }
    if ($keep) { return 'on' }
    if (@(Get-GuardRules).Count) { return 'kept' }
    return 'off'
}

function Disable-Guard {
    if (-not (Test-GuardAdmin)) { throw 'Нужны права администратора.' }
    $n = Remove-GuardRules
    Unregister-GuardUndo
    return $n
}
