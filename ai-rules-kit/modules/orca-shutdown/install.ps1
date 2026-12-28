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

function Get-Watchdog {
    Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" |
        Where-Object { $_.CommandLine -and $_.CommandLine -like "*-File `"$script`"*" -and $_.CommandLine -notlike '*-LoadOnly*' }
}

function Stop-Watchdog {
    Get-Watchdog | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; "Остановлен сторож PID $($_.ProcessId)" }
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
# Пока старая копия завершается, планировщик молча пропускает запуск (IgnoreNew): ждём её конца, потом пробуем до 3 раз.
$until = (Get-Date).AddSeconds(15)
while ((Get-Date) -lt $until -and ((Get-ScheduledTask -TaskName $TaskName).State -eq 'Running' -or @(Get-Watchdog).Count)) { Start-Sleep -Milliseconds 300 }
if (@(Get-Watchdog).Count) { "ВНИМАНИЕ: старый сторож не остановился за 15 с, новый не запущен"; exit 1 }
$running = @()
for ($try = 1; $try -le 3 -and -not $running.Count; $try++) {
    Start-ScheduledTask -TaskName $TaskName
    $until = (Get-Date).AddSeconds(6)
    do { Start-Sleep -Milliseconds 300; $running = @(Get-Watchdog) } while (-not $running.Count -and (Get-Date) -lt $until)
}
if (-not $running.Count) { "ВНИМАНИЕ: сторож не запустился за 3 попытки — смотри watchdog.log"; exit 1 }
Start-Sleep -Seconds 2   # запустился и сразу упал — тоже не работает
if (-not @(Get-Watchdog).Count) { "ВНИМАНИЕ: сторож запустился и сразу остановился — смотри watchdog.log"; exit 1 }
"Сторож работает: PID $($running[0].ProcessId)"
