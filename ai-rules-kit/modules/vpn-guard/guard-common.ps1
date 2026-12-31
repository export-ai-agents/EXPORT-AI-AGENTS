# Shared functions of the protection "only through the VPN". The file itself changes nothing.
# The protection is a set of blocking rules of the Windows firewall for the chosen programs on the ordinary network.
# Our rules are marked with a group. The module does not change rules of others, DNS, the hosts file and the settings of the VPN.
$ErrorActionPreference = 'Stop'
$script:GuardGroup = 'AiRulesKitVpnGuard'
$script:GuardTask = 'AiRulesKitVpnGuardUndo'
$script:GuardWaitSeconds = 180
$script:GuardUndoMinutes = 6
# The check goes out over the ordinary network once, so there is one address without the name of a website: a public name server.
# Websites the person uses through the VPN must not be checked this way: they would see the usual address.
$script:GuardProbeUrls = @('http://1.1.1.1/')
# All public addresses. The home network, printers and the computer itself stay available.
$script:GuardPublic = @(
    '1.0.0.0-9.255.255.255', '11.0.0.0-100.63.255.255', '100.128.0.0-126.255.255.255',
    '128.0.0.0-169.253.255.255', '169.255.0.0-172.15.255.255', '172.32.0.0-192.167.255.255',
    '192.169.0.0-223.255.255.255', '2000::/3', '64:ff9b::/96')
# Five addresses of others: a VPN may let some addresses go past itself, so one is not enough.
$script:GuardSample = @('9.9.9.9', '93.184.216.34', '142.250.74.46', '104.16.132.229', '151.101.1.140')
$script:GuardNotVpn = 'Multiplexor|Network Bridge|Hyper-V|VirtualBox|VMware|Bluetooth|Wi-Fi Direct|WAN Miniport|Loopback'
$script:GuardBrowserIds = @{
    chrome = @('Google Chrome', 'Chrome'); msedge = @('Microsoft Edge', 'MSEdge'); browser = @('Yandex Browser', 'Yandex')
    firefox = @('Firefox', ''); opera = @('Opera', 'Opera'); brave = @('Brave', 'Brave'); vivaldi = @('Vivaldi', 'Vivaldi')
}

# Known programs that need the VPN too. Files — full paths, "*" stands for the name of one folder. Package — an app from Microsoft Store.
# Exe — the name of the file: a program opened from another folder is found too.
$script:GuardAppList = @(
    @{ Name = 'Claude'; Kind = 'AI'; Exe = @('claude.exe'); Package = @('Claude'); Inside = @('app\claude.exe', 'app\resources\cowork-svc.exe')
        Files = @('%USERPROFILE%\.local\bin\claude.exe', '%LOCALAPPDATA%\AnthropicClaude\app-*\claude.exe', '%LOCALAPPDATA%\Packages\Claude_*\LocalCache\Roaming\Claude\claude-code\*\claude.exe') }
    @{ Name = 'ChatGPT and Codex'; Kind = 'AI'; Exe = @('ChatGPT.exe', 'codex.exe'); Package = @('OpenAI.Codex', 'OpenAI.ChatGPT-Desktop')
        Inside = @('app\ChatGPT.exe', 'app\Codex.exe', 'app\resources\codex.exe', 'app\resources\skydive\Skydive.exe')
        Files = @('%APPDATA%\npm\node_modules\@openai\codex\node_modules\@openai\*\vendor\*\bin\codex.exe', '%USERPROFILE%\.codex\.sandbox-bin\codex.exe') }
    @{ Name = 'Antigravity'; Kind = 'AI'; Exe = @('Antigravity.exe', 'agy.exe')
        Files = @('%LOCALAPPDATA%\Programs\Antigravity\Antigravity.exe', '%LOCALAPPDATA%\Programs\Antigravity\resources\bin\language_server.exe', '%LOCALAPPDATA%\Microsoft\WinGet\Packages\Google.AntigravityCLI_*\agy.exe') }
    @{ Name = 'Cursor'; Kind = 'AI'; Exe = @('Cursor.exe'); Files = @('%LOCALAPPDATA%\Programs\cursor\Cursor.exe', '%ProgramFiles%\cursor\Cursor.exe') }
    @{ Name = 'Orca'; Kind = 'AI'; Exe = @('Orca.exe', 'orca-sidecar.exe'); Files = @('%LOCALAPPDATA%\Programs\Orca\Orca.exe', '%LOCALAPPDATA%\Programs\Orca\resources\bin\orca-sidecar.exe') }
    @{ Name = 'Discord'; Kind = 'messenger'; Exe = @('Discord.exe'); Files = @('%LOCALAPPDATA%\Discord\Discord.exe', '%LOCALAPPDATA%\Discord\Update.exe', '%LOCALAPPDATA%\Discord\*\Discord.exe', '%LOCALAPPDATA%\Discord\*\discord_media.exe') }
    @{ Name = 'Telegram'; Kind = 'messenger'; Exe = @('Telegram.exe'); Package = @('TelegramMessengerLLP.TelegramDesktop'); Inside = @('Telegram.exe'); Files = @('%APPDATA%\Telegram Desktop\Telegram.exe') }
    @{ Name = 'Spotify'; Kind = 'music'; Exe = @('Spotify.exe'); Package = @('SpotifyAB.SpotifyMusic'); Inside = @('Spotify.exe'); Files = @('%APPDATA%\Spotify\Spotify.exe') }
)
# A folder with "*" may hold any number of old versions: the newest are taken.
$script:GuardNewest = 5
$script:GuardMaxFiles = 80

