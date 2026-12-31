# A look at the computer: programs, VPN, firewall. Only reads, changes nothing and sends nothing.
param([switch]$Json)
. (Join-Path $PSScriptRoot 'guard-common.ps1')
. (Join-Path $PSScriptRoot 'bypass-common.ps1')
Start-GuardOutput
try {
    Assert-GuardPlatform
    $net = Get-GuardNetwork
    $wall = Get-GuardFirewallProblem
    $programs = @(Get-GuardPrograms)
    $past = @(Get-GuardPastVpn $net)
    $state = Get-GuardState
    $bypass = Get-GuardBypass
    $other = @(Get-CimInstance -Namespace root/SecurityCenter2 -ClassName FirewallProduct -ErrorAction SilentlyContinue | ForEach-Object { "$($_.displayName)" } | Select-Object -Unique)
} catch { Write-Host "Error: $($_.Exception.Message)"; Exit-Guard 1 }
$whole = $state.Whole
$ready = $net.Mode -ne 'none' -and -not $wall -and $programs.Count -gt 0
if ($Json) {
    ConvertTo-Json -Depth 4 -InputObject ([ordered]@{
            ready = $ready; vpn = $net.Mode; problem = @($net.Problem, $wall | Where-Object { $_ }); other_firewall = $other; guard_on = $whole; guard_incomplete = [bool]$state.Rules -and -not $whole; guard_pending = $state.Pending
            bypass = [ordered]@{ state = $bypass.State; ask = $bypass.Ask; items = @($bypass.Items | ForEach-Object { [ordered]@{ name = $_.Title; kind = $_.Kind; running = $_.Running; start = $_.Start; voice_rule = $_.Voice } }) }
            programs = @($programs | ForEach-Object { [ordered]@{ name = $_.Name; kind = $_.Kind; main = $_.Main; running = $_.Running; percent = $_.Percent; past_vpn = [bool]@($_.Paths | Where-Object { $_ -in $past }).Count } }) })
    Exit-Guard 0
}
$words = @{ tunnel = 'on, all traffic goes through it'; proxy = 'on as a proxy: only programs that obey the settings of Windows go through it'; none = 'not found' }
Write-Host "VPN: $($words[$net.Mode])"
if ($net.Problem) { Write-Host "  $($net.Problem)" }
Write-Host "Windows firewall: $(if ($wall) { $wall } else { 'works' })"
if ($other) { Write-Host "There is another firewall: $($other -join ', '). It may be in the way, the check while turning on shows it." }
Write-Host "Programs that get around blocking: $(Get-BypassText $bypass)."
if ($bypass.Ask) { Write-Host '  To turn off so that it can be brought back: "Turn bypass off.cmd".' }
Write-Host 'Programs:'
foreach ($b in $programs) { Write-Host "  - $($b.Name): $((Get-GuardMarks $b $past $state.Programs) -join ', ')" }
if (-not $programs) { Write-Host '  not found' }
Write-Host "Protection: $(if ($whole) { 'on' } elseif ($state.Pending -and -not $state.Programs) { 'not confirmed, the rules soon go away by themselves' } elseif ($state.Rules) { 'not complete, the reason is shown by "Protection status.cmd"' } else { 'off' })"
Write-Host $(if ($ready) { 'It can be turned on.' } else { 'It cannot be turned on yet, the reason is above.' })
Exit-Guard 0
