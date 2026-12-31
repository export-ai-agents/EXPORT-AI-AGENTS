#Requires -Version 5.1
# Tests of the watchdog on fake processes. The real Orca and agents are not touched.
# The fakes: copies of cmd.exe (FakeOrca, FakeShell) and PING.EXE (AgentPing, Keeper) in tests\_tmp.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$wd   = Join-Path $root 'watchdog.ps1'
$tmp  = Join-Path $PSScriptRoot '_tmp'
$pass = 0; $fail = 0
function Check([string]$Name, [bool]$Ok) {
    if ($Ok) { $script:pass++; Write-Output "PASS  $Name" } else { $script:fail++; Write-Output "FAIL  $Name" }
}

# ---------- 1. Pure functions (invented data) ----------
. $wd -LoadOnly -AgentImages @('claude.exe', 'node.exe') -ProtectRegex @('MyBot')
$t0 = Get-Date '2026-12-20 10:00'
$procs = @(
    [pscustomobject]@{ Id = 10; Parent = 1;  Name = 'Orca.exe';   Created = $t0;              Cmd = '"\\pc\c\x\Orca.exe" ' },
    [pscustomobject]@{ Id = 11; Parent = 10; Name = 'Orca.exe';   Created = $t0.AddSeconds(1); Cmd = 'Orca.exe --type=gpu-process' },
    [pscustomobject]@{ Id = 12; Parent = 10; Name = 'Orca.exe';   Created = $t0.AddSeconds(1); Cmd = 'Orca.exe --max-old-space-size=256 \\pc\c\x\worker.js' },
    [pscustomobject]@{ Id = 20; Parent = 99; Name = 'Orca.exe';   Created = $t0;              Cmd = 'Orca.exe \\pc\c\x\daemon-entry.js --socket x' },
    [pscustomobject]@{ Id = 21; Parent = 20; Name = 'claude.exe'; Created = $t0.AddSeconds(5); Cmd = 'claude.exe --input-format stream-json' },
    [pscustomobject]@{ Id = 22; Parent = 21; Name = 'node.exe';   Created = $t0.AddSeconds(6); Cmd = 'node.exe mcp.js' },
    [pscustomobject]@{ Id = 23; Parent = 20; Name = 'node.exe';   Created = $t0.AddSeconds(-60); Cmd = 'node.exe old.js' },
    [pscustomobject]@{ Id = 24; Parent = 20; Name = 'chrome.exe'; Created = $t0.AddSeconds(7); Cmd = 'chrome.exe --profile CLAUDE' },
    [pscustomobject]@{ Id = 25; Parent = 20; Name = 'powershell.exe'; Created = $t0.AddSeconds(8); Cmd = 'powershell -File Start-MyBot.ps1' },
    [pscustomobject]@{ Id = 26; Parent = 25; Name = 'python.exe'; Created = $t0.AddSeconds(9); Cmd = 'python bot.py' }
)
$st = Get-OrcaState $procs
Check 'the main window = only PID 10 (without --type and .js)' (($st.Main | ForEach-Object Id) -join ',' -eq '10')
Check 'service = PID 20' (($st.Daemons | ForEach-Object Id) -join ',' -eq '20')
$d = Get-Descendants $procs $st.Daemons
$ids = @($d | ForEach-Object Id | Sort-Object)
$flat = @($st.Daemons) + @(Get-Descendants $procs $st.Daemons)
Check 'the list of descendants is flat (no nested array)' ((@($flat | Where-Object { $_ -is [array] }).Count -eq 0) -and $flat.Count -eq 5)
Check 'descendants: 21,22,24,25' (($ids -join ',') -eq '21,22,24,25')
Check 'a reused PID (23 is older than the parent) does not count as a descendant' (-not ($ids -contains 23))
Check 'chrome is not on the list' (-not (Test-Allowed ($procs | Where-Object Id -eq 24)))
Check 'a descendant of a protected process (python of the bot) is not touched' (-not ($ids -contains 26))
$new = @(
    [pscustomobject]@{ Id = 60; Parent = 99; Name = 'orca-runtime-0123456789abcdef.exe'; Created = $t0; Cmd = 'orca-runtime-0123456789abcdef.exe --orca-internal-child daemon-entry --socket x'; Path = '\\pc\c\Orca\daemon-host-profiles\1\orca-runtime-0123456789abcdef.exe' },
    [pscustomobject]@{ Id = 61; Parent = 60; Name = 'orca-terminal-host.exe'; Created = $t0.AddSeconds(1); Cmd = 'orca-terminal-host.exe --listen x'; Path = '\\pc\c\Orca\bin\orca-terminal-host.exe' }
)
$sn = Get-OrcaState $new
Check 'new Orca: the service orca-runtime-<code>.exe is recognized, there is no window' ((($sn.Daemons | ForEach-Object Id) -join ',') -eq '60' -and $sn.Main.Count -eq 0)
Check 'new Orca: the terminal service may be closed' (Test-Allowed $new[1])
Check 'a program of others with a similar name is not closed' (-not (Test-Allowed ([pscustomobject]@{ Id = 62; Parent = 1; Name = 'orca-runtime-x.exe'; Created = $t0; Cmd = 'x daemon-entry'; Path = '\\pc\c\Whales\orca-runtime-x.exe' })))
Check 'the background bot is protected' (-not (Test-Allowed ($procs | Where-Object Id -eq 25)))
Check 'claude is allowed' (Test-Allowed ($procs | Where-Object Id -eq 21))
$noMain = Get-OrcaState @([pscustomobject]@{ Id = 30; Parent = 1; Name = 'Orca.exe'; Created = $t0; Cmd = '' })
Check 'an empty command line counts as a window (a safe refusal)' ($noMain.Main.Count -eq 1)
# Apps: a process of an Orca agent with the path of the app does not count as a part of the app.
$p2 = $procs + @(
    [pscustomobject]@{ Id = 40; Parent = 21; Name = 'codex.exe';  Created = $t0.AddSeconds(10); Cmd = 'codex.exe'; Path = '\\pc\c\Program Files\WindowsApps\OpenAI.Codex_1\app\codex.exe' },
    [pscustomobject]@{ Id = 50; Parent = 1;  Name = 'ChatGPT.exe'; Created = $t0; Cmd = 'ChatGPT.exe'; Path = '\\pc\c\Program Files\WindowsApps\OpenAI.Codex_1\app\ChatGPT.exe' },
    [pscustomobject]@{ Id = 51; Parent = 50; Name = 'codex.exe';  Created = $t0.AddSeconds(3); Cmd = 'codex.exe app-server'; Path = '\\pc\c\Program Files\WindowsApps\OpenAI.Codex_1\app\codex.exe' },
    [pscustomobject]@{ Id = 52; Parent = 99; Name = 'extension-host.exe'; Created = $t0; Cmd = '\\pc\c\Program Files\WindowsApps\OpenAI.Codex_1\x\extension-host.exe'; Path = '\\pc\c\Program Files\WindowsApps\OpenAI.Codex_1\x\extension-host.exe' }
)
$ProtectRegex = @('MyBot', 'extension-host\.exe')
$okeys = Get-OrcaTreeKeys $p2
$appC = [pscustomobject]@{ Name = 'ChatGPT'; Regex = '\\WindowsApps\\OpenAI\.Codex' }
$mains = @(Get-AppMains $p2 $appC $okeys | ForEach-Object Id | Sort-Object)
Check 'app: the main ones = 50 and the bridge 52 (codex of an Orca agent and the helper 51 are not main)' (($mains -join ',') -eq '50,52')
$tree = @(Get-AppTree $p2 ($p2 | Where-Object Id -eq 50) $okeys | ForEach-Object Id | Sort-Object)
Check 'app: the tree of ChatGPT = 50,51' (($tree -join ',') -eq '50,51')
Check 'the bridge of Chrome is protected, not closed' (-not (Test-Allowed ($p2 | Where-Object Id -eq 52) @{}))

