#Requires -Version 5.1
# Поддельное «приложение» для тестов: окно, которое по крестику прячется (как уход в значок у часов),
# фоновый помощник без окна (вторая копия FakeApp.exe) и агент-потомок (AgentPing.exe).
param([switch]$Minimized, [switch]$Helper, [switch]$Standalone, [string]$Tag = '')   # Standalone — только метка в командной строке
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$tmp = Join-Path $dir '_tmp'
if ($Helper) { Start-Sleep -Seconds 120; return }
Start-Process -FilePath (Join-Path $tmp 'app\FakeApp.exe') -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$($MyInvocation.MyCommand.Path)`"", '-Helper' -WindowStyle Hidden
$n = if ($Tag) { '124' } else { '123' }   # у защищённой подделки агент -n 124
Start-Process -FilePath (Join-Path $tmp 'AgentPing.exe') -ArgumentList '-n', $n, '127.0.0.1' -WindowStyle Hidden
Add-Type -AssemblyName System.Windows.Forms
$f = New-Object System.Windows.Forms.Form
$f.Text = 'FakeApp test'
$f.StartPosition = 'Manual'
$f.Location = New-Object System.Drawing.Point(-3000, -3000)   # вне экрана, чтобы не мешать
$f.Size = New-Object System.Drawing.Size(200, 100)
if ($Minimized) { $f.WindowState = 'Minimized' }
$f.Add_FormClosing({ param($s, $e) $e.Cancel = $true; $s.Hide() })   # крестик = спрятаться в фон
[System.Windows.Forms.Application]::Run($f)
