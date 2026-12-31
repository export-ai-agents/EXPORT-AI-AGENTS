#Requires -Version 5.1
<#
.SYNOPSIS
  The watchdog of "Shutdown Claude Orca".
  1) Orca: the window has been closed longer than GraceSec → close the background service of Orca (daemon-entry.js) and the agents.
  2) Apps (Claude, ChatGPT/Codex, Antigravity): the app has had no visible window
     longer than GraceSec (the cross was pressed and it went to the background or to the icon near the clock) → close the app completely.

.DESCRIPTION
  Ways taken from practice (Microsoft Job Objects, studies of "orphaned" processes):
  - A delay (GraceSec): a restart or an update does not count as closing.
  - Descendants are recorded while the window is open: this catches "orphans" whose parent is dead already.
  - Protection from a reused process number (PID): the start time is checked before every closing.
  - A list of what is allowed: only processes of the app itself (by the path of the file), agents and their service programs are closed.
    The watchdog does not touch browsers, editors and other programs outside the list, it only writes them to the log.
  - Add your background tasks (bots, VPN, backups) to protect.txt beside the script:
    one regular expression per line, lines with # are comments.
  - Processes of Orca and its agents do not count as parts of other apps (Orca may start codex.exe and the like.).
  - First the main process is closed, after SettleSec the rest.
  - Network connections are written to the log before closing.
  - One copy (a named mutex), without administrator rights, without going to the internet.

.PARAMETER Apps
  The list "Name=regular expression of the path to the exe". With -File as one line, items separated by ";".

.PARAMETER DryRun
  Only write to the log what would be closed. Close nothing.
