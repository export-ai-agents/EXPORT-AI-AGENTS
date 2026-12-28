#Requires -Version 5.1
# Тесты сторожа на поддельных процессах. Настоящую Orca и агентов не трогает.
# Подделки: копии cmd.exe (FakeOrca, FakeShell) и PING.EXE (AgentPing, Keeper) в tests\_tmp.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$wd   = Join-Path $root 'watchdog.ps1'
$tmp  = Join-Path $PSScriptRoot '_tmp'
$pass = 0; $fail = 0
function Check([string]$Name, [bool]$Ok) {
    if ($Ok) { $script:pass++; Write-Output "PASS  $Name" } else { $script:fail++; Write-Output "FAIL  $Name" }
}

# ---------- 1. Чистые функции (синтетические данные) ----------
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
Check 'главное окно = только PID 10 (без --type и .js)' (($st.Main | ForEach-Object Id) -join ',' -eq '10')
Check 'служба = PID 20' (($st.Daemons | ForEach-Object Id) -join ',' -eq '20')
$d = Get-Descendants $procs $st.Daemons
$ids = @($d | ForEach-Object Id | Sort-Object)
$flat = @($st.Daemons) + @(Get-Descendants $procs $st.Daemons)
Check 'список потомков плоский (нет вложенного массива)' ((@($flat | Where-Object { $_ -is [array] }).Count -eq 0) -and $flat.Count -eq 5)
Check 'потомки: 21,22,24,25' (($ids -join ',') -eq '21,22,24,25')
Check 'повторный PID (23 старше родителя) не считается потомком' (-not ($ids -contains 23))
Check 'chrome не в белом списке' (-not (Test-Allowed ($procs | Where-Object Id -eq 24)))
Check 'потомок защищённого процесса (python бота) не трогается' (-not ($ids -contains 26))
$new = @(
    [pscustomobject]@{ Id = 60; Parent = 99; Name = 'orca-runtime-0123456789abcdef.exe'; Created = $t0; Cmd = 'orca-runtime-0123456789abcdef.exe --orca-internal-child daemon-entry --socket x'; Path = '\\pc\c\Orca\daemon-host-profiles\1\orca-runtime-0123456789abcdef.exe' },
    [pscustomobject]@{ Id = 61; Parent = 60; Name = 'orca-terminal-host.exe'; Created = $t0.AddSeconds(1); Cmd = 'orca-terminal-host.exe --listen x'; Path = '\\pc\c\Orca\bin\orca-terminal-host.exe' }
)
$sn = Get-OrcaState $new
Check 'новая Orca: служба orca-runtime-<код>.exe узнаётся, окна нет' ((($sn.Daemons | ForEach-Object Id) -join ',') -eq '60' -and $sn.Main.Count -eq 0)
Check 'новая Orca: терминальная служба разрешена к закрытию' (Test-Allowed $new[1])
Check 'чужая программа с похожим именем не закрывается' (-not (Test-Allowed ([pscustomobject]@{ Id = 62; Parent = 1; Name = 'orca-runtime-x.exe'; Created = $t0; Cmd = 'x daemon-entry'; Path = '\\pc\c\Whales\orca-runtime-x.exe' })))
Check 'фоновый бот под защитой' (-not (Test-Allowed ($procs | Where-Object Id -eq 25)))
Check 'claude разрешён' (Test-Allowed ($procs | Where-Object Id -eq 21))
$noMain = Get-OrcaState @([pscustomobject]@{ Id = 30; Parent = 1; Name = 'Orca.exe'; Created = $t0; Cmd = '' })
Check 'пустая командная строка считается окном (безопасный отказ)' ($noMain.Main.Count -eq 1)
# Приложения: процесс Orca-агента с путём приложения не считается частью приложения.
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
Check 'приложение: главные = 50 и мост 52 (codex агента Orca и помощник 51 — не главные)' (($mains -join ',') -eq '50,52')
$tree = @(Get-AppTree $p2 ($p2 | Where-Object Id -eq 50) $okeys | ForEach-Object Id | Sort-Object)
Check 'приложение: дерево ChatGPT = 50,51' (($tree -join ',') -eq '50,51')
Check 'мост Chrome под защитой — не закрывается' (-not (Test-Allowed ($p2 | Where-Object Id -eq 52) @{}))

Check 'сеть: 127.0.0.1 = через прокси' ((Get-ConnLabel '127.0.0.1' '127.0.0.1' @('172.16.0.1')) -eq 'через прокси VPN')
Check 'сеть: локальный адрес туннеля = через туннель' ((Get-ConnLabel '160.79.104.10' '172.16.0.1' @('172.16.0.1')) -eq 'через туннель VPN')
Check 'сеть: адрес Wi-Fi = МИМО VPN' ((Get-ConnLabel '160.79.104.10' '192.168.1.5' @('172.16.0.1')) -eq '❗ МИМО VPN')

