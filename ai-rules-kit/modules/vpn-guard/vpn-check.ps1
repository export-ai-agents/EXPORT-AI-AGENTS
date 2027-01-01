# A real check of the VPN: names of websites, the websites, the country of the exit, the way for the voice, programs past the VPN. Changes nothing.
# Without a VPN that is on it contacts nobody: websites would see the usual address of the person.
. (Join-Path $PSScriptRoot 'guard-common.ps1')
. (Join-Path $PSScriptRoot 'bypass-common.ps1')
Start-GuardOutput
$script:CheckSites = @('https://www.wikipedia.org/', 'https://github.com/', 'https://www.cloudflare.com/cdn-cgi/trace')

# The names are invented, so Windows does not take the answer from memory. "No such name" is an answer too, only silence is bad.
# Twenty in a row: a broken setting may answer the first five and freeze.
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

# The address of a website and the way to it. The VPN program may let some addresses go past itself: such a website would see the usual address.
function Get-GuardSiteWay([string]$Name, [object]$Net) {
    $ip = "$(Resolve-DnsName $Name -Type A -DnsOnly -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress } | Select-Object -First 1 -ExpandProperty IPAddress)"
    if (-not $ip) { return [pscustomobject]@{ Address = ''; Past = $false } }
    try { $i = [int](Find-NetRoute -RemoteIPAddress $ip -ErrorAction Stop | Select-Object -First 1).InterfaceIndex } catch { return [pscustomobject]@{ Address = ''; Past = $false } }
    return [pscustomobject]@{ Address = $ip; Past = $i -ne 1 -and $i -ne $Net.TunnelIndex }
}