#>
[CmdletBinding(PositionalBinding = $false)]
param(
    [int]$IntervalSec = 5,
    [int]$GraceSec = 45,
    [int]$TrackEverySec = 15,
    [int]$SettleSec = 5,
    [switch]$DryRun,
    [int]$MaxRunSec = 0,             # 0 = no limit (for tests)
    [switch]$ExitAfterCleanup,        # for tests
    [switch]$LoadOnly,                # for tests
    [string]$OrcaImage = 'Orca.exe',
    [string[]]$OrcaExtraImages = @('orca-sidecar.exe'),
    [string]$OrcaNameRegex = '^orca-(runtime|terminal-host)[\w-]*\.exe$',   # since Orca 1.4.321 the service is orca-runtime-<code>.exe
    [string]$OrcaPathRegex = '\\orca[^\\]*\\',   # and lies in the folder of Orca: a program of others with a similar name does not match
    [string]$DaemonRegex = 'daemon-entry(\.js)?(\s|"|$)',
    [string]$HelperRegex = '--type=|\.js(\s|"|$)',
    [string[]]$Apps = @(
        'Claude (app)=\\WindowsApps\\Claude_',
        'ChatGPT and Codex (app)=\\WindowsApps\\OpenAI\.Codex',
        'Antigravity=\\Programs\\antigravity\\'
    ),
    [switch]$NoApps,
    [string[]]$AgentImages = @(
        'claude.exe', 'codex.exe', 'codex-command-runner.exe', 'gemini.exe', 'agy.exe',
        'node.exe', 'bun.exe', 'deno.exe', 'uv.exe', 'uvx.exe', 'python.exe', 'pythonw.exe', 'py.exe',
        'powershell.exe', 'pwsh.exe', 'cmd.exe', 'conhost.exe', 'OpenConsole.exe',
        'bash.exe', 'sh.exe', 'git.exe', 'rg.exe'
    ),
    # Command lines that must never be closed (browser bridges and the sandbox of Codex).
    # Tasks of the person go to protect.txt; the folder of the watchdog itself is always protected.
    [string[]]$ProtectRegex = @(
        'extension-host\.exe', 'chrome-native-host\.exe', 'codex-windows-sandbox'
    ),
    [string]$TunnelAlias = '',   # name of the network card of the VPN tunnel (if there is one), to label connections in the log
    [string]$LogPath = '',
    [string]$MutexName = 'Local\ClaudeOrcaShutdownWatchdog'
)
$ErrorActionPreference = 'Continue'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $LogPath) { $LogPath = Join-Path $here 'watchdog.log' }
. (Join-Path $here 'winvis.ps1')
# When started with -File the list comes as one line: it is split.
$AgentImages     = @($AgentImages     | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
$OrcaExtraImages = @($OrcaExtraImages | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
# Our own protection: the folder of the watchdog + the lines of protect.txt (one regular expression per line).
if (-not $PSBoundParameters.ContainsKey('ProtectRegex')) { $ProtectRegex += [regex]::Escape($here) }
$protectFile = Join-Path $here 'protect.txt'
if (-not $LoadOnly -and (Test-Path -LiteralPath $protectFile)) {
    foreach ($line in (Get-Content -LiteralPath $protectFile -Encoding UTF8)) {
        $rx = $line.Trim()
        if (-not $rx -or $rx.StartsWith('#')) { continue }
        try { [void][regex]::new($rx); $ProtectRegex += $rx } catch { }   # a wrong expression is skipped
    }
}
$AppList = @()
if (-not $NoApps) {
    foreach ($a in @($Apps | ForEach-Object { $_ -split ';' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })) {
        $i = $a.IndexOf('=')
        if ($i -gt 0) { $AppList += [pscustomobject]@{ Name = $a.Substring(0, $i); Regex = $a.Substring($i + 1) } }
    }
}

# ---------- the log ----------
function Write-Log([string]$Text) {
    try {
        if ((Test-Path -LiteralPath $LogPath) -and (Get-Item -LiteralPath $LogPath).Length -gt 1MB) {
            Move-Item -LiteralPath $LogPath -Destination ($LogPath + '.1') -Force
        }
        "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')  $Text" | Out-File -LiteralPath $LogPath -Append -Encoding utf8
    } catch { }
}

# ---------- a snapshot of the processes ----------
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

# Is it on the list of what is allowed: a process of the app (the key is in $Members) or a known name. Protected ones never.
function Test-Allowed($P, $Members = $null) {
    if (Test-Protected $P) { return $false }
    if ($Members -and $Members.ContainsKey((Get-Key $P))) { return $true }
    if (Test-OrcaName $P) { return $true }
    foreach ($n in $AgentImages) { if ($P.Name -ieq $n) { return $true } }
    return $false
}

# Descendants of the roots. A child counts only if it started not earlier than the parent (protection from a reused PID).
# A protected process gets into the list (to write it down as "left"), but its descendants are not taken.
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
    # Without the wrapping comma: callers write @(Get-Descendants ...) or foreach, so there is no nested array.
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

# Keys of all processes of Orca and its descendants: they do not count as parts of other apps.
function Get-OrcaTreeKeys($Procs, $Extra = $null) {
    $keys = @{}
    if ($Extra) { foreach ($k in $Extra.Keys) { $keys[$k] = $true } }   # recorded orphans of" Orca
    $all = Get-OrcaAll $Procs
    foreach ($p in $all) { $keys[(Get-Key $p)] = $true }
    foreach ($p in (Get-Descendants $Procs $all)) { $keys[(Get-Key $p)] = $true }
    $keys
}

# ---------- apps ----------
function Test-AppPath($P, $App) { [bool]($P.Path -and $P.Path -match $App.Regex) }

# The main processes of an app: the path of the app, without --type=, not from the tree of Orca,
# and the parent is not a process of the same app (otherwise it is a helper, not the main one).
# Protected ones count as main too: their windows are looked at, but they must not be closed.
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

# The tree of a main process (itself + descendants), without processes of Orca.
function Get-AppTree($Procs, $Main, $OrcaKeys) {
    @(@($Main) + @(Get-Descendants $Procs @($Main)) | Where-Object { -not $OrcaKeys.ContainsKey((Get-Key $_)) })
}

# ---------- network and closing ----------
# The label of a connection: through the proxy (127.0.0.1), through the VPN tunnel (the local address of the tunnel) or past the VPN.
# If no VPN is given (-TunnelAlias is empty and there are no tunnel addresses), no labels about the VPN.
function Get-ConnLabel([string]$Remote, [string]$Local, $TunAddrs) {
    if (-not $TunnelAlias -and @($TunAddrs).Count -eq 0) {
        if ($Remote -match '^(127\.|::1$)') { return 'local' }
        return 'direct (no VPN is given)'
    }
    if ($Remote -match '^(127\.|::1$)') { return 'through the proxy of the VPN' }
    if ($TunAddrs -contains $Local) { return 'through the tunnel of the VPN' }
    return '❗ PAST the VPN'
}

function Get-NetNote($Ids) {
    $lines = @()
    try {
        $tun = if ($TunnelAlias) { @(Get-NetIPAddress -InterfaceAlias $TunnelAlias -ErrorAction SilentlyContinue | ForEach-Object { ($_.IPAddress -split '%')[0] }) } else { @() }
        $conns = @(Get-NetTCPConnection -ErrorAction SilentlyContinue | Where-Object { $Ids -contains [int]$_.OwningProcess -and $_.State -eq 'Established' })
        $groups = $conns | Group-Object { "PID $($_.OwningProcess) -> $($_.RemoteAddress):$($_.RemotePort) [$(Get-ConnLabel $_.RemoteAddress $_.LocalAddress $tun)]" }
        foreach ($g in $groups) { $lines += "    network: $($g.Name)$(if ($g.Count -gt 1) { " x$($g.Count)" })" }
    } catch { }
    if ($lines.Count -eq 0) { $lines = @('    network: no active connections') }
    $lines
}
# Close a process only if it is the same process (the PID and the start time match).
function Stop-Exact($P) {
    $now = Get-CimInstance -ClassName Win32_Process -Filter "ProcessId=$($P.Id)" -ErrorAction SilentlyContinue
    if (-not $now) { return 'closed already' }
    if ($P.Created -and $now.CreationDate -ne $P.Created) { return 'PID is taken by another process, skipped' }
    if ($DryRun) { return 'DryRun — not closed' }
    try { Stop-Process -Id $P.Id -Force -ErrorAction Stop; return 'closed' } catch { return "error: $($_.Exception.Message)" }
}

# The common procedure: the log, first the "main" ones (FirstIds), a pause, a fresh snapshot, the rest.
function Invoke-Kill([string]$Label, $Cand, $FirstIds, $Members, $OrcaKeys) {
    $targets = @($Cand.Values | Where-Object { Test-Allowed $_ $Members })
    $skipped = @($Cand.Values | Where-Object { -not (Test-Allowed $_ $Members) })
    Write-Log ("{0} is closed. Found: to close {1}, to leave {2}{3}" -f $Label, $targets.Count, $skipped.Count, $(if ($DryRun) { ' (DryRun)' } else { '' }))
    foreach ($l in (Get-NetNote @($targets | ForEach-Object { $_.Id }))) { Write-Log $l }
    foreach ($s in $skipped) { Write-Log "    left: $($s.Name) PID $($s.Id) (not on the list or protected)" }

    $first = @($targets | Where-Object { $FirstIds -contains $_.Id })
    foreach ($t in $first) { Write-Log "    main $($t.Name) PID $($t.Id): $(Stop-Exact $t)" }
    if ($first.Count -gt 0 -and -not $DryRun) { Start-Sleep -Seconds $SettleSec }

    $rest = @{}
    foreach ($t in @($targets | Where-Object { $FirstIds -notcontains $_.Id })) { $rest[(Get-Key $t)] = $t }
    if (-not $DryRun -and $rest.Count -gt 0) {
        # A fresh snapshot: descendants of the targets that appeared during the pause are added.
        $fresh = Get-ProcSnapshot
        $freshByKey = @{}
        foreach ($p in $fresh) { $freshByKey[(Get-Key $p)] = $p }
        $liveRoots = @($rest.Keys | Where-Object { $freshByKey.ContainsKey($_) } | ForEach-Object { $freshByKey[$_] })
        foreach ($n in (Get-Descendants $fresh $liveRoots)) {
            $k = Get-Key $n
            if ($rest.ContainsKey($k) -or ($OrcaKeys -and $OrcaKeys.ContainsKey($k))) { continue }
            if (Test-Allowed $n $Members) { $rest[$k] = $n } else { Write-Log "    left: $($n.Name) PID $($n.Id) (appeared during the pause, not on the list)" }
        }
    }
    $closed = 0
    foreach ($t in $rest.Values) {
        $r = Stop-Exact $t
        if ($r -eq 'closed') { $closed++ }
        Write-Log "    $($t.Name) PID $($t.Id): $r"
    }
    Write-Log "Cleaning is finished ($Label): closed $closed, main ones: $($first.Count)"
}

function Invoke-Cleanup($Tracked) {
    $procs = Get-ProcSnapshot
    $state = Get-OrcaState $procs
    if ($state.Main.Count -gt 0) { Write-Log 'Orca is open again, the cleaning is cancelled'; return 0 }
    $byKey = @{}
    foreach ($p in $procs) { $byKey[(Get-Key $p)] = $p }
    foreach ($k in @($Tracked.Keys)) { if (-not $byKey.ContainsKey($k)) { $Tracked.Remove($k) } }   # the dead ones go out of the record
    $orcaAll = @(Get-OrcaAll $procs)
    $cand = @{}
    foreach ($p in @($orcaAll) + @(Get-Descendants $procs $orcaAll)) { if ($p) { $cand[(Get-Key $p)] = $p } }
    foreach ($k in $Tracked.Keys) { $cand[$k] = $byKey[$k] }
    if ($cand.Count -eq 0) { return 0 }
    Invoke-Kill 'Orca' $cand @($state.Daemons | ForEach-Object { $_.Id }) $null $null
    return 1
}

# Close an app: the tree of the main process MainKey (if it is alive) + the recorded "orphans".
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
            Write-Log "$($App.Name): the window is open again, the cleaning is cancelled"; return 0
        }
        if (Test-Protected $main) { Write-Log "$($App.Name): the main process PID $($main.Id) is protected, not closed"; return 0 }
        foreach ($p in $tree) { $cand[(Get-Key $p)] = $p }
        $first = @($main.Id)
    }
    # Processes of other living main processes of the app (a second window, a separate CLI) are not touched.
    $otherKeys = @{}
    foreach ($om in @(Get-AppMains $procs $App $orcaKeys)) {
        if ((Get-Key $om) -eq $MainKey) { continue }
        foreach ($p in @(Get-AppTree $procs $om $orcaKeys)) { $otherKeys[(Get-Key $p)] = $true }
    }
    foreach ($k in $Tracked.Keys) { if (-not $orcaKeys.ContainsKey($k) -and -not $otherKeys.ContainsKey($k)) { $cand[$k] = $byKey[$k] } }
    if ($cand.Count -eq 0) { return 0 }
    $vis = @(Get-VisibleWindowPids @($cand.Values | ForEach-Object { $_.Id }))
    if ($vis.Count -gt 0) { Write-Log "$($App.Name): the processes have a visible window, the cleaning is cancelled"; return 0 }
    $memberKeys = @{}
    foreach ($k in $cand.Keys) { if (Test-AppPath $cand[$k] $App) { $memberKeys[$k] = $true } }
    Invoke-Kill $App.Name $cand $first $memberKeys $orcaKeys
    return 1
}
# ---------- the main loop ----------
if ($LoadOnly) { return }   # for tests: only load the functions
$mutex = New-Object System.Threading.Mutex($false, $MutexName)
$owned = $false
try { $owned = $mutex.WaitOne(0) } catch [System.Threading.AbandonedMutexException] { $owned = $true }
if (-not $owned) { Write-Log 'The watchdog runs already, the second copy goes out'; exit 0 }

