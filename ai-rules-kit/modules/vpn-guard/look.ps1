# Осмотр компьютера: программы, VPN, брандмауэр. Только чтение, ничего не меняет и никуда не отправляет.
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
} catch { Write-Host "Ошибка: $($_.Exception.Message)"; Exit-Guard 1 }
$whole = $state.Whole
$ready = $net.Mode -ne 'none' -and -not $wall -and $programs.Count -gt 0
if ($Json) {
    ConvertTo-Json -Depth 4 -InputObject ([ordered]@{
            ready = $ready; vpn = $net.Mode; problem = @($net.Problem, $wall | Where-Object { $_ }); other_firewall = $other; guard_on = $whole; guard_incomplete = [bool]$state.Rules -and -not $whole; guard_pending = $state.Pending
            bypass = [ordered]@{ state = $bypass.State; ask = $bypass.Ask; items = @($bypass.Items | ForEach-Object { [ordered]@{ name = $_.Title; kind = $_.Kind; running = $_.Running; start = $_.Start; voice_rule = $_.Voice } }) }
            programs = @($programs | ForEach-Object { [ordered]@{ name = $_.Name; kind = $_.Kind; main = $_.Main; running = $_.Running; percent = $_.Percent; past_vpn = [bool]@($_.Paths | Where-Object { $_ -in $past }).Count } }) })
    Exit-Guard 0
}
$words = @{ tunnel = 'включён, весь трафик идёт через него'; proxy = 'включён как прокси: идут только программы, которые слушаются настроек Windows'; none = 'не найден' }
Write-Host "VPN: $($words[$net.Mode])"
if ($net.Problem) { Write-Host "  $($net.Problem)" }
Write-Host "Брандмауэр Windows: $(if ($wall) { $wall } else { 'работает' })"
if ($other) { Write-Host "Есть ещё брандмауэр: $($other -join ', '). Он может мешать, это покажет проверка при включении." }
Write-Host "Программы обхода блокировок: $(Get-BypassText $bypass)."
if ($bypass.Ask) { Write-Host '  Отключить с возможностью вернуть: «Отключить обход блокировок.cmd».' }
Write-Host 'Программы:'
foreach ($b in $programs) { Write-Host "  - $($b.Name): $((Get-GuardMarks $b $past $state.Programs) -join ', ')" }
if (-not $programs) { Write-Host '  не нашёл' }
Write-Host "Защита: $(if ($whole) { 'включена' } elseif ($state.Pending -and -not $state.Programs) { 'не подтверждена, правила скоро снимутся сами' } elseif ($state.Rules) { 'неполная, причину покажет «Состояние защиты.cmd»' } else { 'выключена' })"
Write-Host $(if ($ready) { 'Можно включать.' } else { 'Включать пока нельзя, причина выше.' })
Exit-Guard 0
