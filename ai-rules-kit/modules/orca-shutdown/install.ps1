#Requires -Version 5.1
<#
.SYNOPSIS
  Ставит (или снимает) задачу планировщика «Claude Orca Shutdown»: сторож запускается при входе в Windows.
  Без прав администратора. Окно не показывается (conhost --headless).
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File install.ps1            # поставить и запустить
  powershell -ExecutionPolicy Bypass -File install.ps1 -Uninstall # остановить и снять задачу
#>
[CmdletBinding(PositionalBinding = $false)]
param([switch]$Uninstall, [string]$TunnelAlias = '')   # TunnelAlias — имя сетевой карты VPN, если есть
if ($TunnelAlias -notmatch '^[\w .()-]{0,64}$') { throw 'Недопустимое имя сетевой карты VPN' }
$ErrorActionPreference = 'Stop'
$TaskName = 'Claude Orca Shutdown'
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$script = Join-Path $dir 'watchdog.ps1'

function Stop-Watchdog {
    Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" |
        Where-Object { $_.CommandLine -and $_.CommandLine -like "*-File `"$script`"*" -and $_.CommandLine -notlike '*-LoadOnly*' } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; "Остановлен сторож PID $($_.ProcessId)" }
}

if ($Uninstall) {
    if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
        Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        "Задача «$TaskName» снята"
    } else { "Задачи «$TaskName» нет" }
    Stop-Watchdog
    return
}

if (-not (Test-Path -LiteralPath $script)) { throw "Нет файла $script" }
$user = "$env:USERDOMAIN\$env:USERNAME"
$action = New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\conhost.exe" `
    -Argument ("--headless `"$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe`" -NoProfile -NonInteractive -ExecutionPolicy Bypass -File `"$script`"" + $(if ($TunnelAlias) { " -TunnelAlias `"$TunnelAlias`"" } else { '' }))
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) `
    -MultipleInstances IgnoreNew -StartWhenAvailable
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -Principal $principal `
    -Description "Закрывает агентов (Claude, Codex, Gemini) и фоновую службу Orca, когда окно Orca закрыто. Папка: $dir" -Force | Out-Null
"Задача «$TaskName» поставлена (вход в Windows, без прав администратора)"
Stop-Watchdog
Start-ScheduledTask -TaskName $TaskName
Start-Sleep -Seconds 4
$running = Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" | Where-Object { $_.CommandLine -and $_.CommandLine -like "*-File `"$script`"*" }
if ($running) { "Сторож работает: PID $(@($running)[0].ProcessId)" } else { "ВНИМАНИЕ: сторож не запустился — смотри watchdog.log" }
