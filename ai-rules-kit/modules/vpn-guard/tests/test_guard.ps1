# A test without changing the network: all Windows commands that change something are replaced with invented ones.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
. (Join-Path $root 'guard-common.ps1')
[Console]::OutputEncoding = New-Object Text.UTF8Encoding $false
$script:pass = 0; $script:fail = 0
function Check([string]$Title, [bool]$Ok) {
    if ($Ok) { $script:pass++; Write-Output "PASS  $Title" } else { $script:fail++; Write-Output "FAIL  $Title" }
}
function Fails([scriptblock]$Code, [string]$Like) { try { & $Code | Out-Null; return $false } catch { return "$($_.Exception.Message)" -match $Like } }

# ---------- an invented computer ----------
# The Windows modules are loaded in advance and loading by itself is forbidden: otherwise they would bring the real commands back over the invented ones.
Import-Module ScheduledTasks, NetSecurity, NetAdapter, NetTCPIP, VpnClient -ErrorAction Stop
$PSModuleAutoLoadingPreference = 'None'
$work = Join-Path (Get-GuardLongPath $env:TEMP) ('ai-kit-guard-test-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $work | Out-Null
$app = Join-Path $work 'browser one.exe'; [IO.File]::WriteAllText($app, 'x')
$app2 = Join-Path $work 'second.exe'; [IO.File]::WriteAllText($app2, 'x')
function Adapter($n, $i, $t, $hard, $d) { [pscustomobject]@{ Name = $n; ifIndex = $i; InterfaceType = $t; HardwareInterface = $hard; InterfaceDescription = $d; Status = 'Up' } }
$lan = Adapter 'Cable' 5 6 $true 'Network card'
$tun = Adapter 'My VPN' 9 53 $false 'Wintun Tunnel'
function Reset-Pc {
    $script:gates = @(5, 9); $script:browsers = @()
    $script:adapters = @($lan, $tun); $script:route = @{ default = 9 }; $script:vpns = @()
    $script:rules = New-Object Collections.ArrayList; $script:log = New-Object Collections.ArrayList
    $script:task = $null; $script:unreadable = $false; $script:running = @(); $script:links = @(); $script:failAt = -1; $script:wall = 'True'; $script:answer = 'yes'; $script:curl = @{ probe = $false; plain = $true }
}
function Get-NetAdapter { param([switch]$IncludeHidden, $ErrorAction) $script:adapters }
function Find-NetRoute { param($RemoteIPAddress, $ErrorAction)
    $i = if ($script:route.ContainsKey($RemoteIPAddress)) { $script:route[$RemoteIPAddress] } else { $script:route.default }
    if (-not $i) { throw 'no route' }; [pscustomobject]@{ InterfaceIndex = $i } }
function Get-VpnConnection { param([switch]$AllUserConnection, $ErrorAction) if (-not $AllUserConnection) { $script:vpns } }
function Get-ItemProperty { param($Path, $ErrorAction) [pscustomobject]@{ ProxyEnable = [int][bool]$script:proxy; ProxyServer = $script:proxy } }
function Get-NetRoute { param($InterfaceIndex, $DestinationPrefix, $ErrorAction) if ($InterfaceIndex) { $true } else { $script:gates | ForEach-Object { [pscustomobject]@{ InterfaceIndex = $_ } } } }
function Get-GuardBrowsers { $script:browsers }
function Get-GuardRunning { $script:running }
function Get-AppxPackage { param($Name, $ErrorAction) if ($Name -eq 'Test.Store') { [pscustomobject]@{ InstallLocation = (Join-Path $work 'Test.Store_2.5.0_x64') } } }
function Get-NetTCPConnection { param($State, $ErrorAction) $script:links }
function Get-NetIPAddress { param($InterfaceIndex, $AddressFamily, $ErrorAction) [pscustomobject]@{ IPAddress = '192.0.2.10'; InterfaceIndex = 5 }; if (-not $InterfaceIndex) { [pscustomobject]@{ IPAddress = '10.9.0.2'; InterfaceIndex = 9 } } }
function Get-Service { param($Name, $ErrorAction) [pscustomobject]@{ Status = 'Running' } }
function Get-NetFirewallProfile { param($PolicyStore, $ErrorAction) [pscustomobject]@{ Name = 'Public'; Enabled = $script:wall; AllowLocalFirewallRules = 'NotConfigured' } }
function Get-NetFirewallRule { [CmdletBinding()]param($Group) if ($Group -ne 'AiRulesKitVpnGuard') { throw 'a group of others' }
    if ($script:unreadable) { Write-Error 'no access' -ErrorId 'AccessDenied' } elseif (-not $script:rules.Count) { Write-Error 'empty' -ErrorId 'CmdletizationQuery_NotFound_RuleGroup' } else { @($script:rules) } }
function New-NetFirewallRule { param($Name, $Group, $DisplayName, $Description, $Direction, $Action, $Program, $RemoteAddress, $Profile, $Enabled, $InterfaceType, $InterfaceAlias, $ErrorAction)
    if ($script:rules.Count -eq $script:failAt) { throw 'refused by Windows' }
    if (-not $script:task) { [void]$script:log.Add('a rule without the safety net') }
    $r = [pscustomobject]@{ Name = $Name; Group = $Group; Program = $Program; Action = $Action; Direction = $Direction; Enabled = $Enabled; Type = $InterfaceType; Alias = $InterfaceAlias; Remote = $RemoteAddress }
    [void]$script:rules.Add($r); [void]$script:log.Add("+$Name"); $r }
function Remove-NetFirewallRule { param([Parameter(ValueFromPipeline = $true)]$InputObject) process { $script:rules.Remove($InputObject); [void]$script:log.Add("-$($InputObject.Name)") } }
function Get-NetFirewallApplicationFilter { param([Parameter(ValueFromPipeline = $true)]$InputObject) process { [pscustomobject]@{ Program = $InputObject.Program } } }
function Get-ScheduledTask { param($TaskName, $ErrorAction) $script:task }
function Register-ScheduledTask { param($TaskName, $Action, $Trigger, $Settings, $Principal, [switch]$Force, $ErrorAction) $script:task = [pscustomobject]@{ Name = $TaskName; Actions = @($Action); Trigger = $Trigger } }
function Unregister-ScheduledTask { param($TaskName, $Confirm, $ErrorAction) $script:task = $null }
function Test-GuardAdmin { $true }
function Get-GuardDataDir { $work }
$realInit = ${function:Initialize-GuardDataDir}
function Initialize-GuardDataDir { $work }
function Save-GuardFirewallCopy([string]$Folder) { 'copy.wfw' }
function Invoke-GuardCurl([string]$Exe, [string]$Url, [string]$Address) { if ($Exe -like '*probe-?.exe') { $script:curl.probe } else { $script:curl.plain } }
function Read-GuardAnswer([int]$Seconds) { & $script:meanwhile; $script:duringTask = [bool]$script:task; $script:duringRules = $script:rules.Count; $script:answer }

foreach ($name in 'New-NetFirewallRule', 'Remove-NetFirewallRule', 'Get-NetFirewallRule', 'Register-ScheduledTask', 'Unregister-ScheduledTask', 'Get-ScheduledTask', 'Get-NetAdapter', 'Find-NetRoute') {
    if ((Get-Command $name).Source) { Write-Output "FAIL  the command $name is the real one, the test is stopped"; exit 1 }
}

# ---------- the network ----------
$script:proxy = ''; $script:meanwhile = {}
Reset-Pc
$n = Get-GuardNetwork
Check 'VPN is found by the way of the traffic' ($n.Mode -eq 'tunnel' -and $n.Tunnel -eq 'My VPN' -and -not $n.EthernetLike)
$script:route['9.9.9.9'] = 5; $script:route['151.101.1.140'] = 5
Check 'two addresses past the VPN do not confuse the search' ((Get-GuardNetwork).Mode -eq 'tunnel')
$b = @(Get-GuardBindings $n)
Check 'a usual VPN: the ban by the type "cable and Wi-Fi"' ($b.Count -eq 1 -and ($b[0].InterfaceType -join ',') -eq 'Wired,Wireless')
$script:adapters += Adapter 'Modem' 7 243 $true 'Mobile Broadband'
$b = @(Get-GuardBindings $n)
Check 'a mobile modem is closed separately' ($b.Count -eq 2 -and $b[1].InterfaceAlias -eq 'Modem')
Reset-Pc; $script:adapters = @($lan, (Adapter 'TAP' 9 6 $false 'TAP-Windows Adapter'))
$n = Get-GuardNetwork; $b = @(Get-GuardBindings $n)
Check 'VPN, that looks like a cable: the VPN itself is not closed' ($n.EthernetLike -and $b.Count -eq 1 -and $b[0].InterfaceAlias -eq 'Cable' -and -not $b[0].InterfaceType)
Reset-Pc; $script:adapters = @($lan, (Adapter 'vEthernet' 9 6 $false 'Hyper-V Virtual Ethernet Adapter'))
Check 'a virtual machine is not taken for a VPN' ((Get-GuardNetwork).Mode -eq 'none')
Reset-Pc; $script:adapters = @($lan, (Adapter 'Bridge' 9 6 $false 'Microsoft Network Adapter Multiplexor Driver'))
Check 'a network bridge is not taken for a VPN' ((Get-GuardNetwork).Mode -eq 'none')
Reset-Pc; $script:gates = @(9, 5, 1)
Check 'an IPv6 ban through the computer itself is not taken for PPPoE' ((Get-GuardNetwork).Mode -eq 'tunnel')
Reset-Pc; $script:gates = @(9, 40)
Check 'VPN over PPPoE: a refusal, not a false protection' ((Get-GuardNetwork).Mode -eq 'none' -and (Fails { Enable-Guard @($app) 'proxy' } 'PPPoE') -and $script:rules.Count -eq 0)
Reset-Pc; $script:adapters = @($lan)
$n = Get-GuardNetwork
Check 'an unknown connection (PPPoE): a refusal with the reason' ($n.Mode -eq 'none' -and $n.Problem -match 'PPPoE')
$script:vpns = @([pscustomobject]@{ Name = 'Work'; ConnectionStatus = 'Connected' })
Check 'the VPN built into Windows is found' ((Get-GuardNetwork).Mode -eq 'tunnel')
Reset-Pc; $script:route.default = 5; $script:proxy = '127.0.0.1:8080'
$script:gates = @(5)
Check 'VPN-program in proxy mode is found' ((Get-GuardNetwork).Mode -eq 'proxy')
$script:proxy = 'proxy.example:8080'
Check 'a proxy of others in the network is not taken for a VPN' ((Get-GuardNetwork).Mode -eq 'none')
$script:proxy = ''

# ---------- turning on ----------
Check 'no VPN: does not turn on, 0 rules' ((Fails { Enable-Guard @($app) } 'No VPN that is on') -and $script:rules.Count -eq 0 -and -not $script:task)
Reset-Pc; $script:wall = 'False'
Check 'the firewall is off: does not turn on' ((Fails { Enable-Guard @($app) } 'turned off') -and $script:rules.Count -eq 0)
Reset-Pc
$sys = Join-Path ([Environment]::SystemDirectory) 'svchost.exe'
Check 'a program of Windows cannot be closed' ((Fails { Enable-Guard @($sys) } 'program of Windows') -and $script:rules.Count -eq 0)
Check 'an incomplete path, ".." and a network path are refused' ((Get-GuardPathProblem 'a.exe') -and (Get-GuardPathProblem ($work + '\..\x.exe')) -and (Get-GuardPathProblem '\\server\a.exe'))
foreach ($set in @(, $app), @($app, $app2)) {
    $back = @(ConvertFrom-GuardList (ConvertTo-GuardList $set))
    Check "the list of programs gets to the administrator window: $($set.Count)" ($back.Count -eq $set.Count -and ($back -join '|') -ceq ($set -join '|'))
}
$ok = Enable-Guard @(ConvertFrom-GuardList (ConvertTo-GuardList @($app, $app2)))
Check 'on after a "yes"' ($ok -eq 'on' -and $script:rules.Count -eq 3 -and -not $script:task)
Check 'the safety net was there before the first rule and until the answer' ($script:duringTask -and $script:log -notcontains 'a rule without the safety net')
$r = $script:rules[0]
Check 'a rule only blocks and only outwards' ($r.Action -eq 'Block' -and $r.Direction -eq 'Outbound' -and $r.Group -eq 'AiRulesKitVpnGuard' -and $r.Program -eq $app)
$state = Get-GuardState
Check 'the state: on, two programs, the test one is hidden' ($state.On -and $state.Programs.Count -eq 2 -and -not $state.Missing)
$script:log.Clear(); [void](Enable-Guard @($app))
$signs = -join @($script:log | ForEach-Object { $_[0] })
Check 'a repeat: new rules come before the old ones are taken off' ($signs -eq '++---' -and $script:rules.Count -eq 2)
$probes = @($script:rules | ForEach-Object { $_.Program } | Where-Object { $_ -like '*probe-?.exe' })
Check 'a repeat is checked on the copy without a former ban' ($probes.Count -eq 1 -and $probes[0] -eq (Get-GuardProbes)[1])
$first = @($script:rules | ForEach-Object { $_.Name }) -join ','
$script:failAt = 3
Check 'a failure at a repeat: the former protection stays' ((Enable-Guard @($app, $app2)) -eq 'kept' -and (@($script:rules | ForEach-Object { $_.Name }) -join ',') -eq $first -and -not $script:task)
$script:failAt = -1; $script:answer = ''
Check 'a repeat without an answer: the former protection stays' ((Enable-Guard @($app, $app2)) -eq 'kept' -and (@($script:rules | ForEach-Object { $_.Name }) -join ',') -eq $first)
Reset-Pc; Register-GuardUndo 'aaaa1111'; [void](Add-GuardRules 'aaaa1111' @($app) @(@{ InterfaceType = 'Wired' })); $script:answer = 'no'
Check 'the last window was closed without an answer: its rules do not stay forever' ((Enable-Guard @($app)) -eq 'off' -and $script:rules.Count -eq 0 -and -not $script:task)
Reset-Pc; $script:failAt = 1
Check 'a failure at the first switch-on: no rules are left' ((Enable-Guard @($app, $app2)) -eq 'off' -and $script:rules.Count -eq 0 -and -not $script:task)
Reset-Pc; $script:meanwhile = { $script:rules.Clear() }
Check 'the rules were taken off while the window waited: a late "yes" does not count' ((Enable-Guard @($app)) -eq 'off')
Check 'after the confirmation "waits for an answer" is not shown, without an answer it is' $(
    $script:meanwhile = { $script:midway = (Get-GuardState).Pending }; Reset-Pc; $r = Enable-Guard @($app); $r -eq 'on' -and $script:midway -and -not (Get-GuardState).Pending)
$script:meanwhile = {}
Reset-Pc; $script:route.default = 5; $script:gates = @(5)
Check 'only the ordinary user sees the proxy: it turns on' ((Enable-Guard @($app) 'proxy') -eq 'on')
Reset-Pc; $script:answer = 'да'
Check 'the Russian yes works too' ((Enable-Guard @($app)) -eq 'on')
foreach ($no in '', 'no', 'later') {
    Reset-Pc; $script:answer = $no
    Check "answer `"$no`": the rules are taken off at once" ((Enable-Guard @($app)) -eq 'off' -and $script:duringRules -eq 2 -and $script:rules.Count -eq 0 -and -not $script:task)
}
Reset-Pc; $script:curl.probe = $true
Check 'the rules do not work: the protection is taken off, not "on"' ((Enable-Guard @($app)) -eq 'off' -and $script:rules.Count -eq 0)
Reset-Pc; [void](Enable-Guard @($app)); [IO.File]::WriteAllText((Get-GuardProbes)[0], 'x')
Check 'a real check: the ban is seen' ((Test-GuardBlock (Get-GuardNetwork) (Get-GuardProbes)[0]) -eq 'proven')
$script:curl.plain = $false
Check 'neither program got out: an honest "not checked"' ((Test-GuardBlock (Get-GuardNetwork) (Get-GuardProbes)[0]) -eq 'unknown')
Check 'an update into a new folder: the state sees it' (@(Get-GuardFresh @("$work\Opera\1.0\opera.exe") @("$work\Opera\2.0\opera.exe", "$work\Other\x\other.exe")).Count -eq 1 -and -not @(Get-GuardFresh @("$work\Fox\fox.exe") @("$work\Fox Dev\fox.exe")).Count -and -not @(Get-GuardFresh @($app) @($app)).Count)
Rename-Item -LiteralPath $app -NewName 'moved.exe'
Check 'a program moved: the state sees it' (@((Get-GuardState).Missing).Count -eq 1)
Check 'turning off takes off all rules' ((Disable-Guard) -eq 2 -and $script:rules.Count -eq 0 -and -not (Get-GuardState).On)

# ---------- lost rules and reading errors ----------
Reset-Pc; [IO.File]::WriteAllText($app, 'x'); [void](Enable-Guard @($app, $app2))
Check 'all rules are in place: on' ((Get-GuardState).On)
$script:rules.Remove(@($script:rules | Where-Object { $_.Program -eq $app2 })[0])
$state = Get-GuardState
Check 'the rule of one program is gone: the protection is not complete, not "on"' (-not $state.On -and $state.Lost -eq 1 -and $state.Rules -eq 2)
[IO.File]::WriteAllText((Get-GuardConfirmFile), (Get-GuardConfirmed).Stamp)
Check 'a confirmation of module 1.0 is read, but the protection asks to be turned on anew' ((Get-GuardState).On -and -not (Get-GuardState).Pending -and (Get-GuardState).Old -and -not (Get-GuardState).Whole)
$script:unreadable = $true
Check 'the rules cannot be read: turning off does not report success' (Fails { Disable-Guard } 'Could not read the firewall rules')
$script:unreadable = $false; [void](Disable-Guard)
Check 'no rules: this is not an error' (@(Get-GuardRules).Count -eq 0)
Check 'too many files: a refusal before any change' ((Fails { Enable-Guard @(1..81 | ForEach-Object { (Join-Path $work "$_.exe") }) } 'From 1 to 80') -and $script:rules.Count -eq 0)

# ---------- "on" only when it is true ----------
Reset-Pc; [void](Enable-Guard @($app, $app2))
Check 'everything is in place: the protection is complete' ((Get-GuardState).Whole)
$script:wall = 'False'; $state = Get-GuardState
Check 'the firewall was turned off: there are rules, but the protection is not complete' ($state.On -and -not $state.Whole -and $state.Wall -match 'turned off')
$script:wall = 'True'; $script:adapters += Adapter 'Modem' 7 243 $true 'Mobile Broadband'; $state = Get-GuardState
Check 'a modem was connected after the switch-on: the protection is not complete' (-not $state.Whole -and ($state.Bare -join ',') -eq 'Modem')
[void](Enable-Guard @($app, $app2))
Check 'turned on anew: the modem is covered, the protection is complete' ((Get-GuardState).Whole)
$script:adapters += Adapter 'Cable 2' 8 6 $true 'USB network'
Check 'the second cable is covered already: no needless alarm' ((Get-GuardState).Whole)
Reset-Pc; $script:adapters = @($lan, (Adapter 'TAP' 9 6 $false 'TAP-Windows Adapter')); [void](Enable-Guard @($app))
$before = (Get-GuardState).Whole; $script:adapters += Adapter 'Cable 2' 8 6 $true 'USB network'
Check 'VPN, that looks like a cable: a new cable is not covered, and it is seen' ($before -and (Get-GuardState).Bare -contains 'Cable 2')
Reset-Pc; [void](Add-GuardRules 'bbbb2222' @($app) @(@{ InterfaceType = 'Wired' })); [IO.File]::Delete((Get-GuardConfirmFile)); $state = Get-GuardState
Check 'rules that are not confirmed do not count as a protection that is on' (-not $state.On -and -not $state.Whole -and $state.Pending -and $state.Rules -eq 1)
Reset-Pc; [void](Enable-Guard @($app)); [void](Add-GuardRules 'cccc3333' @($app2) @(@{ InterfaceType = 'Wired' })); $state = Get-GuardState
Check 'a new switch-on waits for an answer: the former protection works, the new program is not shown' ($state.Whole -and $state.Pending -and ($state.Programs -join ',') -eq $app)
Reset-Pc; [void](Enable-Guard @($app, $app2)); $state = Get-GuardState
Check 'one of two closed programs was chosen: the other does not silently disappear' ((Get-GuardKept $state @($app)) -join ',' -eq $app2 -and -not @(Get-GuardKept $state @($app, $app2)).Count)
$fake = [pscustomobject]@{ Programs = @('C-old', 'D-one'); Missing = @('C-old'); Fresh = @('C-new') }
Check 'an updated program is closed by its new path, a path that is gone is not taken' ((Get-GuardKept $fake @('E-one')) -join ',' -eq 'D-one,C-new')
[void](Disable-Guard)

# ---------- programs ----------
Reset-Pc
$script:browsers = @([pscustomobject]@{ Name = 'Chrome'; Path = 'C-one'; Main = $false; Running = $false; Percent = 10 }, [pscustomobject]@{ Name = 'Fox'; Path = 'F-one'; Main = $false; Running = $false; Percent = 5 }, [pscustomobject]@{ Name = 'Chrome'; Path = 'C-two'; Main = $true; Running = $true; Percent = 20 })
$list = @(Get-GuardPrograms | Where-Object { $_.Kind -eq 'browser' })
Check 'two copies of one browser are one item, closed together' ($list.Count -eq 2 -and ($list[0].Paths -join ',') -eq 'C-one,C-two' -and $list[0].Main -and $list[0].Running -and $list[0].Percent -eq 30 -and $list[1].Paths.Count -eq 1)
Check 'the list shows what is closed already and how many copies there are' ((Get-GuardMarks $list[0] @() @('C-one')) -join ',' -match 'has a protection rule,copies: 2')
foreach ($f in 'Chat\app-1.0.1\chat.exe', 'Chat\app-1.0.2\chat.exe', 'Chat\old\note.txt', 'Test.Store_2.5.0_x64\app\store.exe', 'Portable\chat.exe') {
    $full = Join-Path $work $f; [void](New-Item -ItemType Directory -Force -Path (Split-Path -Parent $full)); [IO.File]::WriteAllText($full, 'x') }
$script:GuardAppList = @(@{ Name = 'Chat'; Kind = 'messenger'; Exe = @('chat.exe'); Files = @("$work\Chat\app-*\chat.exe") },
    @{ Name = 'Store'; Kind = 'AI'; Exe = @('store.exe'); Package = @('Test.Store'); Inside = @('app\store.exe', 'app\absent.exe'); Files = @() },
    @{ Name = 'No such'; Kind = 'AI'; Exe = @('none.exe'); Files = @("$work\none\none.exe") })
$script:browsers = @([pscustomobject]@{ Name = 'Browser'; Path = $app; Main = $true; Running = $true; Percent = 60 })
$script:running = @((Join-Path $work 'Portable\chat.exe'))
$list = @(Get-GuardPrograms)
Check 'browsers and programs in one list, without those not found' (($list | ForEach-Object { $_.Name }) -join ',' -eq 'Browser,Chat,Store')
Check 'all versions of a program are closed and the one opened from another folder' ($list[1].Paths.Count -eq 3 -and $list[1].Running -and -not $list[2].Running)
Check 'an app from the Microsoft Store: only the files that are there' ($list[2].Paths.Count -eq 1 -and $list[2].Paths[0] -like '*\app\store.exe')
$script:GuardNewest = 1; $script:running = @()
Check 'many old versions: the newest is taken' (@(Get-GuardPrograms)[1].Paths.Count -eq 1); $script:GuardNewest = 5
Check 'a new version of an app from the Store is seen as not closed' (@(Get-GuardFresh @("$work\Test.Store_2.4.0_x64\app\store.exe") @($list[2].Paths)).Count -eq 1)
Check 'addresses: websites apart from the home network' (-not @('1.1.1.1', '172.32.0.1', '100.128.0.1', '2606:4700::1111' | Where-Object { -not (Test-GuardPublicAddress $_) }) -and -not @('192.168.1.1', '10.0.0.1', '172.20.0.1', '100.64.0.1', '127.0.0.1', '169.254.1.1', '224.0.0.1', 'fe80::1', 'fd00::1', '::1' | Where-Object { Test-GuardPublicAddress $_ }))
$two = @([pscustomobject]@{ Paths = @('C-one', 'C-two') }, [pscustomobject]@{ Paths = @('D-one') })
Check 'a second copy of a closed program is seen as open, programs of others are not' ((Get-GuardOpenFiles @('C-one') $two) -join ',' -eq 'C-two' -and -not @(Get-GuardOpenFiles @('C-one', 'C-two') $two).Count)
$me = (Get-Process -Id $PID).Path
$script:links = @([pscustomobject]@{ LocalAddress = '192.0.2.10'; RemoteAddress = '192.168.1.1'; OwningProcess = $PID }, [pscustomobject]@{ LocalAddress = '10.9.0.2'; RemoteAddress = '1.1.1.1'; OwningProcess = $PID })
Check 'the home network and connections through the VPN do not count as going past it' (@(Get-GuardPastVpn (Get-GuardNetwork)).Count -eq 0)
$script:links += [pscustomobject]@{ LocalAddress = '192.0.2.10'; RemoteAddress = '1.1.1.1'; OwningProcess = $PID }
Check 'a connection past the VPN is found and marked in the list' (@(Get-GuardPastVpn (Get-GuardNetwork)) -contains $me -and (Get-GuardMarks ([pscustomobject]@{ Kind = 'AI'; Main = $false; Percent = 0; Running = $false; Paths = @($me) }) @($me)) -contains 'goes now past the VPN')

# ---------- the check of the VPN ----------
. (Join-Path $root 'vpn-check.ps1')
$script:asked = 0; $script:answers = 99
Check 'a proxy: only this computer is taken' ((Get-GuardLocalProxy 'http=proxy.example:80;socks=127.0.0.1:1080') -eq ('socks5h' + '://127.0.0.1:1080') -and (Get-GuardLocalProxy '127.0.0.1:8080') -eq '127.0.0.1:8080' -and (Get-GuardLocalProxy 'http=127.0.0.1:81;https=127.0.0.1:81') -eq '127.0.0.1:81' -and -not (Get-GuardLocalProxy 'proxy.example:80'))
Reset-Pc; $net = Get-GuardNetwork
$inside = Test-GuardIPv6Past $net; $script:route['2606:4700::1111'] = 5; $past6 = Test-GuardIPv6Past $net; $script:route['2606:4700::1111'] = 0
Check 'IPv6 past the VPN is found; through the VPN or without IPv6 it is not an error' (-not $inside -and $past6 -and -not (Test-GuardIPv6Past $net))
function Resolve-DnsName { [CmdletBinding()]param($Name, $Type, [switch]$DnsOnly, [switch]$QuickTimeout)
    $script:asked++; if ($script:asked -le $script:answers) { Write-Error 'no name' -ErrorId 'DNS_ERROR_RCODE_NAME_ERROR' } else { Write-Error 'silent' -ErrorId 'ERROR_TIMEOUT' } }
$sites = @{ 'in.example' = '203.0.113.5'; 'past.example' = '203.0.113.6' }
$dns = ${function:Resolve-DnsName}
function Resolve-DnsName { [CmdletBinding()]param($Name, $Type, [switch]$DnsOnly) if ($sites[$Name]) { [pscustomobject]@{ IPAddress = $sites[$Name] } } }
$script:route['203.0.113.6'] = 5
Check 'a website past the VPN is found before it is contacted; without an address it is not opened' (-not (Get-GuardSiteWay 'in.example' $net).Past -and (Get-GuardSiteWay 'in.example' $net).Address -and (Get-GuardSiteWay 'past.example' $net).Past -and -not (Get-GuardSiteWay 'none.example' $net).Address)
${function:Resolve-DnsName} = $dns
$n = Test-GuardNames
Check 'names: the answer "no such name" is an answer' ($n.Asked -eq 20 -and $n.Silent -eq 0)
$script:asked = 0; $script:answers = 6; $n = Test-GuardNames
Check 'names: silence after six answers, the fault is found' ($n.Silent -eq 3 -and $n.Asked -eq 9)

# ---------- the safety net ----------
Reset-Pc; Register-GuardUndo 'abc12345'
$cmd = "$($script:task.Actions[0].Arguments)"
Check 'the safety net: only the rules of this switch-on, no outside files, the time and a restart' ($cmd -match "-like 'AiRulesKitVpnGuard-abc12345-\*'" -and $cmd -notmatch '-File|EncodedCommand' -and @($script:task.Trigger).Count -eq 2)
$inner = $cmd.Substring($cmd.IndexOf('-Command "') + 10).TrimEnd('"'); $errs = $null
[void][Management.Automation.Language.Parser]::ParseInput($inner, [ref]$null, [ref]$errs)
Check 'the safety net: the command is read without errors' (@($errs).Count -eq 0)
# The command of the task is run on invented commands: at first the firewall does not answer twice.
$mine = [pscustomobject]@{ Name = 'AiRulesKitVpnGuard-abc12345-0' }; $other = [pscustomobject]@{ Name = 'AiRulesKitVpnGuard-ffff0000-0' }
function Undo-Trial([int]$Broken) { $script:tries = 0; $script:broken = $Broken; $script:slept = 0; [void]$script:rules.Add($mine); [void]$script:rules.Add($other)
    & { function Get-NetFirewallRule { param($ErrorAction) $script:tries++; if ($script:tries -le $script:broken) { throw 'the service does not answer' }; @($script:rules) }
        function Start-Sleep { param($Seconds) $script:slept++ }
        & ([scriptblock]::Create($inner)) } }
Undo-Trial 2
Check 'the safety net: the service answered the third time, our rules are taken off, those of others are not' ($script:tries -eq 3 -and -not $script:rules.Contains($mine) -and $script:rules.Contains($other) -and -not $script:task)
Reset-Pc; Register-GuardUndo 'dddd4444'; Undo-Trial 0
Check 'the safety net of the last switch-on does not take off the task of the new one' (-not $script:rules.Contains($mine) -and [bool]$script:task)
Reset-Pc; Register-GuardUndo 'abc12345'; Undo-Trial 99
Check 'the safety net: could not take off, the task stays until the next start' ($script:slept -eq 10 -and $script:rules.Contains($mine) -and [bool]$script:task)
$owner = (Get-Item -LiteralPath $work).GetAccessControl('Owner').GetOwner([Security.Principal.SecurityIdentifier]).Value
Check 'the module does not take a folder not made by an administrator' ($owner -in 'S-1-5-18', 'S-1-5-32-544' -or (Fails { & $realInit $work } 'not made by an administrator'))

# ---------- browsers ----------
Check 'start line: quotes, keys, without quotes' ((Get-GuardCommandPath '"%ProgramFiles%\A b\x.exe" --single -- "%1"') -eq "$env:ProgramFiles\A b\x.exe" -and (Get-GuardCommandPath '%ProgramFiles%\A b\y.exe') -eq "$env:ProgramFiles\A b\y.exe" -and -not (Get-GuardCommandPath 'none'))
$short = "$((New-Object -ComObject Scripting.FileSystemObject).GetFile($app2).ShortPath)"  # on a disk without short names it is the same as the full one
Check 'a short folder name is expanded to the full one' ((Get-GuardCommandPath "`"$short`" -- %1") -eq $app2)
Check 'a short name is expanded in a path with a star too' ((Get-GuardLongPath "$(Split-Path -Parent $short)\app-*\x.exe") -eq "$work\app-*\x.exe")
Check 'the counter of Windows is read' ((ConvertFrom-Rot13 'Puebzr') -eq 'Chrome')
# ---------- zapret and similar programs ----------
. (Join-Path $root 'bypass-common.ps1')
# The check of the VPN above loaded the real functions anew: the invented folder is brought back.
function Get-GuardDataDir { $work }
function Initialize-GuardDataDir { $work }
if (-not (Get-BypassFile).StartsWith($work)) { Write-Output 'FAIL  the folder is the real one, the test is stopped'; exit 1 }
$fakeRule = '--filter-udp 19294-19344,50000-50100 --filter-l7 discord,stun --dpi-desync fake --dpi-desync-repeats 6'
$winws = '"%ProgramFiles%\Tools\zapret\bin\winws.exe" --wf-udp 443,19294-19344 --filter-udp=443 --dpi-desync=fake --new ' + $fakeRule + ' --new --filter-udp 1024-65535 --dpi-desync fake --dpi-desync-any-protocol 1'
function Svc($name, $path, $state = 'Running', $start = 'Auto', $id = 700) { [pscustomobject]@{ Name = $name; PathName = $path; State = $state; StartMode = $start; DelayedAutoStart = $false; ProcessId = $(if ($state -eq 'Running') { $id } else { 0 }) } }
function Proc($name, $id, $parent = 4) { [pscustomobject]@{ Name = $name; ProcessId = $id; ParentProcessId = $parent } }
function Reset-Bypass($services, $procs) {
    $script:svc = @((Svc 'Spooler' '%SystemRoot%\System32\spoolsv.exe' 'Running' 'Auto' 50), (Svc 'WinDivert' '\??\%ProgramFiles%\Tools\zapret\bin\WinDivert64.sys' 'Running' 'Manual' 0)) + @($services | Where-Object { $_ })
    $script:procs = @(Proc 'explorer.exe' 10) + @($procs | Where-Object { $_ })
    $script:cimFails = $false; $script:stopFails = $false; $script:startFails = $false; $script:did = New-Object Collections.ArrayList
    [IO.File]::WriteAllText((Get-BypassFile), '[]')
}
function Get-CimInstance { param($ClassName, $ErrorAction) if ($script:cimFails) { throw 'no access' }; if ($ClassName -ne 'Win32_Service') { return $script:procs }
    # Like the real Windows: with a long start line the path is empty and the kind of start is unknown.
    $script:svc | ForEach-Object { $long = $_.PathName.Length -gt 200; [pscustomobject]@{ Name = $_.Name; State = $_.State; ProcessId = $_.ProcessId; PathName = $(if ($long) { '' } else { $_.PathName }); StartMode = $(if ($long) { 'Unknown' } else { $_.StartMode }) } } }
function One($name) { $script:svc | Where-Object { $_.Name -eq $name } }
function Set-Service { param($Name, $StartupType, $ErrorAction) [void]$script:did.Add("start=$StartupType $Name"); (One $Name).StartMode = "$StartupType" -replace 'Automatic', 'Auto' }
function Set-BypassDelayed($Name) { [void]$script:did.Add("delayed $Name"); (One $Name).DelayedAutoStart = $true }
function Stop-Service { param($Name, $ErrorAction) if ($script:stopFails) { throw 'does not stop' }; [void]$script:did.Add("stop $Name"); (One $Name).State = 'Stopped' }
function Start-Service { param($Name, $ErrorAction) if ($script:startFails -or (One $Name).StartMode -eq 'Disabled') { throw 'does not start' }; [void]$script:did.Add("run $Name"); (One $Name).State = 'Running' }
$realPath = ${function:Get-BypassPath}
function Get-BypassPath($Name) { $s = One $Name; [pscustomobject]@{ Path = $s.PathName; Kind = 'ExpandString'; Start = $s.StartMode; Delayed = $s.DelayedAutoStart } }
function Set-BypassPath($Name, $Path, $Kind) { [void]$script:did.Add("path $Name"); (One $Name).PathName = $Path }
function Start-Sleep { param($Milliseconds, $Seconds) }

$own = & $realPath 'Schedule'
Check 'the settings of the service are read from the registry without administrator rights' ($own.Path -match 'svchost' -and $own.Start -eq 'Auto' -and $own.Kind -eq 'ExpandString')
Check 'the invented line of zapret is long like the real one' ($winws.Length -gt 200)
Reset-Bypass
$b = Get-GuardBypass
Check 'zapret: it is not there: "none", nothing to ask about; the WinDivert driver by itself is no trouble' ($b.State -eq 'none' -and -not $b.Ask)
Reset-Bypass (Svc 'zapret' $winws) (Proc 'winws.exe' 700)
$b = Get-GuardBypass
Check 'zapret: the service is found once, the voice rule is seen' ($b.State -eq 'running' -and $b.Ask -and $b.Items.Count -eq 1 -and $b.Items[0].Title -eq 'zapret' -and $b.Items[0].Voice)
Reset-Bypass (Svc 'my-helper' '"%ProgramFiles%\X\goodbyedpi.exe" -9') $null
Check 'GoodbyeDPI is found under another service name; nothing is said about its voice rule' ((Get-GuardBypass).Items[0].Title -eq 'GoodbyeDPI' -and -not (Get-GuardBypass).Items[0].Voice)
Reset-Bypass (Svc 'zapret' '%ProgramFiles%\X\nssm.exe') @((Proc 'nssm.exe' 700), (Proc 'cmd.exe' 701 700), (Proc 'winws.exe' 702 701))
Check 'zapret: a program the service started is not "started by hand"' ((Get-GuardBypass).Items.Count -eq 1)
Reset-Bypass $null (Proc 'winws.exe' 900 10)
$b = Get-GuardBypass
Check 'zapret: started from a window, not as a service' ($b.State -eq 'running' -and $b.Items[0].Kind -eq 'window')
Reset-Bypass (Svc 'zapret' $winws 'Stopped' 'Manual')
$b = Get-GuardBypass
Check 'zapret: installed but off, no question' ($b.State -eq 'stopped' -and -not $b.Ask)
Reset-Bypass (Svc 'zapret' $winws 'Stopped' 'Auto')
Check 'zapret: off, but it comes back with Windows, there is a question' ((Get-GuardBypass).Ask)
$script:cimFails = $true
$b = Get-GuardBypass
Check 'zapret: no access is "unknown", not "not found"' ($b.State -eq 'unknown' -and -not $b.Ask -and (Get-BypassText $b) -match 'Could not')
$script:cimFails = $false; $script:procs = @()
Check 'zapret: an empty list of programs is also "unknown"' ((Get-GuardBypass).State -eq 'unknown')

$cut = Remove-BypassVoiceRule $winws
Check 'the voice rule: only fake is taken out of it, the rest is word for word' ($cut -ceq $winws.Replace(' --filter-l7 discord,stun --dpi-desync fake', ' --filter-l7 discord,stun') -and -not (Test-BypassVoiceRule $cut))
Check 'the voice rule: written with "="' ((Remove-BypassVoiceRule 'winws.exe --filter-udp=50000-50100 --filter-l7=stun --dpi-desync=fake --new --filter-tcp=443 --dpi-desync=fake') -ceq 'winws.exe --filter-udp=50000-50100 --filter-l7=stun --new --filter-tcp=443 --dpi-desync=fake')
Check 'the voice rule: ports of others and the common rule for games are not touched' (-not (Test-BypassVoiceRule 'winws.exe --filter-udp 443 --filter-l7 stun --dpi-desync fake --new --filter-udp 1024-65535 --dpi-desync fake'))

Reset-Bypass (Svc 'zapret' $winws) (Proc 'winws.exe' 700)
[void](Disable-GuardBypass @())
Check 'zapret: no consent to the service: nothing is changed, there is no copy' ($script:did.Count -eq 0 -and @(Get-BypassSaved).Count -eq 0)
$r = Disable-GuardBypass @('zapret', 'Spooler')
$s = One 'zapret'
Check 'turning off: manual start, stopped; the service of others is whole' ($r -eq 1 -and $s.StartMode -eq 'Manual' -and $s.State -eq 'Stopped' -and ($script:did -join '|') -eq 'start=Manual zapret|stop zapret' -and (One 'Spooler').State -eq 'Running')
$script:did.Clear(); [void](Disable-GuardBypass @('zapret'))
Check 'turning off the second time does nothing and does not spoil the copy' ($script:did.Count -eq 0 -and @(Get-BypassSaved)[0].Start -eq 'Auto')
$r = Restore-GuardBypass
Check 'bringing back: the former start and it works again' ($r -eq 1 -and $s.StartMode -eq 'Auto' -and $s.State -eq 'Running' -and $s.PathName -ceq $winws -and $script:did -notcontains 'path zapret')
$script:did.Clear()
Check 'bringing back the second time: nothing to bring back' ((Restore-GuardBypass) -eq 0 -and $script:did.Count -eq 0)
$s.StartMode = 'Manual'; [void](Disable-GuardBypass @('zapret')); [void](Restore-GuardBypass)
Check 'the start was manual, it is manual after bringing back too' ($s.StartMode -eq 'Manual' -and $s.State -eq 'Running')
Reset-Bypass (Svc 'zapret' $winws); (One 'zapret').DelayedAutoStart = $true; [void](Disable-GuardBypass @('zapret')); [void](Restore-GuardBypass)
Check 'a delayed start comes back delayed' ($script:did -contains 'delayed zapret')
Reset-Bypass (Svc 'zapret' $winws 'Running' 'Disabled'); [void](Disable-GuardBypass @('zapret'))
Check 'a forbidden start is not loosened to manual' ((One 'zapret').StartMode -eq 'Disabled' -and (One 'zapret').State -eq 'Stopped')
[void](Restore-GuardBypass)
Check 'a service with a forbidden start comes back running and forbidden again' ((One 'zapret').StartMode -eq 'Disabled' -and (One 'zapret').State -eq 'Running')
Reset-Bypass (Svc 'zapret' $winws); [void](Disable-GuardBypass @('zapret')); (One 'zapret').State = 'Running'; [void](Disable-GuardBypass @('zapret')); [void](Restore-GuardBypass)
Check 'turned off, started by hand, turned off again: the former start is not lost' ((One 'zapret').StartMode -eq 'Auto' -and (One 'zapret').State -eq 'Running')
Reset-Bypass (Svc 'zapret' $winws); [void](Disable-GuardBypass @('zapret')); $init = ${function:Initialize-GuardDataDir}; function Initialize-GuardDataDir { throw 'not made by an administrator' }; $script:did.Clear()
Check 'a copy from a folder of others is not taken: the service is not touched' ((Fails { Restore-GuardBypass } 'not made by an administrator') -and (Fails { Disable-GuardBypass @('zapret') } 'not made by an administrator') -and $script:did.Count -eq 0)
${function:Initialize-GuardDataDir} = $init
# The talk in the window: the same functions from bypass.ps1, the answers and codes of the check are invented.
$tree = [Management.Automation.Language.Parser]::ParseFile((Join-Path $root 'bypass.ps1'), [ref]$null, [ref]$null)
foreach ($f in $tree.FindAll({ param($a) $a -is [Management.Automation.Language.FunctionDefinitionAst] }, $false)) { if ($f.Name -eq 'Confirm-BypassVpn') { . ([scriptblock]::Create($f.Extent.Text.Replace("& (Join-Path `$PSHOME 'powershell.exe') -NoProfile", 'FakeCheck -NoProfile').Replace('$PSScriptRoot', '$root'))) } }
function FakeCheck { $script:checks++; $global:LASTEXITCODE = $script:checkCode }
function Read-Host { param($Prompt) if ($Prompt -like 'The number*') { $script:menu++; '2' } else { '' } }
function Invoke-BypassBack($What) { $script:back = $What }
function Talk($code, $before) { $script:checks = 0; $script:menu = 0; $script:back = ''; $script:checkCode = $code; Confirm-BypassVpn $before 6>$null; "$($script:checks) $($script:menu) $($script:back)".Trim() }
Check 'window: the VPN was off, it is not checked and bringing back is not offered' ((Talk 3 'none') -eq '0 0')
Check 'window: the VPN is fine or the check itself failed, bringing back is not offered' ((Talk 0 'tunnel') -eq '1 0' -and (Talk 5 'tunnel') -eq '1 0' -and (Talk 1 'tunnel') -eq '1 0')
Check 'window: the VPN did not turn on or has a fault, bringing back is offered' ((Talk 3 'tunnel') -eq '1 1 novoice' -and (Talk 4 'proxy') -eq '1 1 novoice')
Reset-Bypass (Svc 'zapret' $winws); $script:stopFails = $true
Check 'did not stop: an error, and the former start is in place' ((Fails { Disable-GuardBypass @('zapret') } 'does not stop') -and (One 'zapret').StartMode -eq 'Auto')
Reset-Bypass (Svc 'zapret' $winws); $keep = ${function:Save-BypassSaved}; function Save-BypassSaved { throw 'the copy was not written' }
Check 'no copy, nothing is changed' ((Fails { Disable-GuardBypass @('zapret') } 'copy') -and $script:did.Count -eq 0)
${function:Save-BypassSaved} = $keep

Reset-Bypass (Svc 'zapret' $winws); [void](Disable-GuardBypass @('zapret'))
[void](Restore-GuardBypass -NoVoice); $s = One 'zapret'
Check 'without the voice rule: it works, there is no voice rule, the start is the former one' ($s.State -eq 'Running' -and $s.StartMode -eq 'Auto' -and $s.PathName -ceq $cut)
[void](Disable-GuardBypass @('zapret')); [void](Restore-GuardBypass)
Check 'after that "bring back" gives the very first setting' ($s.PathName -ceq $winws -and $s.State -eq 'Running')
Reset-Bypass (Svc 'zapret' $winws); [void](Disable-GuardBypass @('zapret')); [void](Restore-GuardBypass -NoVoice); [void](Restore-GuardBypass)
Check 'it can be brought back right from the form "without the voice rule": the service is restarted with the former line' ((One 'zapret').PathName -ceq $winws -and (One 'zapret').State -eq 'Running' -and $script:did[-1] -eq 'run zapret' -and @($script:did -eq 'stop zapret').Count -eq 2)
Reset-Bypass (Svc 'zapret' $winws); [void](Disable-GuardBypass @('zapret')); $script:startFails = $true
Check 'it did not start without the rule: the start line is the former one, the service is off' ((Fails { Restore-GuardBypass -NoVoice } 'does not start') -and (One 'zapret').PathName -ceq $winws -and (One 'zapret').StartMode -eq 'Manual')
$script:startFails = $false
Check 'after a failure the usual way back still works' ((Restore-GuardBypass) -eq 1 -and (One 'zapret').State -eq 'Running')
Reset-Bypass (Svc 'zapret' $winws); [void](Disable-GuardBypass @('zapret')); (One 'zapret').PathName = '"%ProgramFiles%\new\winws.exe" --filter-tcp=80'; [void](Restore-GuardBypass)
Check 'zapret was installed again: the new start line is not overwritten' ((One 'zapret').PathName -match 'new\\winws')
Reset-Bypass (Svc 'zapret' $winws); [void](Disable-GuardBypass @('zapret')); $script:svc = @($script:svc | Where-Object { $_.Name -ne 'zapret' })
Check 'the zapret service is gone: bringing back says so and is not silent' (Fails { Restore-GuardBypass } 'is gone')

# ---------- the voice ----------
function Get-GuardSiteWay($Name, $Net) { [pscustomobject]@{ Address = $script:voiceIp; Past = $script:voicePast } }
function Invoke-GuardStun($Address, $Port) { [void]$script:did.Add("udp $Port"); $Port -in $script:open }
function Voice($open, $past = $false, $ip = '203.0.113.9') { $script:did.Clear(); $script:open = $open; $script:voicePast = $past; $script:voiceIp = $ip; Test-GuardVoice ([pscustomobject]@{ Mode = 'tunnel' }) }
Check 'voice: both ports answered, fine' ((Voice @(3478, 19302)) -eq 'fine')
Check 'voice: only the voice port is silent, something is in the way' ((Voice @(3478)) -eq 'broken')
Check 'voice: both are silent, unknown' ((Voice @()) -eq 'unknown')
Check 'voice: the way is past the VPN or there is no address, not a single request' ((Voice @(3478, 19302) $true) -eq 'unknown' -and $script:did.Count -eq 0 -and (Voice @(3478, 19302) $false '') -eq 'unknown' -and $script:did.Count -eq 0)

Write-Output "PASS $($script:pass), FAIL $($script:fail)"
exit [int]($script:fail -gt 0)
