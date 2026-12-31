#Requires -Version 5.1
# The check "does everything work": only reads, changes nothing.
# Start: powershell -ExecutionPolicy Bypass -File status.ps1
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$pass = 0; $fail = 0
function Check([string]$Name, [bool]$Ok, [string]$Info = '') {
    if ($Ok) { $script:pass++; $m = 'PASS' } else { $script:fail++; $m = 'FAIL' }
    Write-Output ("{0}  {1}{2}" -f $m, $Name, $(if ($Info) { " — $Info" } else { '' }))
}

# 1. The watchdog
$task = Get-ScheduledTask -TaskName 'Claude Orca Shutdown' -ErrorAction SilentlyContinue
Check 'the task "Claude Orca Shutdown" is there and starts at sign-in' ([bool]$task -and ($task.Triggers | Where-Object { $_.CimClass.CimClassName -eq 'MSFT_TaskLogonTrigger' })) $(if ($task) { "state $($task.State)" })
$args0 = if ($task) { $task.Actions[0].Arguments } else { '' }
Check 'the task starts watchdog.ps1 from this folder' ($args0 -like "*$dir\watchdog.ps1*")
$wd = @(Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" | Where-Object { $_.CommandLine -like "*-File `"$dir\watchdog.ps1`"*" })
Check 'the watchdog works (exactly one)' ($wd.Count -eq 1) $(if ($wd.Count) { "PID $($wd[0].ProcessId), started $($wd[0].CreationDate.ToString('dd.MM HH:mm'))" })
if ($wd.Count) {
    $older = (Get-Item -LiteralPath (Join-Path $dir 'watchdog.ps1')).LastWriteTime -le $wd[0].CreationDate
    Check 'the watchdog runs the latest version of the file' $older
    Check 'the watchdog has no network connections' (@(Get-NetTCPConnection -OwningProcess $wd[0].ProcessId -ErrorAction SilentlyContinue).Count -eq 0)
}
$log = Join-Path $dir 'watchdog.log'
if (Test-Path -LiteralPath $log) {
    $tail = Get-Content -LiteralPath $log -Encoding UTF8 -Tail 400
    # The Russian words stand in logs written up to EAIA 1.2.0.
    # The watchdog writes this line once, at the start: it may stand far above or in the previous file already.
    $start = "$(@("$log.1", $log) | Where-Object { Test-Path -LiteralPath $_ } | ForEach-Object { Get-Content -LiteralPath $_ -Encoding UTF8 } |
        Where-Object { $_ -match 'The watchdog is started|Сторож запущен' } | Select-Object -Last 1)"
    Check 'log: the watchdog watches Orca and 3 apps' ($start -match 'Claude \((app|приложение)\), ChatGPT (and|и) Codex \((app|приложение)\), Antigravity') ($start -replace '^(\S+ \S+).*', '$1')
    $leak = @($tail | Where-Object { $_ -match 'PAST the VPN|МИМО VPN' })
    Check 'log: no connections past the VPN' ($leak.Count -eq 0) $(if ($leak.Count) { $leak[-1] })
    $clean = $tail | Where-Object { $_ -match 'Cleaning is finished|Очистка завершена' } | Select-Object -Last 1
    if ($clean) { Write-Output "      the last cleaning: $clean" }
}

# 2. Telemetry, only if privacy.ps1 was turned on before (there is privacy-state.json)
if (Test-Path -LiteralPath (Join-Path $dir 'privacy-state.json')) {
    foreach ($k in 'DISABLE_TELEMETRY', 'DISABLE_ERROR_REPORTING', 'CLAUDE_CODE_DISABLE_FEEDBACK_SURVEY', 'DO_NOT_TRACK') {
        Check "Claude Code: $k = 1" ([Environment]::GetEnvironmentVariable($k, 'User') -eq '1')
    }
    $py = (Get-Command python -ErrorAction SilentlyContinue).Source
    foreach ($f in (Join-Path $env:USERPROFILE '.codex\config.toml'), (Join-Path $env:APPDATA 'orca\codex-runtime-home\home\config.toml')) {
        if (-not (Test-Path -LiteralPath $f)) { Write-Output "SKIP  Codex: no file $f"; continue }
        if (-not $py) { Write-Output "SKIP  Codex: no Python, the file $f is not checked"; continue }
        $out = & $py -I (Join-Path $dir 'tests\check_toml.py') $f expect_off 2>&1
        Check "Codex: telemetry is off, the file can be read ($(Split-Path -Leaf (Split-Path -Parent $f)))" ($LASTEXITCODE -eq 0 -and "$out" -match '^OK') "$out"
    }
} else { Write-Output 'SKIP  telemetry: privacy.ps1 was not turned on' }

# 3. Chrome — only if chrome-policy.ps1 was turned on before (there is chrome-policy-state.json)
if (Test-Path -LiteralPath (Join-Path $dir 'chrome-policy-state.json')) {
    $pk = 'HKCU:\Software\Policies\Google\Chrome'
    $want = @{ DefaultGeolocationSetting = '2'; WebRtcIPHandling = 'default_public_interface_only'; BackgroundModeEnabled = '0' }
    foreach ($n in $want.Keys) {
        $v = (Get-ItemProperty -LiteralPath $pk -Name $n -ErrorAction SilentlyContinue).$n
        Check "Chrome: $n = $($want[$n])" ("$v" -eq $want[$n])
    }
    $cm = Get-CimInstance Win32_Process -Filter "Name='chrome.exe'" | Where-Object { $_.CommandLine -notmatch '--type=|chrome-ud' } | Sort-Object CreationDate | Select-Object -First 1
    if ($cm) { Write-Output "      Chrome was started $($cm.CreationDate.ToString('dd.MM HH:mm')), policies are read at the start" }
} else { Write-Output 'SKIP  Chrome: chrome-policy.ps1 was not turned on' }

# 4. Git — only if the folder is in a repository of Git
$git = Get-Command git -ErrorAction SilentlyContinue
$inRepo = $git -and ((& git -C $dir rev-parse --is-inside-work-tree 2>$null) -eq 'true')
if ($inRepo) {
    $st = & git -C (Split-Path -Parent $dir) status --porcelain -- (Split-Path -Leaf $dir) 2>$null
    Check 'all files of the folder are saved in Git (nothing uncommitted)' (-not $st) $(if ($st) { "$(@($st).Count) changes" })
} else { Write-Output 'SKIP  Git: the folder is not in a repository' }

Write-Output "RESULT: PASS $pass, FAIL $fail"
if ($fail -gt 0) { exit 1 }