# The assistant reads the output through a redirection: it needs UTF-8. The encoding of the window is brought back afterwards.
$script:GuardEncoding = [Console]::OutputEncoding
function Start-GuardOutput { if ([Console]::IsOutputRedirected) { [Console]::OutputEncoding = New-Object Text.UTF8Encoding $false } }
function Exit-Guard([int]$Code) { if ([Console]::IsOutputRedirected) { [Console]::OutputEncoding = $script:GuardEncoding }; exit $Code }

function Test-GuardAdmin {
    return ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Assert-GuardPlatform([string]$Platform = [Environment]::OSVersion.Platform) {
    if ($Platform -ne 'Win32NT') { throw 'The module works only in Windows 10 and 11.' }
}

function Get-GuardDataDir { return Join-Path ([Environment]::GetFolderPath('CommonApplicationData')) 'AiRulesKitVpnGuard' }


# ---------- the network ----------

# Mode: tunnel (all traffic goes through the VPN), proxy (the VPN works as a proxy on this computer), none.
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
            # A connection without an adapter: the VPN built into Windows or PPPoE, the usual internet with a login.
            $vpn = @(Get-VpnConnection -ErrorAction SilentlyContinue) + @(Get-VpnConnection -AllUserConnection -ErrorAction SilentlyContinue)
            $up = $vpn | Where-Object { "$($_.ConnectionStatus)" -eq 'Connected' } | Select-Object -First 1
            if ($up) { $result.Mode = 'tunnel'; $result.Tunnel = "$($up.Name)"; $result.TunnelIndex = [int]$best.Key }
            else { $result.Unknown = $true }
        }
    }
    # A way to the internet without an adapter beside the VPN is PPPoE. The rules "cable and Wi-Fi" do not close it.
    $known = @($adapters | ForEach-Object { [int]$_.ifIndex }) + $result.TunnelIndex + 1  # 1 — the computer itself
    foreach ($r in @(Get-NetRoute -DestinationPrefix '0.0.0.0/0', '::/0' -ErrorAction SilentlyContinue)) {
        if ([int]$r.InterfaceIndex -notin $known) { $result.Unknown = $true }
    }
    if ($result.Unknown) {
        $result.Mode = 'none'
        $result.Problem = 'The internet goes through a connection that was not recognized (maybe PPPoE on the computer itself). The protection does not suit it.'
    }
    if ($result.Mode -eq 'none' -and -not $result.Problem) {
        $p = Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings' -ErrorAction SilentlyContinue
        if ($p.ProxyEnable -eq 1 -and "$($p.ProxyServer)" -match '(^|=|//)(127\.0\.0\.1|localhost|\[::1\]):\d+') { $result.Mode = 'proxy' }
        else { $result.Problem = 'No VPN that is on was found. Turn on your VPN and try again. A VPN extension inside a browser does not suit: it works only in that browser.' }
    }
    return $result
}