function Get-GuardPage([string]$Url, [string]$Proxy, [string]$Address) {
    $env:NO_PROXY = ''; $env:no_proxy = ''  # otherwise some websites would open past the proxy
    # The address is checked already: exactly it is opened, and nothing leads away from it.
    $way = if ($Proxy) { @('--proxy', $Proxy) } else { @('--noproxy', '*', '--resolve', "$(([Uri]$Url).Host):443:$Address") }
    $text = & (Join-Path ([Environment]::SystemDirectory) 'curl.exe') -q -s -4 --max-time 10 -w '\nhttp=%{http_code}' @way $Url
    return "$($text -join "`n")"
}

# Of the settings of Windows only a proxy on this computer is taken: one of others in the list is not a VPN.
function Get-GuardLocalProxy([string]$Setting) {
    foreach ($part in $Setting -split ';') {
        if ($part -notmatch '^(?:(\w+)=)?(?:\w+://)?((?:127\.0\.0\.1|localhost|\[::1\]):\d+)/?$') { continue }
        if ($Matches[1] -eq 'socks') { return 'socks5h' + '://' + $Matches[2] }
        return $Matches[2]
    }
    return ''
}

# The second kind of addresses, IPv6: a VPN may let it go past itself. Only the way is looked at, nobody is contacted.
function Test-GuardIPv6Past([object]$Net) {
    try { $i = [int](Find-NetRoute -RemoteIPAddress '2606:4700::1111' -ErrorAction Stop | Select-Object -First 1).InterfaceIndex } catch { return $false }
    return $i -ne 1 -and $i -ne $Net.TunnelIndex
}

if ($MyInvocation.InvocationName -eq '.') { return }
$bad = @(); $voice = ''
try {
    Assert-GuardPlatform
    $net = Get-GuardNetwork
    if ($net.Mode -eq 'none') { Write-Host $net.Problem; Write-Host 'The websites are not checked: they would see your usual address.'; Exit-Guard 3 }
    Write-Host "VPN: $(if ($net.Mode -eq 'tunnel') { 'on, all traffic goes through it' } else { 'on as a proxy' })"
    $proxy = ''
    if ($net.Mode -eq 'proxy') {
        $proxy = Get-GuardLocalProxy "$((Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings').ProxyServer)"
        if (-not $proxy) { throw 'The proxy setting of Windows is not clear. The websites are not checked.' }
    } else {
        $n = Test-GuardNames
        if ($n.Silent -or $n.Slow -gt 2) { $bad += "Names of websites: of $($n.Asked) no answer to $($n.Silent), slow $($n.Slow)" } else { Write-Host "Names of websites: $($n.Asked) of $($n.Asked) are found" }
    }
    if ($net.Mode -eq 'tunnel' -and (Test-GuardIPv6Past $net)) { $bad += 'IPv6 addresses go past the VPN: some websites see your usual address. Turn on IPv6 in the VPN program or turn it off in Windows' }
    $open = 0
    foreach ($url in $script:CheckSites) {
        $site = ([Uri]$url).Host; $way = $null
        if (-not $proxy) {
            $way = Get-GuardSiteWay $site $net
            if ($way.Past) { $bad += "The website $site goes past the VPN and would see your usual address. It is not opened"; continue }
            if (-not $way.Address) { $bad += "No address was found for the website $site"; continue }
        }
        $page = Get-GuardPage $url $proxy "$($way.Address)"
        if ($page -match 'http=[23]\d\d$') { $open++ } else { $bad += "The website did not open: $site" }
        if ($page -match '(?m)^loc=([A-Z]{2})\s*$') { Write-Host "Websites see the country: $($Matches[1])" }
    }
    Write-Host "Websites: $open opened of $($script:CheckSites.Count)"
    if (-not $open) { $bad += 'VPN is on, but no website opened. Wait 5 minutes and check again. It happens again — load the spare profile: the entry to the server may be filtered out at times' }
    if ($open -and $net.Mode -eq 'tunnel') {
        $voice = Test-GuardVoice $net
        $bypass = Get-GuardBypass
        $who = if ($bypass.State -eq 'running') { "$(Get-BypassNames $bypass) works and may be in the way: `"Turn bypass off.cmd`"" } elseif ($bypass.State -eq 'unknown') { Get-BypassText $bypass } else { 'zapret and GoodbyeDPI are not running, the reason is another one: the VPN program, the server or the provider' }
        switch ($voice) {
            'fine' { Write-Host 'Voice in Discord: the way for it is open' }
            'broken' { Write-Host "Voice in Discord: the way for it is closed. $who." }
            default { Write-Host "Voice in Discord: could not check, no port answers.$(if ($bypass.State -eq 'running') { " $who." })" }
        }
    }
    $state = Get-GuardState
    $past = @(Get-GuardPastVpn $net | ForEach-Object { Split-Path -Leaf $_ } | Select-Object -Unique)
    if ($state.Rules) {
        $closed = @($state.Programs | ForEach-Object { Split-Path -Leaf $_ })
        $leak = @($past | Where-Object { $_ -in $closed })
        if ($leak) { $bad += "A closed program keeps a connection past the VPN, open it anew: $($leak -join ', ')" }
        if (-not $state.Whole) { $bad += 'Kill Switch is not complete: the reason is shown by "Protection status.cmd"' }
    }
    if ($past) { Write-Host "Go past the VPN now: $($past -join ', '). The VPN program itself in this list is usual." }
} catch { Write-Host "Error: $($_.Exception.Message)"; Exit-Guard 1 }
if ($bad) {
    $bad | ForEach-Object { Write-Host "BAD: $_" }
    Write-Host 'Did it begin after a new profile was loaded? Bring the former one back: it is in the folder of versions inside %LOCALAPPDATA%\AiRulesKit\vpn-profile.'
    Exit-Guard 4
}
if ($voice -eq 'broken') { Write-Host 'Result: the VPN works, but the voice in Discord may not go through.'; Exit-Guard 5 }
Write-Host 'Result: the VPN works.'
if (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'vpn_profile.py')) { Write-Host 'A payment page refuses the VPN? Often it is the payment service, not the shop: its name is in the address bar of that page. Add it in "Enter VPN data.cmd".' }
Exit-Guard 0