try {
    Write-Log ("The watchdog is started (PID $PID, delay $GraceSec s, a check every $IntervalSec s, apps: {0}{1})" -f `
        $(if ($AppList.Count) { ($AppList | ForEach-Object { $_.Name }) -join ', ' } else { 'none' }), $(if ($DryRun) { ', DryRun' } else { '' }))
    # The state: Orca + every app.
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
            if ($st.Closed) { Write-Log 'Orca is open again, the countdown is reset' }
            $st.Closed = $null
            if (((Get-Date) - $st.LastTrack).TotalSeconds -ge $TrackEverySec) {
                # Collected: an "orphan" is no longer a descendant of the service, but stays in the record while it is alive.
                $next = @{}
                foreach ($k in $st.Tracked.Keys) { if ($alive.ContainsKey($k)) { $next[$k] = $true } }
                foreach ($d in (Get-Descendants $procs $state.Daemons)) { $next[(Get-Key $d)] = $true }
                $st.Tracked = $next; $st.LastTrack = Get-Date
            }
        } elseif ($state.Daemons.Count -gt 0 -or $st.Tracked.Count -gt 0 -or @(Get-OrcaAll $procs).Count -gt 0) {
            if (-not $st.Closed) {
                $st.Closed = Get-Date
                Write-Log "No Orca window is found, waiting $GraceSec s before the cleaning"
            } elseif (((Get-Date) - $st.Closed).TotalSeconds -ge $GraceSec) {
                $did = Invoke-Cleanup $st.Tracked     # takes the dead ones out of the record itself
                if ($did) { $st.Tracked = @{} }       # the record is reset only if the cleaning took place
                $st.Closed = $null
                if ($did -and $ExitAfterCleanup) { $stop = $true }
            }
        } else { $st.Closed = $null }

        # --- apps ---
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
                        if ($st.Closed.ContainsKey($k)) { Write-Log "$($a.Name): the window is open again, the countdown is reset"; $st.Closed.Remove($k) }
                        $st.Shown[$k] = $true
                        if ($doTrack -and -not (Test-Protected $m)) { foreach ($p in $tree) { $st.Tracked[(Get-Key $p)] = $true } }
                    } elseif ($st.Shown.ContainsKey($k)) {
                        # The window was shown and now it is gone: the cross was pressed, the app went to the background.
                        if (-not $st.Closed.ContainsKey($k)) {
                            $st.Closed[$k] = Get-Date
                            Write-Log "$($a.Name): the window is closed, the process PID $($m.Id) stayed in the background ($($tree.Count) processes), waiting $GraceSec s"
                        } elseif (((Get-Date) - $st.Closed[$k]).TotalSeconds -ge $GraceSec) {
                            $did = Invoke-AppCleanup $a $k $st.Tracked
                            $st.Closed.Remove($k); $st.Shown.Remove($k)
                            if ($did) { $st.Tracked = @{} }
                            if ($did -and $ExitAfterCleanup) { $stop = $true; break }
                        }
                    }
                    # There was no window yet (starting, an icon near the clock at autostart, a program without a window): not touched.
                }
                if ($stop) { break }
                if ($doTrack) {
                    foreach ($k in @($st.Tracked.Keys)) { if (-not $alive.ContainsKey($k)) { $st.Tracked.Remove($k) } }
                    $st.LastTrack = Get-Date
                }
                foreach ($k in @($st.Shown.Keys)) { if (-not $aliveMain.ContainsKey($k)) { $st.Shown.Remove($k); $st.Closed.Remove($k) } }

                # "Orphans": the main window is gone (the app went out by itself), but its processes stayed.
                $live = @($st.Tracked.Keys | Where-Object { $alive.ContainsKey($_) -and -not $orcaKeys.ContainsKey($_) })
                if ($st.Shown.Count -eq 0 -and $live.Count -gt 0) {
                    if (-not $st.OrphanSince) {
                        $st.OrphanSince = Get-Date
                        Write-Log "$($a.Name): the app is closed, processes stayed ($($live.Count)), waiting $GraceSec s"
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
    Write-Log 'The watchdog is stopped'
    if ($owned) { try { $mutex.ReleaseMutex() } catch { } }
    $mutex.Dispose()
}
