#Requires -Version 5.1
# A fake "app" for the tests: a window that hides when the cross is pressed (like going to the icon near the clock),
# a background helper without a window (a second copy of FakeApp.exe) and an agent as a descendant (AgentPing.exe).
param([switch]$Minimized, [switch]$Helper, [switch]$Standalone, [string]$Tag = '')   # Standalone — only a mark in the command line
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$tmp = Join-Path $dir '_tmp'
if ($Helper) { Start-Sleep -Seconds 120; return }
Start-Process -FilePath (Join-Path $tmp 'app\FakeApp.exe') -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$($MyInvocation.MyCommand.Path)`"", '-Helper' -WindowStyle Hidden
$n = if ($Tag) { '124' } else { '123' }   # the protected fake has the agent -n 124
Start-Process -FilePath (Join-Path $tmp 'AgentPing.exe') -ArgumentList '-n', $n, '127.0.0.1' -WindowStyle Hidden
Add-Type -AssemblyName System.Windows.Forms
$f = New-Object System.Windows.Forms.Form
$f.Text = 'FakeApp test'
$f.StartPosition = 'Manual'
$f.Location = New-Object System.Drawing.Point(-3000, -3000)   # outside the screen, so as not to be in the way
$f.Size = New-Object System.Drawing.Size(200, 100)
if ($Minimized) { $f.WindowState = 'Minimized' }
$f.Add_FormClosing({ param($s, $e) $e.Cancel = $true; $s.Hide() })   # the cross = hide in the background
[System.Windows.Forms.Application]::Run($f)