Check 'network: 127.0.0.1 = through the proxy' ((Get-ConnLabel '127.0.0.1' '127.0.0.1' @('172.16.0.1')) -eq 'through the proxy of the VPN')
Check 'network: the local address of the tunnel = through the tunnel' ((Get-ConnLabel '160.79.104.10' '172.16.0.1' @('172.16.0.1')) -eq 'through the tunnel of the VPN')
Check 'network: the Wi-Fi address = PAST the VPN' ((Get-ConnLabel '160.79.104.10' '192.168.1.5' @('172.16.0.1')) -eq '❗ PAST the VPN')

# ---------- 2. A live test on the fakes ----------
New-Item -ItemType Directory -Force -Path $tmp | Out-Null   # the fakes are overwritten, the logs are new for every run
$run = Get-Date -Format 'yyyyMMdd-HHmmss'
Copy-Item "$env:SystemRoot\System32\cmd.exe"  (Join-Path $tmp 'FakeOrca.exe') -Force
Copy-Item "$env:SystemRoot\System32\cmd.exe"  (Join-Path $tmp 'FakeShell.exe') -Force
Copy-Item "$env:SystemRoot\System32\PING.EXE" (Join-Path $tmp 'AgentPing.exe') -Force
Copy-Item "$env:SystemRoot\System32\PING.EXE" (Join-Path $tmp 'Keeper.exe') -Force
Set-Content -LiteralPath (Join-Path $tmp 'main.cmd')   -Encoding ASCII -Value '@"%~dp0Keeper.exe" -n 119 127.0.0.1 >nul'
Set-Content -LiteralPath (Join-Path $tmp 'daemon.cmd') -Encoding ASCII -Value @(
    '@start "" /b "%~dp0Keeper.exe" -n 120 127.0.0.1 >nul',
    '@start "" /b "%~dp0AgentPing.exe" -n 122 127.0.0.1 >nul',
    '@start "" /b "%~dp0FakeShell.exe" /d /c "%~dp0shell.cmd"',
    '@"%~dp0AgentPing.exe" -n 120 127.0.0.1 >nul'
)
Set-Content -LiteralPath (Join-Path $tmp 'shell.cmd')  -Encoding ASCII -Value @(
    '@start "" /b "%~dp0AgentPing.exe" -n 121 127.0.0.1 >nul',
    '@ping -n 5 127.0.0.1 >nul'
)
$fake = Join-Path $tmp 'FakeOrca.exe'

