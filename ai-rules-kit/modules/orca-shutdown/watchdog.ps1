#Requires -Version 5.1
<#
.SYNOPSIS
  Сторож «Выключение Claude Orca».
  1) Orca: окно закрыто дольше GraceSec → закрыть фоновую службу Orca (daemon-entry.js) и агентов.
  2) Приложения (Claude, ChatGPT/Codex, Antigravity): у приложения нет ни одного видимого окна
     дольше GraceSec (крестик нажат, а оно ушло в фон или в значок у часов) → закрыть приложение полностью.

.DESCRIPTION
  Приёмы из практики (Microsoft Job Objects, разборы «осиротевших» процессов):
  - Отсрочка (GraceSec): перезапуск или обновление не считается закрытием.
  - Учёт потомков, пока окно открыто: так ловятся «сироты», чей родитель уже умер.
  - Защита от повторного номера процесса (PID): проверяем время запуска перед каждым закрытием.
  - Белый список: закрываются только процессы самого приложения (по пути к файлу), агенты и их служебные программы.
    Браузер, редакторы и другие программы вне списка сторож не трогает, только пишет в журнал.
  - Свои фоновые задачи (боты, VPN, резервное копирование) добавьте в protect.txt рядом со скриптом:
    одно регулярное выражение на строку, строки с # — комментарии.
  - Процессы Orca и её агентов не считаются частью других приложений (Orca может запускать codex.exe и т.п.).
  - Сначала закрывается главный процесс, через SettleSec — остатки.
  - Перед закрытием в журнал пишутся сетевые соединения.
  - Один экземпляр (именованный мьютекс), без прав администратора, без выхода в интернет.

.PARAMETER Apps
  Список «Название=регулярное выражение пути к exe». Через -File — одной строкой, элементы через «;».

.PARAMETER DryRun
  Только писать в журнал, что было бы закрыто. Ничего не закрывать.