# ---------- 2. Живой тест на подделках ----------
New-Item -ItemType Directory -Force -Path $tmp | Out-Null   # подделки перезаписываются, журналы — новые на каждый прогон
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
    if ($Extra -notcontains '-Apps') { $a += '-NoApps' }   # настоящие приложения тесты не трогают
    Start-Process -FilePath 'powershell.exe' -ArgumentList $a -WindowStyle Hidden -PassThru -RedirectStandardError ($Log + '.err')
}
$appExe = Join-Path $tmp 'app\FakeApp.exe'
$appArgs = @('-Apps', 'Fake=\\_tmp\\app\\FakeApp\.exe')   # Orca здесь — поддельная (FakeOrca.exe), в этот момент не запущена
function Start-FakeApp([switch]$Minimized, [string]$Tag = '') {
    New-Item -ItemType Directory -Force -Path (Split-Path $appExe) | Out-Null
    Copy-Item "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" $appExe -Force -ErrorAction SilentlyContinue
    $a = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSScriptRoot\fakeapp.ps1`"")
    if ($Minimized) { $a += '-Minimized' }
    if ($Tag) { $a += @('-Tag', $Tag) }
    # Без окна консоли: через conhost --headless. Окно формы — единственное видимое окно подделки.
    Start-Process -FilePath "$env:SystemRoot\System32\conhost.exe" -ArgumentList (@('--headless', "`"$appExe`"") + $a) -WindowStyle Hidden
    Start-Sleep -Seconds 5
    Get-Process -Name FakeApp -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1
}
. (Join-Path $root 'winvis.ps1')