function Start-Fakes {
    $m = Start-Process -FilePath $fake -ArgumentList '/d', '/c', "`"$tmp\main.cmd`"" -WindowStyle Hidden -PassThru
    $dm = Start-Process -FilePath $fake -ArgumentList '/d', '/c', "`"$tmp\daemon.cmd`"", 'daemon-entry.js' -WindowStyle Hidden -PassThru
    Start-Sleep -Seconds 2
    @{ Main = $m; Daemon = $dm }
}
function Get-FakeAlive {
    @(Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith($tmp, 'OrdinalIgnoreCase') } |
        ForEach-Object { "$($_.Name)|$(($_.CommandLine -replace '.*-n (\d+).*', '$1'))" })
}
function Stop-AllFakes {
    Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith($tmp, 'OrdinalIgnoreCase') } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Start-Sleep -Seconds 1
}
function Start-Watchdog([string[]]$Extra, [string]$Log) {
    $a = @('-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', "`"$wd`"",
        '-OrcaImage', 'FakeOrca.exe', '-OrcaExtraImages', 'none.exe', '-OrcaNameRegex', '^none$',
        '-AgentImages', 'AgentPing.exe,FakeShell.exe',
        '-ProtectRegex', '122.127',
        '-GraceSec', '3', '-IntervalSec', '1', '-TrackEverySec', '1', '-SettleSec', '1',
        '-MutexName', 'Local\ClaudeOrcaWatchdogTest', '-LogPath', "`"$Log`"") + $Extra
    if ($Extra -notcontains '-Apps') { $a += '-NoApps' }   # the tests do not touch the real apps
    Start-Process -FilePath 'powershell.exe' -ArgumentList $a -WindowStyle Hidden -PassThru -RedirectStandardError ($Log + '.err')
}
$appExe = Join-Path $tmp 'app\FakeApp.exe'
$appArgs = @('-Apps', 'Fake=\\_tmp\\app\\FakeApp\.exe')   # Orca here is a fake one (FakeOrca.exe), it does not run at this moment
function Start-FakeApp([switch]$Minimized, [string]$Tag = '') {
    New-Item -ItemType Directory -Force -Path (Split-Path $appExe) | Out-Null
    Copy-Item "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" $appExe -Force -ErrorAction SilentlyContinue
    $a = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSScriptRoot\fakeapp.ps1`"")
    if ($Minimized) { $a += '-Minimized' }
    if ($Tag) { $a += @('-Tag', $Tag) }
    # Without a console window: through conhost --headless. The window of the form is the only visible window of the fake.
    Start-Process -FilePath "$env:SystemRoot\System32\conhost.exe" -ArgumentList (@('--headless', "`"$appExe`"") + $a) -WindowStyle Hidden
    Start-Sleep -Seconds 5
    Get-Process -Name FakeApp -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1
}
. (Join-Path $root 'winvis.ps1')

try {
    # 2a. Orca is open, nothing is closed
    $f = Start-Fakes
    $log = Join-Path $tmp "a-$run.log"
    $w = Start-Watchdog @('-MaxRunSec', '8') $log
    $w.WaitForExit(20000) | Out-Null
    $alive = Get-FakeAlive
    Check 'window open: the service is alive' (($alive | Where-Object { $_ -like 'FakeOrca.exe|*' }).Count -ge 2)
    Check 'window open: the agents are alive' (($alive | Where-Object { $_ -like 'AgentPing.exe|*' }).Count -ge 3)
    Check 'window open: no cleaning in the log' (-not (Select-String -LiteralPath $log -Pattern 'Cleaning is finished' -Quiet))
    Stop-AllFakes

    # 2b. DryRun — the window is closed, but nothing is closed
    $f = Start-Fakes
    $log = Join-Path $tmp "b-$run.log"
    $w = Start-Watchdog @('-DryRun', '-ExitAfterCleanup', '-MaxRunSec', '40') $log
    Start-Sleep -Seconds 6     # the watchdog has time to remember the "orphan"
    Stop-Process -Id $f.Main.Id -Force
    $w.WaitForExit(40000) | Out-Null
    $alive = Get-FakeAlive
    Check 'DryRun: the agents are alive' (($alive | Where-Object { $_ -like 'AgentPing.exe|*' }).Count -ge 3)
    Check 'DryRun: the log has the mark DryRun' (Select-String -LiteralPath $log -Pattern 'DryRun — not closed' -Quiet)
    Stop-AllFakes

    # 2c. The real mode on the fakes
    $f = Start-Fakes
    $log = Join-Path $tmp "c-$run.log"
    $w = Start-Watchdog @('-ExitAfterCleanup', '-MaxRunSec', '40') $log
    Start-Sleep -Seconds 6
    $before = Get-FakeAlive
    Check 'before the closing: the "orphan" -n 121 exists, its shell went out already' (($before -contains 'AgentPing.exe|121') -and -not ($before | Where-Object { $_ -like 'FakeShell.exe|*' }))
    Stop-Process -Id $f.Main.Id -Force
    $w.WaitForExit(40000) | Out-Null
    $alive = Get-FakeAlive
    Check 'the service is closed' (-not ($alive | Where-Object { $_ -like 'FakeOrca.exe|*' }))
    Check 'the agent, a descendant, is closed' (-not ($alive -contains 'AgentPing.exe|120'))
    Check '"the orphan" is closed (by the record)' (-not ($alive -contains 'AgentPing.exe|121'))
    Check 'one not on the list (Keeper) is left' ($alive -contains 'Keeper.exe|120')
    Check 'one protected by its command line is left' ($alive -contains 'AgentPing.exe|122')
    Check 'log: the cleaning is finished' (Select-String -LiteralPath $log -Pattern 'Cleaning is finished' -Quiet)
    Check 'log: the connections are written' (Select-String -LiteralPath $log -Pattern 'network:' -Quiet)

    Stop-AllFakes

    # 2e. A restart of Orca within the delay: nothing is closed
    $f = Start-Fakes
    $log = Join-Path $tmp "e-$run.log"
    $w = Start-Watchdog @('-MaxRunSec', '14') $log
    Start-Sleep -Seconds 4
    Stop-Process -Id $f.Main.Id -Force
    Start-Sleep -Seconds 1
    $m2 = Start-Process -FilePath $fake -ArgumentList '/d', '/c', "`"$tmp\main.cmd`"" -WindowStyle Hidden -PassThru
    $w.WaitForExit(30000) | Out-Null
    $alive = Get-FakeAlive
    Check 'restart: the service is alive' (($alive | Where-Object { $_ -like 'FakeOrca.exe|*' }).Count -ge 2)
    Check 'restart: the agents are alive' (($alive | Where-Object { $_ -like 'AgentPing.exe|*' }).Count -ge 3)
    Check 'restart: there was no cleaning' (-not (Select-String -LiteralPath $log -Pattern 'Cleaning is finished' -Quiet))
    Stop-AllFakes

    # 2d. A second copy of the watchdog goes out at once
    $log = Join-Path $tmp "d-$run.log"
    $w1 = Start-Watchdog @('-MaxRunSec', '6') $log
    Start-Sleep -Seconds 2
    $w2 = Start-Watchdog @('-MaxRunSec', '6') $log
    $quick = $w2.WaitForExit(4000)
    $w1.WaitForExit(15000) | Out-Null
    Check 'the second copy goes out at once' $quick
    Check 'log: "runs already"' (Select-String -LiteralPath $log -Pattern 'runs already' -Quiet)
    Stop-AllFakes

    # ---------- 3. Apps (variant A: no visible window = turn off) ----------
    # 3a. The window is visible (minimized): nothing is closed
    $app = Start-FakeApp -Minimized
    Check 'no windows → an empty list (not an array of an empty array)' (@(Get-VisibleWindowPids @(999999)).Count -eq 0)
    Check 'the fake app: the window is visible (a minimized one counts too)' (@(Get-VisibleWindowPids @($app.Id)).Count -eq 1)
    $log = Join-Path $tmp "f-$run.log"
    $w = Start-Watchdog ($appArgs + @('-MaxRunSec', '9')) $log
    $w.WaitForExit(25000) | Out-Null
    $alive = Get-FakeAlive
    Check 'window open: the app and the helper are alive' (($alive | Where-Object { $_ -like 'FakeApp.exe|*' }).Count -ge 2)
    Check 'window open: the agent of the app is alive' ($alive -contains 'AgentPing.exe|123')
    Check 'window open: there was no cleaning' (-not (Select-String -LiteralPath $log -Pattern 'Cleaning is finished' -Quiet))

    # 3b. The cross: the window hides, the processes stay; the watchdog turns it off completely
    Start-Process -FilePath "$env:SystemRoot\System32\conhost.exe" -ArgumentList @('--headless', "`"$appExe`"", '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSScriptRoot\fakeapp.ps1`"", '-Helper', '-Standalone') -WindowStyle Hidden
    $log = Join-Path $tmp "g-$run.log"
    $w = Start-Watchdog ($appArgs + @('-ExitAfterCleanup', '-MaxRunSec', '40')) $log
    Start-Sleep -Seconds 3
    [void][WinVis]::CloseTopWindows($app.Id)
    Start-Sleep -Seconds 1
    $hidden = (@(Get-VisibleWindowPids @($app.Id)).Count -eq 0) -and -not $app.HasExited
    Check 'the cross: the window is hidden, the process is in the background (like Claude and ChatGPT)' $hidden
    $w.WaitForExit(40000) | Out-Null
    $alive = Get-FakeAlive
    Check 'the cross: the app and the helper are closed' (-not ($alive | Where-Object { $_ -like 'FakeApp.exe|*' -and $_ -notlike '*Standalone*' }))
    Check 'a separate process of the app without a window (like the codex CLI) is not touched' ([bool]($alive | Where-Object { $_ -like 'FakeApp.exe|*Standalone*' }))
    Check 'the cross: the agent of the app is closed' (-not ($alive -contains 'AgentPing.exe|123'))
    Check 'log: "the window is closed, the process stayed in the background"' (Select-String -LiteralPath $log -Pattern 'stayed in the background' -Quiet)
    Check 'log: the cleaning of Fake is finished' (Select-String -LiteralPath $log -Pattern 'Cleaning is finished \(Fake\)' -Quiet)
    Stop-AllFakes

    # 3c. The main process is protected (for example, Antigravity is open on an important folder): neither it nor its descendants are touched
    $app = Start-FakeApp -Tag 'PROTECTME'
    $log = Join-Path $tmp "h-$run.log"
    $w = Start-Process -FilePath 'powershell.exe' -WindowStyle Hidden -PassThru -ArgumentList @('-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', "`"$wd`"",
        '-OrcaImage', 'FakeOrca.exe', '-OrcaExtraImages', 'none.exe', '-OrcaNameRegex', '^none$', '-AgentImages', 'AgentPing.exe,FakeShell.exe',
        '-ProtectRegex', 'PROTECTME', '-GraceSec', '3', '-IntervalSec', '1', '-TrackEverySec', '1', '-SettleSec', '1',
        '-MutexName', 'Local\ClaudeOrcaWatchdogTest', '-LogPath', "`"$log`"", '-Apps', 'Fake=\\_tmp\\app\\FakeApp\.exe', '-MaxRunSec', '16')
    Start-Sleep -Seconds 3
    [void][WinVis]::CloseTopWindows($app.Id)
    $w.WaitForExit(30000) | Out-Null
    $alive = Get-FakeAlive
    Check 'protection: the main process is alive' ([bool]($alive | Where-Object { $_ -like 'FakeApp.exe|*PROTECTME*' }))
    Check 'protection: its agent is alive (the way around through "orphans" is closed)' ($alive -contains 'AgentPing.exe|124')
    Check 'log: "is protected, not closed"' (Select-String -LiteralPath $log -Pattern 'is protected' -Quiet)
} finally {
    Stop-AllFakes
}
Write-Output "RESULT: PASS $pass, FAIL $fail"
if ($fail -gt 0) { exit 1 }
