# Тест без изменений сети: все команды Windows, которые что-то меняют, заменены выдуманными.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
. (Join-Path $root 'guard-common.ps1')
[Console]::OutputEncoding = New-Object Text.UTF8Encoding $false
$script:pass = 0; $script:fail = 0
function Check([string]$Title, [bool]$Ok) {
    if ($Ok) { $script:pass++; Write-Output "PASS  $Title" } else { $script:fail++; Write-Output "FAIL  $Title" }
}
function Fails([scriptblock]$Code, [string]$Like) { try { & $Code | Out-Null; return $false } catch { return "$($_.Exception.Message)" -match $Like } }

# ---------- выдуманный компьютер ----------
# Модули Windows загружаем заранее и запрещаем автозагрузку: иначе они вернут настоящие команды поверх выдуманных.
Import-Module ScheduledTasks, NetSecurity, NetAdapter, NetTCPIP, VpnClient -ErrorAction Stop
$PSModuleAutoLoadingPreference = 'None'
$work = Join-Path (Get-GuardLongPath $env:TEMP) ('ai-kit-guard-test-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $work | Out-Null
$app = Join-Path $work 'browser one.exe'; [IO.File]::WriteAllText($app, 'x')
$app2 = Join-Path $work 'second.exe'; [IO.File]::WriteAllText($app2, 'x')
function Adapter($n, $i, $t, $hard, $d) { [pscustomobject]@{ Name = $n; ifIndex = $i; InterfaceType = $t; HardwareInterface = $hard; InterfaceDescription = $d; Status = 'Up' } }
$lan = Adapter 'Кабель' 5 6 $true 'Network card'
$tun = Adapter 'My VPN' 9 53 $false 'Wintun Tunnel'
function Reset-Pc {
    $script:gates = @(5, 9); $script:browsers = @()
    $script:adapters = @($lan, $tun); $script:route = @{ default = 9 }; $script:vpns = @()
    $script:rules = New-Object Collections.ArrayList; $script:log = New-Object Collections.ArrayList
    $script:task = $null; $script:unreadable = $false; $script:running = @(); $script:links = @(); $script:failAt = -1; $script:wall = 'True'; $script:answer = 'да'; $script:curl = @{ probe = $false; plain = $true }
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
function Get-NetFirewallRule { [CmdletBinding()]param($Group) if ($Group -ne 'AiRulesKitVpnGuard') { throw 'чужая группа' }
    if ($script:unreadable) { Write-Error 'нет доступа' -ErrorId 'AccessDenied' } elseif (-not $script:rules.Count) { Write-Error 'пусто' -ErrorId 'CmdletizationQuery_NotFound_RuleGroup' } else { @($script:rules) } }
function New-NetFirewallRule { param($Name, $Group, $DisplayName, $Description, $Direction, $Action, $Program, $RemoteAddress, $Profile, $Enabled, $InterfaceType, $InterfaceAlias, $ErrorAction)
    if ($script:rules.Count -eq $script:failAt) { throw 'отказ Windows' }
    if (-not $script:task) { [void]$script:log.Add('правило без страховки') }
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
    if ((Get-Command $name).Source) { Write-Output "FAIL  команда $name настоящая, тест остановлен"; exit 1 }
}

# ---------- сеть ----------
$script:proxy = ''; $script:meanwhile = {}
Reset-Pc
$n = Get-GuardNetwork
Check 'VPN найден по пути трафика' ($n.Mode -eq 'tunnel' -and $n.Tunnel -eq 'My VPN' -and -not $n.EthernetLike)
$script:route['9.9.9.9'] = 5; $script:route['151.101.1.140'] = 5
Check 'два адреса мимо VPN не сбивают поиск' ((Get-GuardNetwork).Mode -eq 'tunnel')
$b = @(Get-GuardBindings $n)
Check 'обычный VPN: запрет по типу «кабель и Wi-Fi»' ($b.Count -eq 1 -and ($b[0].InterfaceType -join ',') -eq 'Wired,Wireless')
$script:adapters += Adapter 'Модем' 7 243 $true 'Mobile Broadband'
$b = @(Get-GuardBindings $n)
Check 'мобильный модем закрыт отдельно' ($b.Count -eq 2 -and $b[1].InterfaceAlias -eq 'Модем')
Reset-Pc; $script:adapters = @($lan, (Adapter 'TAP' 9 6 $false 'TAP-Windows Adapter'))
$n = Get-GuardNetwork; $b = @(Get-GuardBindings $n)
Check 'VPN, похожий на кабель: сам VPN не закрыт' ($n.EthernetLike -and $b.Count -eq 1 -and $b[0].InterfaceAlias -eq 'Кабель' -and -not $b[0].InterfaceType)
Reset-Pc; $script:adapters = @($lan, (Adapter 'vEthernet' 9 6 $false 'Hyper-V Virtual Ethernet Adapter'))
Check 'виртуальная машина не принята за VPN' ((Get-GuardNetwork).Mode -eq 'none')
Reset-Pc; $script:adapters = @($lan, (Adapter 'Мост' 9 6 $false 'Microsoft Network Adapter Multiplexor Driver'))
Check 'сетевой мост не принят за VPN' ((Get-GuardNetwork).Mode -eq 'none')
Reset-Pc; $script:gates = @(9, 5, 1)
Check 'запрет IPv6 через сам компьютер не принят за PPPoE' ((Get-GuardNetwork).Mode -eq 'tunnel')
Reset-Pc; $script:gates = @(9, 40)
Check 'VPN поверх PPPoE: отказ, а не ложная защита' ((Get-GuardNetwork).Mode -eq 'none' -and (Fails { Enable-Guard @($app) 'proxy' } 'PPPoE') -and $script:rules.Count -eq 0)
Reset-Pc; $script:adapters = @($lan)
$n = Get-GuardNetwork
Check 'неизвестное соединение (PPPoE): отказ с причиной' ($n.Mode -eq 'none' -and $n.Problem -match 'PPPoE')
$script:vpns = @([pscustomobject]@{ Name = 'Работа'; ConnectionStatus = 'Connected' })
Check 'встроенный VPN Windows найден' ((Get-GuardNetwork).Mode -eq 'tunnel')
Reset-Pc; $script:route.default = 5; $script:proxy = '127.0.0.1:8080'
$script:gates = @(5)
Check 'VPN-программа в режиме прокси найдена' ((Get-GuardNetwork).Mode -eq 'proxy')
$script:proxy = 'proxy.example:8080'
Check 'чужой прокси в сети не принят за VPN' ((Get-GuardNetwork).Mode -eq 'none')
$script:proxy = ''

# ---------- включение ----------
Check 'нет VPN: не включается, правил 0' ((Fails { Enable-Guard @($app) } 'VPN не найден') -and $script:rules.Count -eq 0 -and -not $script:task)
Reset-Pc; $script:wall = 'False'
Check 'брандмауэр выключен: не включается' ((Fails { Enable-Guard @($app) } 'выключен') -and $script:rules.Count -eq 0)
Reset-Pc
$sys = Join-Path ([Environment]::SystemDirectory) 'svchost.exe'
Check 'программу Windows закрыть нельзя' ((Fails { Enable-Guard @($sys) } 'программа Windows') -and $script:rules.Count -eq 0)
Check 'неполный путь, «..» и сетевой путь отклонены' ((Get-GuardPathProblem 'a.exe') -and (Get-GuardPathProblem ($work + '\..\x.exe')) -and (Get-GuardPathProblem '\\server\a.exe'))
foreach ($set in @(, $app), @($app, $app2)) {
    $back = @(ConvertFrom-GuardList (ConvertTo-GuardList $set))
    Check "список программ доходит до окна администратора: $($set.Count)" ($back.Count -eq $set.Count -and ($back -join '|') -ceq ($set -join '|'))
}
$ok = Enable-Guard @(ConvertFrom-GuardList (ConvertTo-GuardList @($app, $app2)))
Check 'включено после «да»' ($ok -eq 'on' -and $script:rules.Count -eq 3 -and -not $script:task)
Check 'страховка стояла до первого правила и до ответа' ($script:duringTask -and $script:log -notcontains 'правило без страховки')
$r = $script:rules[0]
Check 'правило только запрещает и только наружу' ($r.Action -eq 'Block' -and $r.Direction -eq 'Outbound' -and $r.Group -eq 'AiRulesKitVpnGuard' -and $r.Program -eq $app)
$state = Get-GuardState
Check 'состояние: включена, две программы, проверочная скрыта' ($state.On -and $state.Programs.Count -eq 2 -and -not $state.Missing)
$script:log.Clear(); [void](Enable-Guard @($app))
$signs = -join @($script:log | ForEach-Object { $_[0] })
Check 'повтор: новые правила раньше снятия старых' ($signs -eq '++---' -and $script:rules.Count -eq 2)
$probes = @($script:rules | ForEach-Object { $_.Program } | Where-Object { $_ -like '*probe-?.exe' })
Check 'повтор проверяется на копии без прежнего запрета' ($probes.Count -eq 1 -and $probes[0] -eq (Get-GuardProbes)[1])
$first = @($script:rules | ForEach-Object { $_.Name }) -join ','
$script:failAt = 3
Check 'сбой при повторе: прежняя защита осталась' ((Enable-Guard @($app, $app2)) -eq 'kept' -and (@($script:rules | ForEach-Object { $_.Name }) -join ',') -eq $first -and -not $script:task)
$script:failAt = -1; $script:answer = ''
Check 'повтор без ответа: прежняя защита осталась' ((Enable-Guard @($app, $app2)) -eq 'kept' -and (@($script:rules | ForEach-Object { $_.Name }) -join ',') -eq $first)
Reset-Pc; Register-GuardUndo 'aaaa1111'; [void](Add-GuardRules 'aaaa1111' @($app) @(@{ InterfaceType = 'Wired' })); $script:answer = 'нет'
Check 'прошлое окно закрыли без ответа: его правила не остаются навсегда' ((Enable-Guard @($app)) -eq 'off' -and $script:rules.Count -eq 0 -and -not $script:task)
Reset-Pc; $script:failAt = 1
Check 'сбой при первом включении: правил не осталось' ((Enable-Guard @($app, $app2)) -eq 'off' -and $script:rules.Count -eq 0 -and -not $script:task)
Reset-Pc; $script:meanwhile = { $script:rules.Clear() }
Check 'правила сняли, пока окно ждало: позднее «да» не считается' ((Enable-Guard @($app)) -eq 'off')
Check 'после подтверждения «ждёт ответа» не показывается, без него — да' $(
    $script:meanwhile = { $script:midway = (Get-GuardState).Pending }; Reset-Pc; $r = Enable-Guard @($app); $r -eq 'on' -and $script:midway -and -not (Get-GuardState).Pending)
$script:meanwhile = {}
Reset-Pc; $script:route.default = 5; $script:gates = @(5)
Check 'прокси виден только обычному пользователю: включается' ((Enable-Guard @($app) 'proxy') -eq 'on')
foreach ($no in '', 'нет', 'дальше') {
    Reset-Pc; $script:answer = $no
    Check "ответ «$no»: правила сняты сразу" ((Enable-Guard @($app)) -eq 'off' -and $script:duringRules -eq 2 -and $script:rules.Count -eq 0 -and -not $script:task)
}
Reset-Pc; $script:curl.probe = $true
Check 'правила не действуют: защита снята, а не «включена»' ((Enable-Guard @($app)) -eq 'off' -and $script:rules.Count -eq 0)
Reset-Pc; [void](Enable-Guard @($app)); [IO.File]::WriteAllText((Get-GuardProbes)[0], 'x')
Check 'проверка делом: запрет виден' ((Test-GuardBlock (Get-GuardNetwork) (Get-GuardProbes)[0]) -eq 'proven')
$script:curl.plain = $false
Check 'обе программы не вышли: честно «не проверено»' ((Test-GuardBlock (Get-GuardNetwork) (Get-GuardProbes)[0]) -eq 'unknown')
Check 'обновление в новую папку: состояние это видит' (@(Get-GuardFresh @("$work\Opera\1.0\opera.exe") @("$work\Opera\2.0\opera.exe", "$work\Other\x\other.exe")).Count -eq 1 -and -not @(Get-GuardFresh @("$work\Fox\fox.exe") @("$work\Fox Dev\fox.exe")).Count -and -not @(Get-GuardFresh @($app) @($app)).Count)
Rename-Item -LiteralPath $app -NewName 'moved.exe'
Check 'программа переехала: состояние это видит' (@((Get-GuardState).Missing).Count -eq 1)
Check 'выключение снимает все правила' ((Disable-Guard) -eq 2 -and $script:rules.Count -eq 0 -and -not (Get-GuardState).On)

# ---------- пропажа правил и ошибки чтения ----------
Reset-Pc; [IO.File]::WriteAllText($app, 'x'); [void](Enable-Guard @($app, $app2))
Check 'все правила на месте: включена' ((Get-GuardState).On)
$script:rules.Remove(@($script:rules | Where-Object { $_.Program -eq $app2 })[0])
$state = Get-GuardState
Check 'правило одной программы пропало: защита неполная, а не «включена»' (-not $state.On -and $state.Lost -eq 1 -and $state.Rules -eq 2)
[IO.File]::WriteAllText((Get-GuardConfirmFile), (Get-GuardConfirmed).Stamp)
Check 'подтверждение от модуля 1.0 читается, но защита просит включить её заново' ((Get-GuardState).On -and -not (Get-GuardState).Pending -and (Get-GuardState).Old -and -not (Get-GuardState).Whole)
$script:unreadable = $true
Check 'правила не читаются: выключение не сообщает об успехе' (Fails { Disable-Guard } 'Не удалось прочитать правила')
$script:unreadable = $false; [void](Disable-Guard)
Check 'правил нет: это не ошибка' (@(Get-GuardRules).Count -eq 0)
Check 'слишком много файлов: отказ до изменений' ((Fails { Enable-Guard @(1..81 | ForEach-Object { (Join-Path $work "$_.exe") }) } 'от 1 до 80') -and $script:rules.Count -eq 0)

# ---------- «включена» — только когда это правда ----------
Reset-Pc; [void](Enable-Guard @($app, $app2))
Check 'всё на месте: защита полная' ((Get-GuardState).Whole)
$script:wall = 'False'; $state = Get-GuardState
Check 'брандмауэр выключили: правила есть, но защита не полная' ($state.On -and -not $state.Whole -and $state.Wall -match 'выключен')
$script:wall = 'True'; $script:adapters += Adapter 'Модем' 7 243 $true 'Mobile Broadband'; $state = Get-GuardState
Check 'подключили модем после включения: защита не полная' (-not $state.Whole -and ($state.Bare -join ',') -eq 'Модем')
[void](Enable-Guard @($app, $app2))
Check 'включили заново: модем перекрыт, защита полная' ((Get-GuardState).Whole)
$script:adapters += Adapter 'Кабель 2' 8 6 $true 'USB network'
Check 'второй кабель уже перекрыт: лишней тревоги нет' ((Get-GuardState).Whole)
Reset-Pc; $script:adapters = @($lan, (Adapter 'TAP' 9 6 $false 'TAP-Windows Adapter')); [void](Enable-Guard @($app))
$before = (Get-GuardState).Whole; $script:adapters += Adapter 'Кабель 2' 8 6 $true 'USB network'
Check 'VPN, похожий на кабель: новый кабель не перекрыт, и это видно' ($before -and (Get-GuardState).Bare -contains 'Кабель 2')
Reset-Pc; [void](Add-GuardRules 'bbbb2222' @($app) @(@{ InterfaceType = 'Wired' })); [IO.File]::Delete((Get-GuardConfirmFile)); $state = Get-GuardState
Check 'неподтверждённые правила не считаются включённой защитой' (-not $state.On -and -not $state.Whole -and $state.Pending -and $state.Rules -eq 1)
Reset-Pc; [void](Enable-Guard @($app)); [void](Add-GuardRules 'cccc3333' @($app2) @(@{ InterfaceType = 'Wired' })); $state = Get-GuardState
Check 'новое включение ждёт ответа: прежняя защита в силе, новая программа не показана' ($state.Whole -and $state.Pending -and ($state.Programs -join ',') -eq $app)
Reset-Pc; [void](Enable-Guard @($app, $app2)); $state = Get-GuardState
Check 'выбрали одну из двух закрытых: вторая не пропадает молча' ((Get-GuardKept $state @($app)) -join ',' -eq $app2 -and -not @(Get-GuardKept $state @($app, $app2)).Count)
$fake = [pscustomobject]@{ Programs = @('C-old', 'D-one'); Missing = @('C-old'); Fresh = @('C-new') }
Check 'обновлённая программа закрывается по новому пути, пропавший путь не берётся' ((Get-GuardKept $fake @('E-one')) -join ',' -eq 'D-one,C-new')
[void](Disable-Guard)

# ---------- программы ----------
Reset-Pc
$script:browsers = @([pscustomobject]@{ Name = 'Chrome'; Path = 'C-one'; Main = $false; Running = $false; Percent = 10 }, [pscustomobject]@{ Name = 'Fox'; Path = 'F-one'; Main = $false; Running = $false; Percent = 5 }, [pscustomobject]@{ Name = 'Chrome'; Path = 'C-two'; Main = $true; Running = $true; Percent = 20 })
$list = @(Get-GuardPrograms | Where-Object { $_.Kind -eq 'браузер' })
Check 'две копии одного браузера — один пункт, закрываются вместе' ($list.Count -eq 2 -and ($list[0].Paths -join ',') -eq 'C-one,C-two' -and $list[0].Main -and $list[0].Running -and $list[0].Percent -eq 30 -and $list[1].Paths.Count -eq 1)
Check 'в списке видно, что уже закрыто и сколько копий' ((Get-GuardMarks $list[0] @() @('C-one')) -join ',' -match 'есть правило защиты,копий: 2')
foreach ($f in 'Chat\app-1.0.1\chat.exe', 'Chat\app-1.0.2\chat.exe', 'Chat\old\note.txt', 'Test.Store_2.5.0_x64\app\store.exe', 'Portable\chat.exe') {
    $full = Join-Path $work $f; [void](New-Item -ItemType Directory -Force -Path (Split-Path -Parent $full)); [IO.File]::WriteAllText($full, 'x') }
$script:GuardAppList = @(@{ Name = 'Chat'; Kind = 'общение'; Exe = @('chat.exe'); Files = @("$work\Chat\app-*\chat.exe") },
    @{ Name = 'Store'; Kind = 'ИИ'; Exe = @('store.exe'); Package = @('Test.Store'); Inside = @('app\store.exe', 'app\absent.exe'); Files = @() },
    @{ Name = 'Нет такой'; Kind = 'ИИ'; Exe = @('none.exe'); Files = @("$work\none\none.exe") })
$script:browsers = @([pscustomobject]@{ Name = 'Браузер'; Path = $app; Main = $true; Running = $true; Percent = 60 })
$script:running = @((Join-Path $work 'Portable\chat.exe'))
$list = @(Get-GuardPrograms)
Check 'браузеры и программы одним списком, ненайденных нет' (($list | ForEach-Object { $_.Name }) -join ',' -eq 'Браузер,Chat,Store')
Check 'у программы закрываются все версии и открытая из другой папки' ($list[1].Paths.Count -eq 3 -and $list[1].Running -and -not $list[2].Running)
Check 'приложение из Microsoft Store: только файлы, которые есть' ($list[2].Paths.Count -eq 1 -and $list[2].Paths[0] -like '*\app\store.exe')
$script:GuardNewest = 1; $script:running = @()
Check 'много старых версий: берётся самая новая' (@(Get-GuardPrograms)[1].Paths.Count -eq 1); $script:GuardNewest = 5
Check 'новая версия приложения из Store видна как незакрытая' (@(Get-GuardFresh @("$work\Test.Store_2.4.0_x64\app\store.exe") @($list[2].Paths)).Count -eq 1)
Check 'адреса: сайты отдельно от домашней сети' (-not @('1.1.1.1', '172.32.0.1', '100.128.0.1', '2606:4700::1111' | Where-Object { -not (Test-GuardPublicAddress $_) }) -and -not @('192.168.1.1', '10.0.0.1', '172.20.0.1', '100.64.0.1', '127.0.0.1', '169.254.1.1', '224.0.0.1', 'fe80::1', 'fd00::1', '::1' | Where-Object { Test-GuardPublicAddress $_ }))
$two = @([pscustomobject]@{ Paths = @('C-one', 'C-two') }, [pscustomobject]@{ Paths = @('D-one') })
Check 'вторая копия закрытой программы видна как открытая, чужие программы — нет' ((Get-GuardOpenFiles @('C-one') $two) -join ',' -eq 'C-two' -and -not @(Get-GuardOpenFiles @('C-one', 'C-two') $two).Count)
$me = (Get-Process -Id $PID).Path
$script:links = @([pscustomobject]@{ LocalAddress = '192.0.2.10'; RemoteAddress = '192.168.1.1'; OwningProcess = $PID }, [pscustomobject]@{ LocalAddress = '10.9.0.2'; RemoteAddress = '1.1.1.1'; OwningProcess = $PID })
Check 'домашняя сеть и соединения через VPN не считаются выходом мимо' (@(Get-GuardPastVpn (Get-GuardNetwork)).Count -eq 0)
$script:links += [pscustomobject]@{ LocalAddress = '192.0.2.10'; RemoteAddress = '1.1.1.1'; OwningProcess = $PID }
Check 'соединение мимо VPN найдено и помечено в списке' (@(Get-GuardPastVpn (Get-GuardNetwork)) -contains $me -and (Get-GuardMarks ([pscustomobject]@{ Kind = 'ИИ'; Main = $false; Percent = 0; Running = $false; Paths = @($me) }) @($me)) -contains 'сейчас выходит мимо VPN')

# ---------- проверка VPN ----------
. (Join-Path $root 'vpn-check.ps1')
$script:asked = 0; $script:answers = 99
Check 'прокси: берётся только свой компьютер' ((Get-GuardLocalProxy 'http=proxy.example:80;socks=127.0.0.1:1080') -eq ('socks5h' + '://127.0.0.1:1080') -and (Get-GuardLocalProxy '127.0.0.1:8080') -eq '127.0.0.1:8080' -and (Get-GuardLocalProxy 'http=127.0.0.1:81;https=127.0.0.1:81') -eq '127.0.0.1:81' -and -not (Get-GuardLocalProxy 'proxy.example:80'))
Reset-Pc; $net = Get-GuardNetwork
$inside = Test-GuardIPv6Past $net; $script:route['2606:4700::1111'] = 5; $past6 = Test-GuardIPv6Past $net; $script:route['2606:4700::1111'] = 0
Check 'IPv6 мимо VPN найден; через VPN или без IPv6 — не ошибка' (-not $inside -and $past6 -and -not (Test-GuardIPv6Past $net))
function Resolve-DnsName { [CmdletBinding()]param($Name, $Type, [switch]$DnsOnly, [switch]$QuickTimeout)
    $script:asked++; if ($script:asked -le $script:answers) { Write-Error 'нет имени' -ErrorId 'DNS_ERROR_RCODE_NAME_ERROR' } else { Write-Error 'молчит' -ErrorId 'ERROR_TIMEOUT' } }
$sites = @{ 'in.example' = '203.0.113.5'; 'past.example' = '203.0.113.6' }
$dns = ${function:Resolve-DnsName}
function Resolve-DnsName { [CmdletBinding()]param($Name, $Type, [switch]$DnsOnly) if ($sites[$Name]) { [pscustomobject]@{ IPAddress = $sites[$Name] } } }
$script:route['203.0.113.6'] = 5
Check 'сайт мимо VPN найден до обращения к нему; без адреса — не открываем' (-not (Get-GuardSiteWay 'in.example' $net).Past -and (Get-GuardSiteWay 'in.example' $net).Address -and (Get-GuardSiteWay 'past.example' $net).Past -and -not (Get-GuardSiteWay 'none.example' $net).Address)
${function:Resolve-DnsName} = $dns
$n = Test-GuardNames
Check 'имена: ответ «нет такого имени» — это ответ' ($n.Asked -eq 20 -and $n.Silent -eq 0)
$script:asked = 0; $script:answers = 6; $n = Test-GuardNames
Check 'имена: после шести ответов тишина — сбой найден' ($n.Silent -eq 3 -and $n.Asked -eq 9)

# ---------- страховка ----------
Reset-Pc; Register-GuardUndo 'abc12345'
$cmd = "$($script:task.Actions[0].Arguments)"
Check 'страховка: только правила этого включения, без внешних файлов, время и перезагрузка' ($cmd -match "-like 'AiRulesKitVpnGuard-abc12345-\*'" -and $cmd -notmatch '-File|EncodedCommand' -and @($script:task.Trigger).Count -eq 2)
$inner = $cmd.Substring($cmd.IndexOf('-Command "') + 10).TrimEnd('"'); $errs = $null
[void][Management.Automation.Language.Parser]::ParseInput($inner, [ref]$null, [ref]$errs)
Check 'страховка: команда разбирается без ошибок' (@($errs).Count -eq 0)
# Команду задачи запускаем на выдуманных командах: сначала брандмауэр два раза не отвечает.
$mine = [pscustomobject]@{ Name = 'AiRulesKitVpnGuard-abc12345-0' }; $other = [pscustomobject]@{ Name = 'AiRulesKitVpnGuard-ffff0000-0' }
function Undo-Trial([int]$Broken) { $script:tries = 0; $script:broken = $Broken; $script:slept = 0; [void]$script:rules.Add($mine); [void]$script:rules.Add($other)
    & { function Get-NetFirewallRule { param($ErrorAction) $script:tries++; if ($script:tries -le $script:broken) { throw 'служба не отвечает' }; @($script:rules) }
        function Start-Sleep { param($Seconds) $script:slept++ }
        & ([scriptblock]::Create($inner)) } }
Undo-Trial 2
Check 'страховка: служба ответила с третьего раза — свои правила сняты, чужие нет' ($script:tries -eq 3 -and -not $script:rules.Contains($mine) -and $script:rules.Contains($other) -and -not $script:task)
Reset-Pc; Register-GuardUndo 'dddd4444'; Undo-Trial 0
Check 'страховка прошлого включения не снимает задачу нового' (-not $script:rules.Contains($mine) -and [bool]$script:task)
Reset-Pc; Register-GuardUndo 'abc12345'; Undo-Trial 99
Check 'страховка: снять не вышло — задача остаётся до следующего запуска' ($script:slept -eq 10 -and $script:rules.Contains($mine) -and [bool]$script:task)
$owner = (Get-Item -LiteralPath $work).GetAccessControl('Owner').GetOwner([Security.Principal.SecurityIdentifier]).Value
Check 'папку не администратора модуль не берёт' ($owner -in 'S-1-5-18', 'S-1-5-32-544' -or (Fails { & $realInit $work } 'не администратор'))

# ---------- браузеры ----------
Check 'строка запуска: кавычки, ключи, без кавычек' ((Get-GuardCommandPath '"%ProgramFiles%\A b\x.exe" --single -- "%1"') -eq "$env:ProgramFiles\A b\x.exe" -and (Get-GuardCommandPath '%ProgramFiles%\A b\y.exe') -eq "$env:ProgramFiles\A b\y.exe" -and -not (Get-GuardCommandPath 'нет'))
$short = "$((New-Object -ComObject Scripting.FileSystemObject).GetFile($app2).ShortPath)"  # на диске без коротких имён совпадает с полным
Check 'короткое имя папки раскрывается в полное' ((Get-GuardCommandPath "`"$short`" -- %1") -eq $app2)
Check 'короткое имя раскрывается и в пути со звёздочкой' ((Get-GuardLongPath "$(Split-Path -Parent $short)\app-*\x.exe") -eq "$work\app-*\x.exe")
Check 'счётчик Windows читается' ((ConvertFrom-Rot13 'Puebzr') -eq 'Chrome')
# ---------- zapret и похожие программы ----------
. (Join-Path $root 'bypass-common.ps1')
# Проверка VPN выше подключила настоящие функции заново: возвращаем выдуманную папку.
function Get-GuardDataDir { $work }
function Initialize-GuardDataDir { $work }
if (-not (Get-BypassFile).StartsWith($work)) { Write-Output 'FAIL  папка настоящая, тест остановлен'; exit 1 }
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
function Get-CimInstance { param($ClassName, $ErrorAction) if ($script:cimFails) { throw 'нет доступа' }; if ($ClassName -ne 'Win32_Service') { return $script:procs }
    # Как настоящая Windows: у длинной строки запуска путь пустой, вид запуска неизвестен.
    $script:svc | ForEach-Object { $long = $_.PathName.Length -gt 200; [pscustomobject]@{ Name = $_.Name; State = $_.State; ProcessId = $_.ProcessId; PathName = $(if ($long) { '' } else { $_.PathName }); StartMode = $(if ($long) { 'Unknown' } else { $_.StartMode }) } } }
function One($name) { $script:svc | Where-Object { $_.Name -eq $name } }
function Set-Service { param($Name, $StartupType, $ErrorAction) [void]$script:did.Add("start=$StartupType $Name"); (One $Name).StartMode = "$StartupType" -replace 'Automatic', 'Auto' }
function Set-BypassDelayed($Name) { [void]$script:did.Add("delayed $Name"); (One $Name).DelayedAutoStart = $true }
function Stop-Service { param($Name, $ErrorAction) if ($script:stopFails) { throw 'не останавливается' }; [void]$script:did.Add("stop $Name"); (One $Name).State = 'Stopped' }
function Start-Service { param($Name, $ErrorAction) if ($script:startFails -or (One $Name).StartMode -eq 'Disabled') { throw 'не запускается' }; [void]$script:did.Add("run $Name"); (One $Name).State = 'Running' }
$realPath = ${function:Get-BypassPath}
function Get-BypassPath($Name) { $s = One $Name; [pscustomobject]@{ Path = $s.PathName; Kind = 'ExpandString'; Start = $s.StartMode; Delayed = $s.DelayedAutoStart } }
function Set-BypassPath($Name, $Path, $Kind) { [void]$script:did.Add("path $Name"); (One $Name).PathName = $Path }
function Start-Sleep { param($Milliseconds, $Seconds) }

$own = & $realPath 'Schedule'
Check 'настройки службы читаются из реестра без прав администратора' ($own.Path -match 'svchost' -and $own.Start -eq 'Auto' -and $own.Kind -eq 'ExpandString')
Check 'выдуманная строка zapret длинная, как настоящая' ($winws.Length -gt 200)
Reset-Bypass
$b = Get-GuardBypass
Check 'zapret: нет его — «none», спрашивать не о чем; драйвер WinDivert сам по себе не помеха' ($b.State -eq 'none' -and -not $b.Ask)
Reset-Bypass (Svc 'zapret' $winws) (Proc 'winws.exe' 700)
$b = Get-GuardBypass
Check 'zapret: служба найдена один раз, правило голоса видно' ($b.State -eq 'running' -and $b.Ask -and $b.Items.Count -eq 1 -and $b.Items[0].Title -eq 'zapret' -and $b.Items[0].Voice)
Reset-Bypass (Svc 'my-helper' '"%ProgramFiles%\X\goodbyedpi.exe" -9') $null
Check 'GoodbyeDPI под чужим именем службы найден; о его правиле голоса не говорим' ((Get-GuardBypass).Items[0].Title -eq 'GoodbyeDPI' -and -not (Get-GuardBypass).Items[0].Voice)
Reset-Bypass (Svc 'zapret' '%ProgramFiles%\X\nssm.exe') @((Proc 'nssm.exe' 700), (Proc 'cmd.exe' 701 700), (Proc 'winws.exe' 702 701))
Check 'zapret: программа, которую запустила служба, — не «запущена вручную»' ((Get-GuardBypass).Items.Count -eq 1)
Reset-Bypass $null (Proc 'winws.exe' 900 10)
$b = Get-GuardBypass
Check 'zapret: запущен из окна, а не службой' ($b.State -eq 'running' -and $b.Items[0].Kind -eq 'window')
Reset-Bypass (Svc 'zapret' $winws 'Stopped' 'Manual')
$b = Get-GuardBypass
Check 'zapret: стоит, но выключен — не спрашиваем' ($b.State -eq 'stopped' -and -not $b.Ask)
Reset-Bypass (Svc 'zapret' $winws 'Stopped' 'Auto')
Check 'zapret: выключен, но вернётся с Windows — спрашиваем' ((Get-GuardBypass).Ask)
$script:cimFails = $true
$b = Get-GuardBypass
Check 'zapret: нет доступа — «unknown», а не «не нашёл»' ($b.State -eq 'unknown' -and -not $b.Ask -and (Get-BypassText $b) -match 'Не смог')
$script:cimFails = $false; $script:procs = @()
Check 'zapret: пустой список программ — тоже «unknown»' ((Get-GuardBypass).State -eq 'unknown')

$cut = Remove-BypassVoiceRule $winws
Check 'правило голоса: убран только fake из него, остальное слово в слово' ($cut -ceq $winws.Replace(' --filter-l7 discord,stun --dpi-desync fake', ' --filter-l7 discord,stun') -and -not (Test-BypassVoiceRule $cut))
Check 'правило голоса: запись через «=»' ((Remove-BypassVoiceRule 'winws.exe --filter-udp=50000-50100 --filter-l7=stun --dpi-desync=fake --new --filter-tcp=443 --dpi-desync=fake') -ceq 'winws.exe --filter-udp=50000-50100 --filter-l7=stun --new --filter-tcp=443 --dpi-desync=fake')
Check 'правило голоса: чужие порты и общее правило игр не трогаем' (-not (Test-BypassVoiceRule 'winws.exe --filter-udp 443 --filter-l7 stun --dpi-desync fake --new --filter-udp 1024-65535 --dpi-desync fake'))

Reset-Bypass (Svc 'zapret' $winws) (Proc 'winws.exe' 700)
[void](Disable-GuardBypass @())
Check 'zapret: согласия на службу нет — ничего не изменено, копии нет' ($script:did.Count -eq 0 -and @(Get-BypassSaved).Count -eq 0)
$r = Disable-GuardBypass @('zapret', 'Spooler')
$s = One 'zapret'
Check 'отключение: запуск вручную, остановлен; чужая служба цела' ($r -eq 1 -and $s.StartMode -eq 'Manual' -and $s.State -eq 'Stopped' -and ($script:did -join '|') -eq 'start=Manual zapret|stop zapret' -and (One 'Spooler').State -eq 'Running')
$script:did.Clear(); [void](Disable-GuardBypass @('zapret'))
Check 'отключение второй раз ничего не делает и не портит копию' ($script:did.Count -eq 0 -and @(Get-BypassSaved)[0].Start -eq 'Auto')
$r = Restore-GuardBypass
Check 'возврат: прежний запуск и снова работает' ($r -eq 1 -and $s.StartMode -eq 'Auto' -and $s.State -eq 'Running' -and $s.PathName -ceq $winws -and $script:did -notcontains 'path zapret')
$script:did.Clear()
Check 'возврат второй раз: возвращать нечего' ((Restore-GuardBypass) -eq 0 -and $script:did.Count -eq 0)
$s.StartMode = 'Manual'; [void](Disable-GuardBypass @('zapret')); [void](Restore-GuardBypass)
Check 'запуск был вручную — после возврата тоже вручную' ($s.StartMode -eq 'Manual' -and $s.State -eq 'Running')
Reset-Bypass (Svc 'zapret' $winws); (One 'zapret').DelayedAutoStart = $true; [void](Disable-GuardBypass @('zapret')); [void](Restore-GuardBypass)
Check 'отложенный запуск возвращается отложенным' ($script:did -contains 'delayed zapret')
Reset-Bypass (Svc 'zapret' $winws 'Running' 'Disabled'); [void](Disable-GuardBypass @('zapret'))
Check 'запрещённый запуск не ослаблен до ручного' ((One 'zapret').StartMode -eq 'Disabled' -and (One 'zapret').State -eq 'Stopped')
[void](Restore-GuardBypass)
Check 'служба с запретом запуска возвращается работающей и снова с запретом' ((One 'zapret').StartMode -eq 'Disabled' -and (One 'zapret').State -eq 'Running')
Reset-Bypass (Svc 'zapret' $winws); [void](Disable-GuardBypass @('zapret')); (One 'zapret').State = 'Running'; [void](Disable-GuardBypass @('zapret')); [void](Restore-GuardBypass)
Check 'отключили, запустили руками, отключили снова: прежний запуск не потерян' ((One 'zapret').StartMode -eq 'Auto' -and (One 'zapret').State -eq 'Running')
Reset-Bypass (Svc 'zapret' $winws); [void](Disable-GuardBypass @('zapret')); $init = ${function:Initialize-GuardDataDir}; function Initialize-GuardDataDir { throw 'создал не администратор' }; $script:did.Clear()
Check 'копию из чужой папки не берём: служба не тронута' ((Fails { Restore-GuardBypass } 'не администратор') -and (Fails { Disable-GuardBypass @('zapret') } 'не администратор') -and $script:did.Count -eq 0)
${function:Initialize-GuardDataDir} = $init
# Разговор в окне: те же функции из bypass.ps1, ответы и коды проверки выдуманы.
$tree = [Management.Automation.Language.Parser]::ParseFile((Join-Path $root 'bypass.ps1'), [ref]$null, [ref]$null)
foreach ($f in $tree.FindAll({ param($a) $a -is [Management.Automation.Language.FunctionDefinitionAst] }, $false)) { if ($f.Name -eq 'Confirm-BypassVpn') { . ([scriptblock]::Create($f.Extent.Text.Replace("& (Join-Path `$PSHOME 'powershell.exe') -NoProfile", 'FakeCheck -NoProfile').Replace('$PSScriptRoot', '$root'))) } }
function FakeCheck { $script:checks++; $global:LASTEXITCODE = $script:checkCode }
function Read-Host { param($Prompt) if ($Prompt -like 'Номер*') { $script:menu++; '2' } else { '' } }
function Invoke-BypassBack($What) { $script:back = $What }
function Talk($code, $before) { $script:checks = 0; $script:menu = 0; $script:back = ''; $script:checkCode = $code; Confirm-BypassVpn $before 6>$null; "$($script:checks) $($script:menu) $($script:back)".Trim() }
Check 'окно: VPN был выключен — не проверяем и вернуть не предлагаем' ((Talk 3 'none') -eq '0 0')
Check 'окно: VPN в порядке или сбой самой проверки — вернуть не предлагаем' ((Talk 0 'tunnel') -eq '1 0' -and (Talk 5 'tunnel') -eq '1 0' -and (Talk 1 'tunnel') -eq '1 0')
Check 'окно: VPN не включился или со сбоем — предлагаем вернуть' ((Talk 3 'tunnel') -eq '1 1 novoice' -and (Talk 4 'proxy') -eq '1 1 novoice')
Reset-Bypass (Svc 'zapret' $winws); $script:stopFails = $true
Check 'не остановился: ошибка и прежний запуск на месте' ((Fails { Disable-GuardBypass @('zapret') } 'не останавливается') -and (One 'zapret').StartMode -eq 'Auto')
Reset-Bypass (Svc 'zapret' $winws); $keep = ${function:Save-BypassSaved}; function Save-BypassSaved { throw 'копия не записалась' }
Check 'нет копии — ничего не изменено' ((Fails { Disable-GuardBypass @('zapret') } 'копия') -and $script:did.Count -eq 0)
${function:Save-BypassSaved} = $keep

Reset-Bypass (Svc 'zapret' $winws); [void](Disable-GuardBypass @('zapret'))
[void](Restore-GuardBypass -NoVoice); $s = One 'zapret'
Check 'без правила голоса: работает, правила голоса нет, запуск прежний' ($s.State -eq 'Running' -and $s.StartMode -eq 'Auto' -and $s.PathName -ceq $cut)
[void](Disable-GuardBypass @('zapret')); [void](Restore-GuardBypass)
Check 'после этого «вернуть» даёт самую первую настройку' ($s.PathName -ceq $winws -and $s.State -eq 'Running')
Reset-Bypass (Svc 'zapret' $winws); [void](Disable-GuardBypass @('zapret')); [void](Restore-GuardBypass -NoVoice); [void](Restore-GuardBypass)
Check 'вернуть можно и прямо из вида «без правила голоса»: служба перезапущена с прежней строкой' ((One 'zapret').PathName -ceq $winws -and (One 'zapret').State -eq 'Running' -and $script:did[-1] -eq 'run zapret' -and @($script:did -eq 'stop zapret').Count -eq 2)
Reset-Bypass (Svc 'zapret' $winws); [void](Disable-GuardBypass @('zapret')); $script:startFails = $true
Check 'без правила не запустился: строка запуска прежняя, служба выключена' ((Fails { Restore-GuardBypass -NoVoice } 'не запускается') -and (One 'zapret').PathName -ceq $winws -and (One 'zapret').StartMode -eq 'Manual')
$script:startFails = $false
Check 'после неудачи обычный возврат ещё доступен' ((Restore-GuardBypass) -eq 1 -and (One 'zapret').State -eq 'Running')
Reset-Bypass (Svc 'zapret' $winws); [void](Disable-GuardBypass @('zapret')); (One 'zapret').PathName = '"%ProgramFiles%\new\winws.exe" --filter-tcp=80'; [void](Restore-GuardBypass)
Check 'zapret переустановили: новую строку запуска не затираем' ((One 'zapret').PathName -match 'new\\winws')
Reset-Bypass (Svc 'zapret' $winws); [void](Disable-GuardBypass @('zapret')); $script:svc = @($script:svc | Where-Object { $_.Name -ne 'zapret' })
Check 'службы zapret уже нет: возврат говорит об этом, а не молчит' (Fails { Restore-GuardBypass } 'больше нет')

# ---------- голос ----------
function Get-GuardSiteWay($Name, $Net) { [pscustomobject]@{ Address = $script:voiceIp; Past = $script:voicePast } }
function Invoke-GuardStun($Address, $Port) { [void]$script:did.Add("udp $Port"); $Port -in $script:open }
function Voice($open, $past = $false, $ip = '203.0.113.9') { $script:did.Clear(); $script:open = $open; $script:voicePast = $past; $script:voiceIp = $ip; Test-GuardVoice ([pscustomobject]@{ Mode = 'tunnel' }) }
Check 'голос: оба порта ответили — в порядке' ((Voice @(3478, 19302)) -eq 'fine')
Check 'голос: молчит только порт голоса — помеха' ((Voice @(3478)) -eq 'broken')
Check 'голос: молчат оба — неизвестно' ((Voice @()) -eq 'unknown')
Check 'голос: дорога мимо VPN или нет адреса — ни одного запроса' ((Voice @(3478, 19302) $true) -eq 'unknown' -and $script:did.Count -eq 0 -and (Voice @(3478, 19302) $false '') -eq 'unknown' -and $script:did.Count -eq 0)

Write-Output "PASS $($script:pass), FAIL $($script:fail)"
exit [int]($script:fail -gt 0)
