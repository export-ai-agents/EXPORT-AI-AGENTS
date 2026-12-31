#Requires -Version 5.1
<#
.SYNOPSIS
  Policies of Chrome for privacy (the level of the user, HKCU):
  - DefaultGeolocationSetting = 2   — websites and extensions may not get the location, without questions.
  - WebRtcIPHandling = default_public_interface_only — WebRTC does not show addresses of the home network.
  - BackgroundModeEnabled = 0       — after Chrome is closed extensions do not work in the background.
  Source: https://chromeenterprise.google/policies/
  Works after Chrome is restarted. To check in Chrome itself: the address chrome://policy
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File chrome-policy.ps1          # turn on
  powershell -ExecutionPolicy Bypass -File chrome-policy.ps1 -Check   # show
  powershell -ExecutionPolicy Bypass -File chrome-policy.ps1 -Undo    # bring back as it was
#>
[CmdletBinding(PositionalBinding = $false)]
param([switch]$Undo, [switch]$Check, [string]$Key = 'HKCU:\Software\Policies\Google\Chrome', [string]$StateFile = '')
$ErrorActionPreference = 'Stop'
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$stateFile = if ($StateFile) { $StateFile } else { Join-Path $dir 'chrome-policy-state.json' }
$Policies = [ordered]@{
    'DefaultGeolocationSetting' = @{ Type = 'DWord';  Value = 2 }
    'WebRtcIPHandling'          = @{ Type = 'String'; Value = 'default_public_interface_only' }
    'BackgroundModeEnabled'     = @{ Type = 'DWord';  Value = 0 }
}
function Get-Cur([string]$Name) {
    if (-not (Test-Path -LiteralPath $Key)) { return $null }
    $p = Get-ItemProperty -LiteralPath $Key -Name $Name -ErrorAction SilentlyContinue
    if ($p) { return $p.$Name } else { return $null }
}

if ($Check) {
    foreach ($n in $Policies.Keys) { "{0,-27} = {1}" -f $n, $(if ($null -eq (Get-Cur $n)) { '(not set)' } else { Get-Cur $n }) }
    return
}

if ($Undo) {
    if (-not (Test-Path -LiteralPath $stateFile)) { 'There is no chrome-policy-state.json, nothing to bring back'; return }
    $prev = Get-Content -LiteralPath $stateFile -Raw -Encoding UTF8 | ConvertFrom-Json
    foreach ($n in $Policies.Keys) {
        $old = $prev.$n
        if ($null -eq $old) { Remove-ItemProperty -LiteralPath $Key -Name $n -ErrorAction SilentlyContinue; "$n — taken away" }
        else { Set-ItemProperty -LiteralPath $Key -Name $n -Value $old -Type $Policies[$n].Type; "$n = $old (as it was)" }
    }
    Move-Item -LiteralPath $stateFile -Destination (Join-Path $dir ("chrome-policy-state.undone-{0}.json" -f (Get-Date -Format 'yyyy-MM-dd_HHmmss')))
    'Done. Restart Chrome.'
    return
}

if (-not (Test-Path -LiteralPath $stateFile)) {   # only the very first state is remembered
    $prev = [ordered]@{}
    foreach ($n in $Policies.Keys) { $prev[$n] = Get-Cur $n }
    $prev | ConvertTo-Json | Out-File -LiteralPath $stateFile -Encoding utf8
}
if (-not (Test-Path -LiteralPath $Key)) { New-Item -Path $Key -Force | Out-Null }
foreach ($n in $Policies.Keys) {
    Set-ItemProperty -LiteralPath $Key -Name $n -Value $Policies[$n].Value -Type $Policies[$n].Type
    "$n = $($Policies[$n].Value)"
}
'Done. The policies start to work after a restart of Chrome.'