# On which adapters to block. Usually by the type "cable and Wi-Fi": a new adapter falls under the ban too.
# VPN, that looks like a cable cannot be covered so: it would be closed as well. Then by the names of the other adapters.
function Get-GuardPlainAdapters([object]$Net) {
    return @(Get-NetAdapter -IncludeHidden -ErrorAction Stop | Where-Object {
            [int]$_.ifIndex -ne $Net.TunnelIndex -and ($_.HardwareInterface -or "$($_.InterfaceDescription)" -match 'Hyper-V|Bluetooth|Multiplexor|Network Bridge') })
}
function Get-GuardBindings([object]$Net) {
    $plain = @(Get-GuardPlainAdapters $Net)
    if ($Net.EthernetLike) {
        $names = @($plain | ForEach-Object { "$($_.Name)" } | Select-Object -Unique)
        if (-not $names) { throw 'No ordinary network adapters were found.' }
        return @($names | ForEach-Object { @{ InterfaceAlias = $_ } })
    }
    $out = @(@{ InterfaceType = @('Wired', 'Wireless') })
    foreach ($a in $plain) { if ([int]$a.InterfaceType -notin 6, 71) { $out += @{ InterfaceAlias = "$($a.Name)" } } }
    return $out
}

function Get-GuardFirewallProblem {
    $svc = Get-Service -Name MpsSvc -ErrorAction SilentlyContinue
    if (-not $svc -or "$($svc.Status)" -ne 'Running') { return 'The service of the Windows firewall does not work. The protection would not work.' }
    foreach ($p in @(Get-NetFirewallProfile -PolicyStore ActiveStore -ErrorAction Stop)) {
        if ("$($p.Enabled)" -ne 'True') { return "The Windows firewall is turned off (profile $($p.Name)). The protection would not work." }
        if ("$($p.AllowLocalFirewallRules)" -eq 'False') { return 'An organization manages this computer: firewall rules of your own are forbidden.' }
    }
    return ''
}

# ---------- browsers ----------