try {
    # 2a. Orca открыта — ничего не закрывается
    $f = Start-Fakes
    $log = Join-Path $tmp "a-$run.log"
    $w = Start-Watchdog @('-MaxRunSec', '8') $log
    $w.WaitForExit(20000) | Out-Null
    $alive = Get-FakeAlive
    Check 'окно открыто: служба жива' (($alive | Where-Object { $_ -like 'FakeOrca.exe|*' }).Count -ge 2)
    Check 'окно открыто: агенты живы' (($alive | Where-Object { $_ -like 'AgentPing.exe|*' }).Count -ge 3)
    Check 'окно открыто: в журнале нет очистки' (-not (Select-String -LiteralPath $log -Pattern 'Очистка' -Quiet))
    Stop-AllFakes

    # 2b. DryRun — окно закрыто, но ничего не закрывается
    $f = Start-Fakes
    $log = Join-Path $tmp "b-$run.log"
    $w = Start-Watchdog @('-DryRun', '-ExitAfterCleanup', '-MaxRunSec', '40') $log
    Start-Sleep -Seconds 6     # сторож успевает запомнить «сироту»
    Stop-Process -Id $f.Main.Id -Force
    $w.WaitForExit(40000) | Out-Null
    $alive = Get-FakeAlive
    Check 'DryRun: агенты живы' (($alive | Where-Object { $_ -like 'AgentPing.exe|*' }).Count -ge 3)
    Check 'DryRun: в журнале пометка DryRun' (Select-String -LiteralPath $log -Pattern 'DryRun — не закрываю' -Quiet)
    Stop-AllFakes

    # 2c. Боевой режим на подделках
    $f = Start-Fakes
    $log = Join-Path $tmp "c-$run.log"
    $w = Start-Watchdog @('-ExitAfterCleanup', '-MaxRunSec', '40') $log
    Start-Sleep -Seconds 6
    $before = Get-FakeAlive
    Check 'до закрытия: «сирота» -n 121 существует, его оболочка уже вышла' (($before -contains 'AgentPing.exe|121') -and -not ($before | Where-Object { $_ -like 'FakeShell.exe|*' }))
    Stop-Process -Id $f.Main.Id -Force
    $w.WaitForExit(40000) | Out-Null
    $alive = Get-FakeAlive
    Check 'служба закрыта' (-not ($alive | Where-Object { $_ -like 'FakeOrca.exe|*' }))
    Check 'агент-потомок закрыт' (-not ($alive -contains 'AgentPing.exe|120'))
    Check '«сирота» закрыт (по учёту)' (-not ($alive -contains 'AgentPing.exe|121'))
    Check 'не из белого списка (Keeper) оставлен' ($alive -contains 'Keeper.exe|120')
    Check 'защищённый по командной строке оставлен' ($alive -contains 'AgentPing.exe|122')
    Check 'журнал: очистка завершена' (Select-String -LiteralPath $log -Pattern 'Очистка завершена' -Quiet)
    Check 'журнал: записаны соединения' (Select-String -LiteralPath $log -Pattern 'сеть:' -Quiet)

    Stop-AllFakes

    # 2e. Перезапуск Orca в пределах отсрочки — ничего не закрывается
    $f = Start-Fakes
    $log = Join-Path $tmp "e-$run.log"
    $w = Start-Watchdog @('-MaxRunSec', '14') $log
    Start-Sleep -Seconds 4
    Stop-Process -Id $f.Main.Id -Force
    Start-Sleep -Seconds 1
    $m2 = Start-Process -FilePath $fake -ArgumentList '/d', '/c', "`"$tmp\main.cmd`"" -WindowStyle Hidden -PassThru
    $w.WaitForExit(30000) | Out-Null
    $alive = Get-FakeAlive
    Check 'перезапуск: служба жива' (($alive | Where-Object { $_ -like 'FakeOrca.exe|*' }).Count -ge 2)
    Check 'перезапуск: агенты живы' (($alive | Where-Object { $_ -like 'AgentPing.exe|*' }).Count -ge 3)
    Check 'перезапуск: очистки не было' (-not (Select-String -LiteralPath $log -Pattern 'Очистка' -Quiet))
    Stop-AllFakes

    # 2d. Второй экземпляр сторожа сразу выходит
    $log = Join-Path $tmp "d-$run.log"
    $w1 = Start-Watchdog @('-MaxRunSec', '6') $log
    Start-Sleep -Seconds 2
    $w2 = Start-Watchdog @('-MaxRunSec', '6') $log
    $quick = $w2.WaitForExit(4000)
    $w1.WaitForExit(15000) | Out-Null
    Check 'второй экземпляр выходит сразу' $quick
    Check 'журнал: «уже запущен»' (Select-String -LiteralPath $log -Pattern 'уже запущен' -Quiet)
    Stop-AllFakes

    # ---------- 3. Приложения (вариант А: нет видимого окна = выключить) ----------
    # 3a. Окно видно (свёрнуто) — ничего не закрывается
    $app = Start-FakeApp -Minimized
    Check 'нет окон → пустой список (не массив из пустого массива)' (@(Get-VisibleWindowPids @(999999)).Count -eq 0)
    Check 'подделка приложения: окно видно (свёрнутое тоже считается)' (@(Get-VisibleWindowPids @($app.Id)).Count -eq 1)
    $log = Join-Path $tmp "f-$run.log"
    $w = Start-Watchdog ($appArgs + @('-MaxRunSec', '9')) $log
    $w.WaitForExit(25000) | Out-Null
    $alive = Get-FakeAlive
    Check 'окно открыто: приложение и помощник живы' (($alive | Where-Object { $_ -like 'FakeApp.exe|*' }).Count -ge 2)
    Check 'окно открыто: агент приложения жив' ($alive -contains 'AgentPing.exe|123')
    Check 'окно открыто: очистки не было' (-not (Select-String -LiteralPath $log -Pattern 'Очистка' -Quiet))

    # 3b. Крестик — окно прячется, процессы остаются; сторож выключает полностью
    Start-Process -FilePath "$env:SystemRoot\System32\conhost.exe" -ArgumentList @('--headless', "`"$appExe`"", '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSScriptRoot\fakeapp.ps1`"", '-Helper', '-Standalone') -WindowStyle Hidden
    $log = Join-Path $tmp "g-$run.log"
    $w = Start-Watchdog ($appArgs + @('-ExitAfterCleanup', '-MaxRunSec', '40')) $log
    Start-Sleep -Seconds 3
    [void][WinVis]::CloseTopWindows($app.Id)
    Start-Sleep -Seconds 1
    $hidden = (@(Get-VisibleWindowPids @($app.Id)).Count -eq 0) -and -not $app.HasExited
    Check 'крестик: окно спряталось, процесс в фоне (как Claude и ChatGPT)' $hidden
    $w.WaitForExit(40000) | Out-Null
    $alive = Get-FakeAlive
    Check 'крестик: приложение и помощник закрыты' (-not ($alive | Where-Object { $_ -like 'FakeApp.exe|*' -and $_ -notlike '*Standalone*' }))
    Check 'самостоятельный процесс приложения без окна (как codex CLI) не тронут' ([bool]($alive | Where-Object { $_ -like 'FakeApp.exe|*Standalone*' }))
    Check 'крестик: агент приложения закрыт' (-not ($alive -contains 'AgentPing.exe|123'))
    Check 'журнал: «окно закрыто, процесс остался в фоне»' (Select-String -LiteralPath $log -Pattern 'остался в фоне' -Quiet)
    Check 'журнал: очистка Fake завершена' (Select-String -LiteralPath $log -Pattern 'Очистка завершена \(Fake\)' -Quiet)
    Stop-AllFakes

    # 3c. Главный процесс под защитой (например, Antigravity открыт на важной папке) — не трогаем ни его, ни потомков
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
    Check 'защита: главный процесс жив' ([bool]($alive | Where-Object { $_ -like 'FakeApp.exe|*PROTECTME*' }))
    Check 'защита: его агент жив (обход через «сирот» закрыт)' ($alive -contains 'AgentPing.exe|124')
    Check 'журнал: «под защитой — не закрываю»' (Select-String -LiteralPath $log -Pattern 'под защитой' -Quiet)
} finally {
    Stop-AllFakes
}
Write-Output "ИТОГ: PASS $pass, FAIL $fail"
if ($fail -gt 0) { exit 1 }