#>
[CmdletBinding(PositionalBinding = $false)]
param(
    [int]$IntervalSec = 5,
    [int]$GraceSec = 45,
    [int]$TrackEverySec = 15,
    [int]$SettleSec = 5,
    [switch]$DryRun,
    [int]$MaxRunSec = 0,             # 0 = без ограничения (для тестов)
    [switch]$ExitAfterCleanup,        # для тестов
    [switch]$LoadOnly,                # для тестов
    [string]$OrcaImage = 'Orca.exe',
    [string[]]$OrcaExtraImages = @('orca-sidecar.exe'),
    [string]$OrcaNameRegex = '^orca-(runtime|terminal-host)[\w-]*\.exe$',   # с Orca 1.4.321 служба — orca-runtime-<код>.exe
    [string]$OrcaPathRegex = '\\orca[^\\]*\\',   # и лежит в папке Orca: чужая программа с похожим именем не подходит
    [string]$DaemonRegex = 'daemon-entry(\.js)?(\s|"|$)',
    [string]$HelperRegex = '--type=|\.js(\s|"|$)',
    [string[]]$Apps = @(
        'Claude (приложение)=\\WindowsApps\\Claude_',
        'ChatGPT и Codex (приложение)=\\WindowsApps\\OpenAI\.Codex',
        'Antigravity=\\Programs\\antigravity\\'
    ),
    [switch]$NoApps,
    [string[]]$AgentImages = @(
        'claude.exe', 'codex.exe', 'codex-command-runner.exe', 'gemini.exe', 'agy.exe',
        'node.exe', 'bun.exe', 'deno.exe', 'uv.exe', 'uvx.exe', 'python.exe', 'pythonw.exe', 'py.exe',
        'powershell.exe', 'pwsh.exe', 'cmd.exe', 'conhost.exe', 'OpenConsole.exe',
        'bash.exe', 'sh.exe', 'git.exe', 'rg.exe'
    ),
    # Командные строки, которые нельзя закрывать никогда (мосты браузера и песочница Codex).
    # Свои задачи — в protect.txt; папка самого сторожа защищена всегда.
    [string[]]$ProtectRegex = @(
        'extension-host\.exe', 'chrome-native-host\.exe', 'codex-windows-sandbox'
    ),
    [string]$TunnelAlias = '',   # имя сетевой карты туннеля VPN (если есть) — для подписи соединений в журнале
    [string]$LogPath = '',
    [string]$MutexName = 'Local\ClaudeOrcaShutdownWatchdog'
)
$ErrorActionPreference = 'Continue'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $LogPath) { $LogPath = Join-Path $here 'watchdog.log' }
. (Join-Path $here 'winvis.ps1')
# При запуске через -File список приходит одной строкой — делим.
$AgentImages     = @($AgentImages     | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
$OrcaExtraImages = @($OrcaExtraImages | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
# Своя защита: папка сторожа + строки из protect.txt (одно регулярное выражение на строку).
if (-not $PSBoundParameters.ContainsKey('ProtectRegex')) { $ProtectRegex += [regex]::Escape($here) }
$protectFile = Join-Path $here 'protect.txt'
if (-not $LoadOnly -and (Test-Path -LiteralPath $protectFile)) {
    foreach ($line in (Get-Content -LiteralPath $protectFile -Encoding UTF8)) {
        $rx = $line.Trim()
        if (-not $rx -or $rx.StartsWith('#')) { continue }
        try { [void][regex]::new($rx); $ProtectRegex += $rx } catch { }   # неверное выражение пропускаем
    }
}
$AppList = @()
if (-not $NoApps) {
    foreach ($a in @($Apps | ForEach-Object { $_ -split ';' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })) {
        $i = $a.IndexOf('=')
        if ($i -gt 0) { $AppList += [pscustomobject]@{ Name = $a.Substring(0, $i); Regex = $a.Substring($i + 1) } }
    }
}

# ---------- журнал ----------
function Write-Log([string]$Text) {
    try {
        if ((Test-Path -LiteralPath $LogPath) -and (Get-Item -LiteralPath $LogPath).Length -gt 1MB) {
            Move-Item -LiteralPath $LogPath -Destination ($LogPath + '.1') -Force
        }
        "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')  $Text" | Out-File -LiteralPath $LogPath -Append -Encoding utf8
    } catch { }
}

# ---------- снимок процессов ----------
function Get-ProcSnapshot {
    @(Get-CimInstance -ClassName Win32_Process -Property ProcessId, ParentProcessId, Name, CreationDate, CommandLine, ExecutablePath -ErrorAction SilentlyContinue | ForEach-Object {
        [pscustomobject]@{
            Id      = [int]$_.ProcessId
            Parent  = [int]$_.ParentProcessId
            Name    = [string]$_.Name
            Created = $_.CreationDate
            Cmd     = [string]$_.CommandLine
            Path    = [string]$_.ExecutablePath
        }
    })
}

function Get-Key($P) { "{0}|{1}" -f $P.Id, $(if ($P.Created) { $P.Created.Ticks } else { 0 }) }

function Test-Protected($P) {
    foreach ($rx in $ProtectRegex) { if ($P.Cmd -and $P.Cmd -match $rx) { return $true } }
    return $false
}

function Test-OrcaName($P) {
    ($P.Name -ieq $OrcaImage) -or ($OrcaExtraImages -contains $P.Name) -or ($OrcaNameRegex -and $P.Name -match $OrcaNameRegex -and $P.Path -match $OrcaPathRegex)
}

# Член белого списка: процесс приложения (ключ в $Members) или известное имя. Защищённые — никогда.
function Test-Allowed($P, $Members = $null) {
    if (Test-Protected $P) { return $false }
    if ($Members -and $Members.ContainsKey((Get-Key $P))) { return $true }
    if (Test-OrcaName $P) { return $true }
    foreach ($n in $AgentImages) { if ($P.Name -ieq $n) { return $true } }
    return $false
}

# Потомки корней. Ребёнок засчитывается, только если запущен не раньше родителя (защита от повторного PID).
# Защищённый процесс попадает в список (чтобы записать его как «оставлен»), но его потомков не берём.
function Get-Descendants($Procs, $Roots) {
    $byParent = @{}
    foreach ($p in $Procs) {
        if (-not $byParent.ContainsKey($p.Parent)) { $byParent[$p.Parent] = New-Object System.Collections.ArrayList }
        [void]$byParent[$p.Parent].Add($p)
    }
    $result = New-Object System.Collections.ArrayList
    $seen = @{}
    $queue = New-Object System.Collections.Queue
    foreach ($r in $Roots) { $queue.Enqueue($r); $seen[$r.Id] = $true }
    while ($queue.Count -gt 0) {
        $cur = $queue.Dequeue()
        if (-not $byParent.ContainsKey($cur.Id)) { continue }
        foreach ($c in $byParent[$cur.Id]) {
            if ($seen.ContainsKey($c.Id)) { continue }
            if ($c.Created -and $cur.Created -and $c.Created -lt $cur.Created) { continue }
            $seen[$c.Id] = $true
            [void]$result.Add($c)
            if (-not (Test-Protected $c)) { $queue.Enqueue($c) }
        }
    }
    # Без запятой-обёртки: вызывающие пишут @(Get-Descendants ...) или foreach — так нет вложенного массива.
    $result.ToArray()
}

# ---------- Orca ----------
function Get-OrcaState($Procs) {
    $orca = @($Procs | Where-Object { $_.Name -ieq $OrcaImage })
    $daemons = @($Procs | Where-Object { (Test-OrcaName $_) -and $_.Cmd -match $DaemonRegex })
    $main = @($orca | Where-Object { $_.Cmd -notmatch $DaemonRegex -and $_.Cmd -notmatch $HelperRegex })
    [pscustomobject]@{ Main = $main; Daemons = $daemons }
}

function Get-OrcaAll($Procs) {
    @($Procs | Where-Object { Test-OrcaName $_ })
}

# Ключи всех процессов Orca и её потомков — их не считаем частью других приложений.
function Get-OrcaTreeKeys($Procs, $Extra = $null) {
    $keys = @{}
    if ($Extra) { foreach ($k in $Extra.Keys) { $keys[$k] = $true } }   # учтённые «сироты» Orca
    $all = Get-OrcaAll $Procs
    foreach ($p in $all) { $keys[(Get-Key $p)] = $true }
    foreach ($p in (Get-Descendants $Procs $all)) { $keys[(Get-Key $p)] = $true }
    $keys
}

# ---------- приложения ----------
function Test-AppPath($P, $App) { [bool]($P.Path -and $P.Path -match $App.Regex) }

# Главные процессы приложения: путь приложения, без --type=, не из дерева Orca,
# и родитель — не процесс того же приложения (иначе это помощник, а не главный).
# Защищённые тоже считаются главными: их окна учитываются, но закрывать их нельзя.
function Get-AppMains($Procs, $App, $OrcaKeys) {
    $byId = @{}
    foreach ($p in $Procs) { $byId[$p.Id] = $p }
    @($Procs | Where-Object {
        if (-not (Test-AppPath $_ $App)) { return $false }
        if ($_.Cmd -match '--type=') { return $false }
        if ($OrcaKeys.ContainsKey((Get-Key $_))) { return $false }
        $par = $byId[$_.Parent]
        -not ($par -and (Test-AppPath $par $App) -and (-not $par.Created -or -not $_.Created -or $par.Created -le $_.Created))
    })
}

# Дерево главного процесса (он сам + потомки), без процессов Orca.
function Get-AppTree($Procs, $Main, $OrcaKeys) {
    @(@($Main) + @(Get-Descendants $Procs @($Main)) | Where-Object { -not $OrcaKeys.ContainsKey((Get-Key $_)) })
}

# ---------- сеть и закрытие ----------
# Подпись соединения: через прокси (127.0.0.1), через туннель VPN (локальный адрес туннеля) или мимо VPN.
# Если VPN не указан (-TunnelAlias пуст и адресов туннеля нет) — без подписей про VPN.
function Get-ConnLabel([string]$Remote, [string]$Local, $TunAddrs) {
    if (-not $TunnelAlias -and @($TunAddrs).Count -eq 0) {
        if ($Remote -match '^(127\.|::1$)') { return 'локально' }
        return 'напрямую (VPN не указан)'
    }
    if ($Remote -match '^(127\.|::1$)') { return 'через прокси VPN' }
    if ($TunAddrs -contains $Local) { return 'через туннель VPN' }
    return '❗ МИМО VPN'
}

function Get-NetNote($Ids) {
    $lines = @()
    try {
        $tun = if ($TunnelAlias) { @(Get-NetIPAddress -InterfaceAlias $TunnelAlias -ErrorAction SilentlyContinue | ForEach-Object { ($_.IPAddress -split '%')[0] }) } else { @() }
        $conns = @(Get-NetTCPConnection -ErrorAction SilentlyContinue | Where-Object { $Ids -contains [int]$_.OwningProcess -and $_.State -eq 'Established' })
        $groups = $conns | Group-Object { "PID $($_.OwningProcess) -> $($_.RemoteAddress):$($_.RemotePort) [$(Get-ConnLabel $_.RemoteAddress $_.LocalAddress $tun)]" }
        foreach ($g in $groups) { $lines += "    сеть: $($g.Name)$(if ($g.Count -gt 1) { " x$($g.Count)" })" }
    } catch { }
    if ($lines.Count -eq 0) { $lines = @('    сеть: активных соединений нет') }
    $lines
}
# Закрыть процесс, только если это тот же процесс (PID и время запуска совпадают).
function Stop-Exact($P) {
    $now = Get-CimInstance -ClassName Win32_Process -Filter "ProcessId=$($P.Id)" -ErrorAction SilentlyContinue
    if (-not $now) { return 'уже закрыт' }
    if ($P.Created -and $now.CreationDate -ne $P.Created) { return 'PID занят другим процессом — пропуск' }
    if ($DryRun) { return 'DryRun — не закрываю' }
    try { Stop-Process -Id $P.Id -Force -ErrorAction Stop; return 'закрыт' } catch { return "ошибка: $($_.Exception.Message)" }
}

# Общая процедура: журнал, сначала «главные» (FirstIds), пауза, свежий снимок, остальное.
function Invoke-Kill([string]$Label, $Cand, $FirstIds, $Members, $OrcaKeys) {
    $targets = @($Cand.Values | Where-Object { Test-Allowed $_ $Members })
    $skipped = @($Cand.Values | Where-Object { -not (Test-Allowed $_ $Members) })
    Write-Log ("{0} закрыто. Найдено: к закрытию {1}, оставляю {2}{3}" -f $Label, $targets.Count, $skipped.Count, $(if ($DryRun) { ' (DryRun)' } else { '' }))
    foreach ($l in (Get-NetNote @($targets | ForEach-Object { $_.Id }))) { Write-Log $l }
    foreach ($s in $skipped) { Write-Log "    оставлен: $($s.Name) PID $($s.Id) (не в белом списке или под защитой)" }

    $first = @($targets | Where-Object { $FirstIds -contains $_.Id })
    foreach ($t in $first) { Write-Log "    главный $($t.Name) PID $($t.Id): $(Stop-Exact $t)" }
    if ($first.Count -gt 0 -and -not $DryRun) { Start-Sleep -Seconds $SettleSec }

    $rest = @{}
    foreach ($t in @($targets | Where-Object { $FirstIds -notcontains $_.Id })) { $rest[(Get-Key $t)] = $t }
    if (-not $DryRun -and $rest.Count -gt 0) {
        # Свежий снимок: добавляем потомков целей, появившихся за время паузы.
        $fresh = Get-ProcSnapshot
        $freshByKey = @{}
        foreach ($p in $fresh) { $freshByKey[(Get-Key $p)] = $p }
        $liveRoots = @($rest.Keys | Where-Object { $freshByKey.ContainsKey($_) } | ForEach-Object { $freshByKey[$_] })
        foreach ($n in (Get-Descendants $fresh $liveRoots)) {
            $k = Get-Key $n
            if ($rest.ContainsKey($k) -or ($OrcaKeys -and $OrcaKeys.ContainsKey($k))) { continue }
            if (Test-Allowed $n $Members) { $rest[$k] = $n } else { Write-Log "    оставлен: $($n.Name) PID $($n.Id) (появился за паузу, не в белом списке)" }
        }
    }
    $closed = 0
    foreach ($t in $rest.Values) {
        $r = Stop-Exact $t
        if ($r -eq 'закрыт') { $closed++ }
        Write-Log "    $($t.Name) PID $($t.Id): $r"
    }
    Write-Log "Очистка завершена ($Label): закрыто $closed, главных: $($first.Count)"
}

function Invoke-Cleanup($Tracked) {
    $procs = Get-ProcSnapshot
    $state = Get-OrcaState $procs
    if ($state.Main.Count -gt 0) { Write-Log 'Orca снова открыта — очистку отменяю'; return 0 }
    $byKey = @{}
    foreach ($p in $procs) { $byKey[(Get-Key $p)] = $p }
    foreach ($k in @($Tracked.Keys)) { if (-not $byKey.ContainsKey($k)) { $Tracked.Remove($k) } }   # умершие — из учёта
    $orcaAll = @(Get-OrcaAll $procs)
    $cand = @{}
    foreach ($p in @($orcaAll) + @(Get-Descendants $procs $orcaAll)) { if ($p) { $cand[(Get-Key $p)] = $p } }
    foreach ($k in $Tracked.Keys) { $cand[$k] = $byKey[$k] }
    if ($cand.Count -eq 0) { return 0 }
    Invoke-Kill 'Orca' $cand @($state.Daemons | ForEach-Object { $_.Id }) $null $null
    return 1
}

# Закрыть приложение: дерево главного процесса MainKey (если жив) + учтённые «сироты».
function Invoke-AppCleanup($App, $MainKey, $Tracked) {
    $procs = Get-ProcSnapshot
    $orcaKeys = Get-OrcaTreeKeys $procs $orcaSt.Tracked
    $byKey = @{}
    foreach ($p in $procs) { $byKey[(Get-Key $p)] = $p }
    foreach ($k in @($Tracked.Keys)) { if (-not $byKey.ContainsKey($k)) { $Tracked.Remove($k) } }
    $cand = @{}
    $first = @()
    $main = if ($MainKey -and $byKey.ContainsKey($MainKey)) { $byKey[$MainKey] } else { $null }
    if ($main) {
        $tree = Get-AppTree $procs $main $orcaKeys
        if (@(Get-VisibleWindowPids @($tree | ForEach-Object { $_.Id })).Count -gt 0) {
            Write-Log "$($App.Name): окно снова открыто — очистку отменяю"; return 0
        }
        if (Test-Protected $main) { Write-Log "$($App.Name): главный процесс PID $($main.Id) под защитой — не закрываю"; return 0 }
        foreach ($p in $tree) { $cand[(Get-Key $p)] = $p }
        $first = @($main.Id)
    }
    # Процессы других живых главных процессов приложения (второе окно, самостоятельный CLI) не трогаем.
    $otherKeys = @{}
    foreach ($om in @(Get-AppMains $procs $App $orcaKeys)) {
        if ((Get-Key $om) -eq $MainKey) { continue }
        foreach ($p in @(Get-AppTree $procs $om $orcaKeys)) { $otherKeys[(Get-Key $p)] = $true }
    }
    foreach ($k in $Tracked.Keys) { if (-not $orcaKeys.ContainsKey($k) -and -not $otherKeys.ContainsKey($k)) { $cand[$k] = $byKey[$k] } }
    if ($cand.Count -eq 0) { return 0 }
    $vis = @(Get-VisibleWindowPids @($cand.Values | ForEach-Object { $_.Id }))
    if ($vis.Count -gt 0) { Write-Log "$($App.Name): у процессов есть видимое окно — очистку отменяю"; return 0 }
    $memberKeys = @{}
    foreach ($k in $cand.Keys) { if (Test-AppPath $cand[$k] $App) { $memberKeys[$k] = $true } }
    Invoke-Kill $App.Name $cand $first $memberKeys $orcaKeys
    return 1
}
# ---------- главный цикл ----------
if ($LoadOnly) { return }   # для тестов: только загрузить функции
$mutex = New-Object System.Threading.Mutex($false, $MutexName)
$owned = $false
try { $owned = $mutex.WaitOne(0) } catch [System.Threading.AbandonedMutexException] { $owned = $true }
if (-not $owned) { Write-Log 'Сторож уже запущен — второй экземпляр выходит'; exit 0 }

try {
    Write-Log ("Сторож запущен (PID $PID, отсрочка $GraceSec с, проверка каждые $IntervalSec с, приложения: {0}{1})" -f `
        $(if ($AppList.Count) { ($AppList | ForEach-Object { $_.Name }) -join ', ' } else { 'нет' }), $(if ($DryRun) { ', DryRun' } else { '' }))
    # Состояние: Orca + каждое приложение.
    $orcaSt = @{ Tracked = @{}; Closed = $null; LastTrack = [datetime]::MinValue }
    $appSt = @{}
    foreach ($a in $AppList) { $appSt[$a.Name] = @{ Tracked = @{}; Shown = @{}; Closed = @{}; OrphanSince = $null; LastTrack = [datetime]::MinValue } }
    $started = Get-Date
    $stop = $false

    while (-not $stop) {
        if ($MaxRunSec -gt 0 -and ((Get-Date) - $started).TotalSeconds -ge $MaxRunSec) { break }
        $procs = Get-ProcSnapshot
        $alive = @{}
        foreach ($p in $procs) { $alive[(Get-Key $p)] = $true }

        # --- Orca ---
        $state = Get-OrcaState $procs
        $st = $orcaSt
        if ($state.Main.Count -gt 0) {
            if ($st.Closed) { Write-Log 'Orca снова открыта — отсчёт сброшен' }
            $st.Closed = $null
            if (((Get-Date) - $st.LastTrack).TotalSeconds -ge $TrackEverySec) {
                # Накапливаем: «сирота» уже не потомок службы, но остаётся в учёте, пока жив.
                $next = @{}
                foreach ($k in $st.Tracked.Keys) { if ($alive.ContainsKey($k)) { $next[$k] = $true } }
                foreach ($d in (Get-Descendants $procs $state.Daemons)) { $next[(Get-Key $d)] = $true }
                $st.Tracked = $next; $st.LastTrack = Get-Date
            }
        } elseif ($state.Daemons.Count -gt 0 -or $st.Tracked.Count -gt 0 -or @(Get-OrcaAll $procs).Count -gt 0) {
            if (-not $st.Closed) {
                $st.Closed = Get-Date
                Write-Log "Окно Orca не найдено — жду $GraceSec с перед очисткой"
            } elseif (((Get-Date) - $st.Closed).TotalSeconds -ge $GraceSec) {
                $did = Invoke-Cleanup $st.Tracked     # сама убирает умерших из учёта
                if ($did) { $st.Tracked = @{} }       # учёт сбрасываем, только если очистка прошла
                $st.Closed = $null
                if ($did -and $ExitAfterCleanup) { $stop = $true }
            }
        } else { $st.Closed = $null }

        # --- приложения ---
        if ($AppList.Count -gt 0 -and -not $stop) {
            $orcaKeys = Get-OrcaTreeKeys $procs $orcaSt.Tracked
            foreach ($a in $AppList) {
                if ($stop) { break }
                $st = $appSt[$a.Name]
                $mains = Get-AppMains $procs $a $orcaKeys
                $aliveMain = @{}
                $doTrack = ((Get-Date) - $st.LastTrack).TotalSeconds -ge $TrackEverySec
                foreach ($m in $mains) {
                    $k = Get-Key $m
                    $aliveMain[$k] = $true
                    $tree = Get-AppTree $procs $m $orcaKeys
                    $vis = @(Get-VisibleWindowPids @($tree | ForEach-Object { $_.Id }))
                    if ($vis.Count -gt 0) {
                        if ($st.Closed.ContainsKey($k)) { Write-Log "$($a.Name): окно снова открыто — отсчёт сброшен"; $st.Closed.Remove($k) }
                        $st.Shown[$k] = $true
                        if ($doTrack -and -not (Test-Protected $m)) { foreach ($p in $tree) { $st.Tracked[(Get-Key $p)] = $true } }
                    } elseif ($st.Shown.ContainsKey($k)) {
                        # Окно показывалось, а теперь его нет — крестик нажат, приложение ушло в фон.
                        if (-not $st.Closed.ContainsKey($k)) {
                            $st.Closed[$k] = Get-Date
                            Write-Log "$($a.Name): окно закрыто, процесс PID $($m.Id) остался в фоне ($($tree.Count) процессов) — жду $GraceSec с"
                        } elseif (((Get-Date) - $st.Closed[$k]).TotalSeconds -ge $GraceSec) {
                            $did = Invoke-AppCleanup $a $k $st.Tracked
                            $st.Closed.Remove($k); $st.Shown.Remove($k)
                            if ($did) { $st.Tracked = @{} }
                            if ($did -and $ExitAfterCleanup) { $stop = $true; break }
                        }
                    }
                    # Окна ещё не было (запуск, значок у часов при автозапуске, программа без окна) — не трогаем.
                }
                if ($stop) { break }
                if ($doTrack) {
                    foreach ($k in @($st.Tracked.Keys)) { if (-not $alive.ContainsKey($k)) { $st.Tracked.Remove($k) } }
                    $st.LastTrack = Get-Date
                }
                foreach ($k in @($st.Shown.Keys)) { if (-not $aliveMain.ContainsKey($k)) { $st.Shown.Remove($k); $st.Closed.Remove($k) } }

                # «Сироты»: главного окна больше нет (приложение вышло само), а его процессы остались.
                $live = @($st.Tracked.Keys | Where-Object { $alive.ContainsKey($_) -and -not $orcaKeys.ContainsKey($_) })
                if ($st.Shown.Count -eq 0 -and $live.Count -gt 0) {
                    if (-not $st.OrphanSince) {
                        $st.OrphanSince = Get-Date
                        Write-Log "$($a.Name): приложение закрылось, остались процессы ($($live.Count)) — жду $GraceSec с"
                    } elseif (((Get-Date) - $st.OrphanSince).TotalSeconds -ge $GraceSec) {
                        $did = Invoke-AppCleanup $a $null $st.Tracked
                        $st.OrphanSince = $null
                        if ($did) { $st.Tracked = @{} }
                        if ($did -and $ExitAfterCleanup) { $stop = $true; break }
                    }
                } else {
                    $st.OrphanSince = $null
                    if ($st.Shown.Count -eq 0) { $st.Tracked = @{} }
                }
            }
        }
        if (-not $stop) { Start-Sleep -Seconds $IntervalSec }
    }
} finally {
    Write-Log 'Сторож остановлен'
    if ($owned) { try { $mutex.ReleaseMutex() } catch { } }
    $mutex.Dispose()
}