# A short folder name (PROGRA~1) is expanded: the firewall and the list of open programs know only the full one.
function Get-GuardLongPath([string]$Path) {
    $full = [Environment]::ExpandEnvironmentVariables($Path)
    if ($full -match '~\d') {
        # "*" .NET does not take it in a path: whole folders before it are expanded.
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

# Returns $null or the reason of a refusal. System programs must not be closed: not a browser would break, but Windows.
function Get-GuardPathProblem([string]$Path) {
    if ($Path -notmatch '^[A-Za-z]:\\[^"*?<>|]+\.exe$') { return 'a full path to an .exe file on this computer is needed' }
    try { $full = [IO.Path]::GetFullPath($Path) } catch { return 'the path is wrong' }
    if ($full -ne $Path) { return 'the path has to be full, without ".."' }
    $win = [Environment]::GetFolderPath('Windows').TrimEnd('\') + '\'
    if ($full.StartsWith($win, [StringComparison]::OrdinalIgnoreCase)) { return 'this is a program of Windows, it must not be closed' }
    if (-not (Test-Path -LiteralPath $full -PathType Leaf)) { return 'the file is not found' }
    return $null
}

function ConvertFrom-Rot13([string]$Text) {
    return -join ($Text.ToCharArray() | ForEach-Object {
            if ($_ -cmatch '[a-z]') { [char](97 + (([int]$_ - 97 + 13) % 26)) }
            elseif ($_ -cmatch '[A-Z]') { [char](65 + (([int]$_ - 65 + 13) % 26)) } else { $_ } })
}

# Windows itself counts how long a program was on the screen. Only the lines of the browsers found are taken.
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
            # Opera: the list of Windows has the starter program, but opera.exe beside it opens the network.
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

# ---------- other programs ----------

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

# Browsers and other programs in one list. One program may have several files: all of them are closed.
function Get-GuardPrograms {
    # Two copies of one browser are one item: otherwise the second would stay open and the person would not know.
    $web = [ordered]@{}
    foreach ($b in @(Get-GuardBrowsers)) {
        $one = $web["$($b.Name)"]
        if (-not $one) { $web["$($b.Name)"] = [pscustomobject]@{ Name = $b.Name; Kind = 'browser'; Paths = @($b.Path); Main = $b.Main; Running = $b.Running; Percent = $b.Percent }; continue }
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

# Marks for the list: the kind, is it the main one, is it open, does it go past the VPN now, is it closed by the protection already.
function Get-GuardMarks([object]$Item, [string[]]$Past, [string[]]$Closed) {
    return @($Item.Kind; if (@($Item.Paths | Where-Object { $_ -in $Closed }).Count) { 'has a protection rule' }; if ($Item.Kind -eq 'browser' -and $Item.Paths.Count -gt 1) { "copies: $($Item.Paths.Count)" }; if ($Item.Main) { 'main' }; if ($Item.Percent) { "≈$($Item.Percent) % of the time" }; if ($Item.Running) { 'open now' }
        if (@($Item.Paths | Where-Object { $_ -in $Past }).Count) { 'goes now past the VPN' })
}

function Test-GuardPublicAddress([string]$Ip) {
    if ($Ip -match ':') { return $Ip -match '^([23][0-9a-f]{3}:|64:ff9b:)' }
    return $Ip -match '^\d+(\.\d+){3}$' -and $Ip -notmatch '^(0|10|127|22[4-9]|2[3-5]\d)\.|^169\.254\.|^192\.168\.|^172\.(1[6-9]|2\d|3[01])\.|^100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.'
}

# Files of programs that have a connection to the internet past the VPN right now. Addresses of websites are not shown.
function Get-GuardPastVpn([object]$Net) {
    $plain = @(Get-NetAdapter -ErrorAction SilentlyContinue | Where-Object { "$($_.Status)" -eq 'Up' -and $_.HardwareInterface -and [int]$_.ifIndex -ne $Net.TunnelIndex } | ForEach-Object { [int]$_.ifIndex })
    $own = @(Get-NetIPAddress -ErrorAction SilentlyContinue | Where-Object { [int]$_.InterfaceIndex -in $plain } | ForEach-Object { "$($_.IPAddress)" -replace '%.*$' })
    $ids = @(Get-NetTCPConnection -State Established -ErrorAction SilentlyContinue | Where-Object { "$($_.LocalAddress)" -in $own -and (Test-GuardPublicAddress "$($_.RemoteAddress)") } | ForEach-Object { [int]$_.OwningProcess } | Select-Object -Unique)
    return @($ids | ForEach-Object { try { (Get-Process -Id $_ -ErrorAction Stop).Path } catch {} } | Where-Object { $_ } | Select-Object -Unique)
}

# ---------- rules ----------

# The test program is one of two copies of curl. A new switch-on takes the free one: it has no former ban.
function Get-GuardProbes { return @('probe-a.exe', 'probe-b.exe' | ForEach-Object { Join-Path (Get-GuardDataDir) $_ }) }
function Get-GuardUsedPaths([object[]]$Rules = @(Get-GuardRules)) {
    if (-not $Rules) { return @() }
    return @($Rules | Get-NetFirewallApplicationFilter | ForEach-Object { "$($_.Program)" } | Where-Object { $_ } | Select-Object -Unique)
}
function Get-GuardFreeProbe { $used = @(Get-GuardUsedPaths); return Get-GuardProbes | Where-Object { $_ -notin $used } | Select-Object -First 1 }

# A reading error is not "there are no rules": otherwise turning off would report success and the ban would stay.
function Get-GuardRules {
    $why = $null
    $rules = @(Get-NetFirewallRule -Group $script:GuardGroup -ErrorAction SilentlyContinue -ErrorVariable why)
    $bad = @($why | Where-Object { $_ -and "$($_.FullyQualifiedErrorId)" -notmatch 'NotFound' })
    if ($bad) { throw "Could not read the firewall rules: $($bad[0].Exception.Message)" }
    return $rules
}

# An update may put a browser into a new folder beside the old one. The old path is still there then, and the new one is not closed.
function Get-GuardFresh([string[]]$Protected, [string[]]$Current) {
    # A folder with a version number: the number is taken out and the rest of the path is compared. Without a number it is another program.
    $family = { param($p) (Split-Path -Parent $p) -replace '\d+(\.\d+)+[^\\]*(?=\\|$)', '#' }
    $families = @($Protected | ForEach-Object { (& $family $_) + '|' + (Split-Path -Leaf $_) } | Where-Object { $_ -match '#' })
    return @($Current | Where-Object { $_ -notin $Protected -and ((& $family $_) + '|' + (Split-Path -Leaf $_)) -in $families })
}

# Open files of closed programs: a new version in another folder or a second copy of the same program.
function Get-GuardOpenFiles([string[]]$Protected, [object[]]$Items) {
    $more = @($Items | Where-Object { @($_.Paths | Where-Object { $_ -in $Protected }).Count } | ForEach-Object { $_.Paths } | Where-Object { $_ -notin $Protected })
    return @(@(Get-GuardFresh $Protected @($Items | ForEach-Object { $_.Paths })) + $more | Select-Object -Unique)
}

# What is closed now stays closed with a new choice too: closed programs, their new versions and second copies.
function Get-GuardKept([object]$State, [string[]]$Chosen) {
    return @(@($State.Programs | Where-Object { $_ -notin $State.Missing }) + @($State.Fresh) | Where-Object { $_ -and $_ -notin $Chosen } | Select-Object -Unique)
}

# Which adapters are covered: names and a separate mark "cable and Wi-Fi". Written down when the person confirms.
$script:GuardByType = '*'
function ConvertTo-GuardCover([object[]]$Bindings) { return ConvertTo-GuardList @($Bindings | ForEach-Object { if ($_.InterfaceType) { $script:GuardByType } else { "$($_.InterfaceAlias)" } }) }

# Ordinary adapters the protection does not cover: they appeared or were renamed after it was turned on.
function Get-GuardBare([string[]]$Cover, [object]$Net) {
    if (-not $Cover) { return @() }
    return @(Get-GuardPlainAdapters $Net | Where-Object { "$($_.Name)" -notin $Cover -and -not ($script:GuardByType -in $Cover -and [int]$_.InterfaceType -in 6, 71) } | ForEach-Object { "$($_.Name)" } | Select-Object -Unique)
}

# On — the confirmed rules are whole. Whole — the protection is really complete: only this word may be shown as "on".
function Get-GuardState {
    $rules = @(Get-GuardRules)
    $probes = @(Get-GuardProbes)
    # Only confirmed rules count: the others soon go away by themselves.
    $yes = Get-GuardConfirmed
    $sure = @(if ($yes.Stamp) { $rules | Where-Object { "$($_.Name)" -like "$($script:GuardGroup)-$($yes.Stamp)-*" } })
    $paths = @(Get-GuardUsedPaths $sure | Where-Object { $_ -notin $probes })
    $off = @($sure | Where-Object { "$($_.Enabled)" -ne 'True' -or "$($_.Action)" -ne 'Block' })
    # As many rules as the person confirmed have to be there. One is gone — some program is open.
    $lost = [Math]::Max(0, $yes.Count - $sure.Count)
    if (-not $rules) { $lost = 0 }
    $state = [pscustomobject]@{
        On = [bool]$paths -and -not $off -and -not $lost; Whole = $false; Rules = $rules.Count; Programs = $paths; Damaged = $off.Count; Lost = $lost
        Missing = @($paths | Where-Object { -not (Test-Path -LiteralPath $_ -PathType Leaf) })
        Fresh = @(if ($paths) { Get-GuardOpenFiles $paths @(Get-GuardPrograms) })
        Bare = @(if ($paths) { Get-GuardBare $yes.Cover (Get-GuardNetwork) })
        Old = [bool]$paths -and -not $yes.Cover  # turned on by module 1.0 or 1.1.0: which adapters are covered was not written down
        Wall = $(if ($rules) { Get-GuardFirewallProblem } else { '' })
        Pending = $rules.Count -gt $sure.Count
    }
    $state.Whole = $state.On -and -not $state.Missing -and -not $state.Fresh -and -not $state.Bare -and -not $state.Old -and -not $state.Wall
    return $state
}

# Rules of one switch-on are marked with its number. The former ones stay until the person confirms the new ones.
function New-GuardStamp { return [guid]::NewGuid().ToString('N').Substring(0, 8) }
function Get-GuardRunRules([string]$Stamp) { return @(Get-GuardRules | Where-Object { "$($_.Name)" -like "$($script:GuardGroup)-$Stamp-*" }) }

function Add-GuardRules([string]$Stamp, [string[]]$Programs, [object[]]$Bindings) {
    $n = 0
    foreach ($p in $Programs) {
        foreach ($b in $Bindings) {
            New-NetFirewallRule -Name "$($script:GuardGroup)-$Stamp-$n" -Group $script:GuardGroup `
                -DisplayName "Only through the VPN: $([IO.Path]::GetFileName($p))" -Description 'VPN module of the kit of AI rules. Taken off with the file "Turn protection off.cmd".' `
                -Direction Outbound -Action Block -Program $p -RemoteAddress $script:GuardPublic -Profile Any -Enabled True -ErrorAction Stop @b | Out-Null
            $n++
        }
    }
    return $n
}

function Assert-GuardRun([string]$Stamp, [int]$Count) {
    $live = @(Get-GuardRunRules $Stamp | Where-Object { "$($_.Enabled)" -eq 'True' })
    if ($live.Count -ne $Count) { throw 'While the window waited for an answer the rules were already taken off. Turn the protection on once more.' }
}

function Remove-GuardRun([string]$Stamp) {
    $mine = @(Get-GuardRunRules $Stamp)
    if ($mine) { $mine | Remove-NetFirewallRule -ErrorAction Stop }
    if (@(Get-GuardRunRules $Stamp).Count) { throw 'Could not take off the new rules. Start "Turn protection off.cmd".' }
}

function Remove-GuardRules {
    $rules = @(Get-GuardRules)
    if ($rules) { $rules | Remove-NetFirewallRule -ErrorAction Stop }
    $left = @(Get-GuardRules).Count
    if ($left) { throw "Rules left: $left. Open `"Windows Defender Firewall with Advanced Security`", group $($script:GuardGroup)." }
    return @($rules).Count
}

# ---------- the safety net ----------

# A folder only an administrator can write to: the test program is started from there.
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
        throw "The folder $Path was not made by an administrator. It is not used."
    }
    return $Path
}

function Save-GuardFirewallCopy([string]$Folder) {
    $file = Join-Path $Folder ("firewall-{0:yyyyMMdd-HHmmss}.wfw" -f (Get-Date))
    & (Join-Path ([Environment]::SystemDirectory) 'netsh.exe') advfirewall export $file | Out-Null
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $file)) { throw 'Could not save a copy of the firewall. Nothing is changed.' }
    return $file
}

# A one-time task: takes off the new rules itself if the window was closed, the computer restarted or the person did not answer.
# The command is written right in the task, so no file can be swapped.
# It fails (the firewall service has not started yet) — it tries ten times, and the task itself stays until the next start of the computer.
# It does not touch the task of a newer switch-on: that one has another number.
function Register-GuardUndo([string]$Stamp) {
    $cmd = "foreach (`$i in 1..10) { try { Get-NetFirewallRule -ErrorAction Stop | Where-Object { `$_.Name -like '$($script:GuardGroup)-$Stamp-*' } | Remove-NetFirewallRule -ErrorAction Stop; if (@(Get-ScheduledTask -TaskName '$($script:GuardTask)' | ForEach-Object { `$_.Actions } | Where-Object { `$_.Arguments -like '*$Stamp*' }).Count) { Unregister-ScheduledTask -TaskName '$($script:GuardTask)' -Confirm:`$false -ErrorAction Stop }; break } catch { Start-Sleep -Seconds 30 } }"
    $exe = Join-Path ([Environment]::SystemDirectory) 'WindowsPowerShell\v1.0\powershell.exe'
    $action = New-ScheduledTaskAction -Execute $exe -Argument "-NoProfile -NonInteractive -WindowStyle Hidden -Command `"$cmd`""
    $triggers = @((New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes($script:GuardUndoMinutes)), (New-ScheduledTaskTrigger -AtStartup))
    $set = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
    $who = New-ScheduledTaskPrincipal -UserId 'S-1-5-18' -LogonType ServiceAccount -RunLevel Highest
    Register-ScheduledTask -TaskName $script:GuardTask -Action $action -Trigger $triggers -Settings $set -Principal $who -Force -ErrorAction Stop | Out-Null
}

# The number of the switch-on the person answered "yes" to. An ordinary user may not see the task of an administrator, but sees this file.
function Get-GuardConfirmFile { return Join-Path (Get-GuardDataDir) 'confirmed.txt' }
# The first line is the number, the second is how many rules, the third is the covered adapters.
# Module 1.0 wrote only the number, 1.1.0 no adapters: the count is not compared then, and the person is asked to turn the protection on anew.
function Get-GuardConfirmed {
    $file = Get-GuardConfirmFile
    $lines = @(if (Test-Path -LiteralPath $file) { [IO.File]::ReadAllText($file) -split '\s+' | Where-Object { $_ } })
    return [pscustomobject]@{ Stamp = "$($lines | Select-Object -First 1)"; Count = [int]("$($lines | Select-Object -Skip 1 -First 1)" -replace '\D')
        Cover = @($lines | Select-Object -Skip 2 -First 1 | ForEach-Object { ConvertFrom-GuardList $_ }) }
}
function Save-GuardConfirmed([string]$Stamp, [int]$Count, [object[]]$Bindings) {
    $file = Get-GuardConfirmFile
    [IO.File]::WriteAllText("$file.new", "$Stamp`r`n$Count`r`n$(ConvertTo-GuardCover $Bindings)")
    Move-Item -LiteralPath "$file.new" -Destination $file -Force  # a whole file or the former one, but not a half
}
function Get-GuardUnanswered {
    $yes = (Get-GuardConfirmed).Stamp
    return @(Get-GuardRules | Where-Object { -not $yes -or "$($_.Name)" -notlike "$($script:GuardGroup)-$yes-*" })
}
# The last window was closed without an answer: its rules are taken off now, otherwise the new safety net would not know of them.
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

# ---------- a real check ----------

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

# The copy of curl is closed with the same rules as the browser. The usual curl is for comparison: it has no ban.
# proven — the ban is seen; leak — the rules do not work; unknown — could not compare.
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

# ---------- turning on and off ----------

# The list of programs is passed to the administrator window as one line without quotes and spaces.
function ConvertTo-GuardList([string[]]$Paths) { return [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes(($Paths -join "`n"))) }
function ConvertFrom-GuardList([string]$Text) {
    if ($Text -notmatch '^[A-Za-z0-9+/=]{4,24000}$') { throw 'The list of programs is wrong.' }
    return @([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($Text)) -split "`n" | Where-Object { $_ })
}

# Returns on (it is on), kept (the new one is cancelled, the former protection stays) or off (there is no protection).
# UserMode — what the ordinary user saw: under another administrator account their proxy is not seen.
function Enable-Guard([string[]]$Programs, [string]$UserMode) {
    if (-not (Test-GuardAdmin)) { throw 'Administrator rights are needed.' }
    $Programs = @($Programs | Where-Object { $_ } | Select-Object -Unique)
    if (-not $Programs -or $Programs.Count -gt $script:GuardMaxFiles) { throw "From 1 to $($script:GuardMaxFiles) files of programs can be closed. Choose fewer." }
    foreach ($p in $Programs) { $bad = Get-GuardPathProblem $p; if ($bad) { throw "${p}: $bad" } }
    $why = Get-GuardFirewallProblem
    if ($why) { throw $why }
    $net = Get-GuardNetwork
    if ($net.Mode -eq 'none' -and $UserMode -eq 'proxy' -and -not $net.Unknown) { $net.Mode = 'proxy' }
    if ($net.Mode -eq 'none') { throw $net.Problem }
    $bindings = @(Get-GuardBindings $net)
    $dir = Initialize-GuardDataDir

    # A second switch-on window at the same time as the first would confuse the safety net.
    $lock = New-Object Threading.Mutex($false, 'Global\AiRulesKitVpnGuard')
    $held = $false
    try { $held = $lock.WaitOne(0) } catch [Threading.AbandonedMutexException] { $held = $true }
    if (-not $held) { throw 'Another switch-on window is open already. Finish in it.' }
    $stamp = New-GuardStamp
    $keep = $false
    try {
        Clear-GuardUnanswered
        $before = @(Get-GuardRules)
        $probe = Get-GuardFreeProbe
        $curl = Join-Path ([Environment]::SystemDirectory) 'curl.exe'
        if (Test-Path -LiteralPath $curl) { Copy-Item -LiteralPath $curl -Destination $probe -Force }
        Write-Host "Copy of the firewall: $(Save-GuardFirewallCopy $dir)"
        Register-GuardUndo $stamp
        $count = Add-GuardRules $stamp (@($Programs) + $probe) $bindings
        Register-GuardUndo $stamp  # many rules take long to set: the countdown of the safety net begins anew
        Write-Host "Rules: $count. Checking that the ban works…"
        $proof = Test-GuardBlock $net $probe
        if ($proof -eq 'leak') { throw 'The rules are made but do not work. Usually the firewall of an antivirus is in the way.' }
        if ($proof -eq 'proven') { Write-Host 'Checked: a closed program does not go out past the VPN.' }
        else { Write-Host 'The ban could not be checked: the ordinary network is already closed by your VPN or is busy.' }
        Write-Host ''
        Write-Host 'Check every chosen program: open a website, a chat or music. It does not work — close it and open it again.'
        Write-Host "Everything works? Type `"yes`" (or 1) and press Enter. After $([int]($script:GuardWaitSeconds / 60)) min without an answer the new rules go away."
        if ((Read-GuardAnswer $script:GuardWaitSeconds) -in 'да', 'д', 'yes', 'y', '1') {
            Assert-GuardRun $stamp $count
            Unregister-GuardUndo
            Assert-GuardRun $stamp $count  # the safety net could have worked at the last moment
            Save-GuardConfirmed $stamp $count $bindings
            $keep = $true
            if ($before) { $before | Remove-NetFirewallRule -ErrorAction SilentlyContinue }
        }
    } catch {
        Write-Host "Error: $($_.Exception.Message)"
    } finally {
        try { if (-not $keep) { Remove-GuardRun $stamp; Unregister-GuardUndo } }
        finally { $lock.ReleaseMutex(); $lock.Dispose() }
    }
    if ($keep) { return 'on' }
    if (@(Get-GuardRules).Count) { return 'kept' }
    return 'off'
}

function Disable-Guard {
    if (-not (Test-GuardAdmin)) { throw 'Administrator rights are needed.' }
    $n = Remove-GuardRules
    Unregister-GuardUndo
    return $n
}
