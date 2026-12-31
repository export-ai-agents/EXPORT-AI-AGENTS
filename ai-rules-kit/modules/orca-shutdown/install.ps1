#Requires -Version 5.1
<#
.SYNOPSIS
  Sets (or takes off) the scheduler task "Claude Orca Shutdown": the watchdog starts at sign-in to Windows.
  Without administrator rights. No window is shown (conhost --headless).
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File install.ps1            # set and start
  powershell -ExecutionPolicy Bypass -File install.ps1 -Uninstall # stop and take off the task
#>
[CmdletBinding(PositionalBinding = $false)]
param([switch]$Uninstall, [string]$TunnelAlias = '')   # TunnelAlias — name of the network card of the VPN, if there is one
if ($TunnelAlias -notmatch '^[\w .()-]{0,64}$') { throw 'This name of a network card is not allowed for the VPN' }
$ErrorActionPreference = 'Stop'
$TaskName = 'Claude Orca Shutdown'
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$script = Join-Path $dir 'watchdog.ps1'

function Get-Watchdog {
    Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" |
        Where-Object { $_.CommandLine -and $_.CommandLine -like "*-File `"$script`"*" -and $_.CommandLine -notlike '*-LoadOnly*' }
}

function Stop-Watchdog {
    Get-Watchdog | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; "The watchdog is stopped PID $($_.ProcessId)" }
}

if ($Uninstall) {
    if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
        Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        "The task `"$TaskName`" is taken off"
    } else { "There is no task `"$TaskName`"" }
    Stop-Watchdog
    return
}

if (-not (Test-Path -LiteralPath $script)) { throw "There is no file $script" }
$user = "$env:USERDOMAIN\$env:USERNAME"
$action = New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\conhost.exe" `
    -Argument ("--headless `"$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe`" -NoProfile -NonInteractive -ExecutionPolicy Bypass -File `"$script`"" + $(if ($TunnelAlias) { " -TunnelAlias `"$TunnelAlias`"" } else { '' }))
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) `
    -MultipleInstances IgnoreNew -StartWhenAvailable
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -Principal $principal `
    -Description "Closes the agents (Claude, Codex, Gemini) and the background service of Orca when the Orca window is closed. Folder: $dir" -Force | Out-Null
"The task `"$TaskName`" is set (sign-in to Windows, without administrator rights)"
Stop-Watchdog
# While the old copy ends, the scheduler silently skips a start (IgnoreNew): wait for its end, then try up to 3 times.
$until = (Get-Date).AddSeconds(15)
while ((Get-Date) -lt $until -and ((Get-ScheduledTask -TaskName $TaskName).State -eq 'Running' -or @(Get-Watchdog).Count)) { Start-Sleep -Milliseconds 300 }
if (@(Get-Watchdog).Count) { "ATTENTION: the old watchdog did not stop in 15 s, the new one is not started"; exit 1 }
$running = @()
for ($try = 1; $try -le 3 -and -not $running.Count; $try++) {
    Start-ScheduledTask -TaskName $TaskName
    $until = (Get-Date).AddSeconds(6)
    do { Start-Sleep -Milliseconds 300; $running = @(Get-Watchdog) } while (-not $running.Count -and (Get-Date) -lt $until)
}
if (-not $running.Count) { "ATTENTION: the watchdog did not start in 3 attempts, see watchdog.log"; exit 1 }
Start-Sleep -Seconds 2   # started and fell at once: that does not work either
if (-not @(Get-Watchdog).Count) { "ATTENTION: the watchdog started and stopped at once, see watchdog.log"; exit 1 }
"The watchdog works: PID $($running[0].ProcessId)"
