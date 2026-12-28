#Requires -Version 5.1
# Проверка «всё ли работает»: только чтение, ничего не меняет.
# Запуск: powershell -ExecutionPolicy Bypass -File status.ps1
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$pass = 0; $fail = 0
function Check([string]$Name, [bool]$Ok, [string]$Info = '') {
    if ($Ok) { $script:pass++; $m = 'PASS' } else { $script:fail++; $m = 'FAIL' }
    Write-Output ("{0}  {1}{2}" -f $m, $Name, $(if ($Info) { " — $Info" } else { '' }))
}

# 1. Сторож
$task = Get-ScheduledTask -TaskName 'Claude Orca Shutdown' -ErrorAction SilentlyContinue
Check 'задача «Claude Orca Shutdown» есть и запускается при входе' ([bool]$task -and ($task.Triggers | Where-Object { $_.CimClass.CimClassName -eq 'MSFT_TaskLogonTrigger' })) $(if ($task) { "состояние $($task.State)" })
$args0 = if ($task) { $task.Actions[0].Arguments } else { '' }
Check 'задача запускает watchdog.ps1 из этой папки' ($args0 -like "*$dir\watchdog.ps1*")
$wd = @(Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" | Where-Object { $_.CommandLine -like "*-File `"$dir\watchdog.ps1`"*" })
Check 'сторож работает (ровно один)' ($wd.Count -eq 1) $(if ($wd.Count) { "PID $($wd[0].ProcessId), запущен $($wd[0].CreationDate.ToString('dd.MM HH:mm'))" })
if ($wd.Count) {
    $older = (Get-Item -LiteralPath (Join-Path $dir 'watchdog.ps1')).LastWriteTime -le $wd[0].CreationDate
    Check 'сторож запущен с последней версией файла' $older
    Check 'у сторожа нет сетевых соединений' (@(Get-NetTCPConnection -OwningProcess $wd[0].ProcessId -ErrorAction SilentlyContinue).Count -eq 0)
}
$log = Join-Path $dir 'watchdog.log'
if (Test-Path -LiteralPath $log) {
    $tail = Get-Content -LiteralPath $log -Encoding UTF8 -Tail 400
    # Сторож пишет эту строку один раз, при запуске: она может стоять далеко вверху или уже в прошлом файле.
    $start = "$(@("$log.1", $log) | Where-Object { Test-Path -LiteralPath $_ } | ForEach-Object { Get-Content -LiteralPath $_ -Encoding UTF8 } |
        Where-Object { $_ -match 'Сторож запущен' } | Select-Object -Last 1)"
    Check 'журнал: сторож следит за Orca и 3 приложениями' ($start -match 'Claude \(приложение\), ChatGPT и Codex \(приложение\), Antigravity') ($start -replace '^(\S+ \S+).*', '$1')
    $leak = @($tail | Where-Object { $_ -match 'МИМО VPN' })
    Check 'журнал: соединений мимо VPN нет' ($leak.Count -eq 0) $(if ($leak.Count) { $leak[-1] })
    $clean = $tail | Where-Object { $_ -match 'Очистка завершена' } | Select-Object -Last 1
    if ($clean) { Write-Output "      последняя очистка: $clean" }
}

# 2. Телеметрия — только если privacy.ps1 уже включали (есть privacy-state.json)
if (Test-Path -LiteralPath (Join-Path $dir 'privacy-state.json')) {
    foreach ($k in 'DISABLE_TELEMETRY', 'DISABLE_ERROR_REPORTING', 'CLAUDE_CODE_DISABLE_FEEDBACK_SURVEY', 'DO_NOT_TRACK') {
        Check "Claude Code: $k = 1" ([Environment]::GetEnvironmentVariable($k, 'User') -eq '1')
    }
    $py = (Get-Command python -ErrorAction SilentlyContinue).Source
    foreach ($f in (Join-Path $env:USERPROFILE '.codex\config.toml'), (Join-Path $env:APPDATA 'orca\codex-runtime-home\home\config.toml')) {
        if (-not (Test-Path -LiteralPath $f)) { Write-Output "SKIP  Codex: нет файла $f"; continue }
        if (-not $py) { Write-Output "SKIP  Codex: нет Python — файл $f не проверен"; continue }
        $out = & $py -I (Join-Path $dir 'tests\check_toml.py') $f expect_off 2>&1
        Check "Codex: телеметрия выкл, файл читается ($(Split-Path -Leaf (Split-Path -Parent $f)))" ($LASTEXITCODE -eq 0 -and "$out" -match '^OK') "$out"
    }
} else { Write-Output 'SKIP  телеметрия: privacy.ps1 не включали' }

# 3. Chrome — только если chrome-policy.ps1 уже включали (есть chrome-policy-state.json)
if (Test-Path -LiteralPath (Join-Path $dir 'chrome-policy-state.json')) {
    $pk = 'HKCU:\Software\Policies\Google\Chrome'
    $want = @{ DefaultGeolocationSetting = '2'; WebRtcIPHandling = 'default_public_interface_only'; BackgroundModeEnabled = '0' }
    foreach ($n in $want.Keys) {
        $v = (Get-ItemProperty -LiteralPath $pk -Name $n -ErrorAction SilentlyContinue).$n
        Check "Chrome: $n = $($want[$n])" ("$v" -eq $want[$n])
    }
    $cm = Get-CimInstance Win32_Process -Filter "Name='chrome.exe'" | Where-Object { $_.CommandLine -notmatch '--type=|chrome-ud' } | Sort-Object CreationDate | Select-Object -First 1
    if ($cm) { Write-Output "      Chrome запущен $($cm.CreationDate.ToString('dd.MM HH:mm')) — политики читаются при запуске" }
} else { Write-Output 'SKIP  Chrome: chrome-policy.ps1 не включали' }

# 4. Git — только если папка лежит в репозитории Git
$git = Get-Command git -ErrorAction SilentlyContinue
$inRepo = $git -and ((& git -C $dir rev-parse --is-inside-work-tree 2>$null) -eq 'true')
if ($inRepo) {
    $st = & git -C (Split-Path -Parent $dir) status --porcelain -- (Split-Path -Leaf $dir) 2>$null
    Check 'все файлы папки сохранены в Git (нет незакоммиченных)' (-not $st) $(if ($st) { "$(@($st).Count) изменений" })
} else { Write-Output 'SKIP  Git: папка не в репозитории' }

Write-Output "ИТОГ: PASS $pass, FAIL $fail"
if ($fail -gt 0) { exit 1 }
