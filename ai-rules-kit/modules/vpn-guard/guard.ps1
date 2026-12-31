# The protection "only through the VPN": on — turn on, off — turn off, status — the state, check — really check the ban.
# This window asks for the numbers of the programs. -Pick "Google Chrome,Claude" — choose in advance, -Program — add a program of your own.
param(
    [Parameter(Mandatory = $true)][ValidateSet('on', 'off', 'status', 'check', 'apply', 'remove')][string]$Action,
    [string]$Pick, [string[]]$Program, [string]$List, [ValidateSet('', 'tunnel', 'proxy')][string]$Net = '', [switch]$Window
)
. (Join-Path $PSScriptRoot 'guard-common.ps1')
$code = 0
Start-GuardOutput

function Start-GuardElevated([string]$What, [string]$Data, [string]$Mode) {
    $line = "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`" -Action $What -Window"
    if ($Data) { $line += " -List $Data -Net $Mode" }
    Write-Host 'Windows asks for the permission of an administrator. Press "Yes" yourself.'
    try { $p = Start-Process -FilePath (Join-Path $PSHOME 'powershell.exe') -Verb RunAs -ArgumentList $line -Wait -PassThru }
    catch { throw 'The permission was not given. Nothing is changed.' }
    return $p.ExitCode
}

function Select-GuardPrograms {
    param([object]$State)
    $all = @(Get-GuardPrograms)
    $out = @($Program | Where-Object { $_ })
    if ($Pick) {
        foreach ($name in $Pick -split ',') {
            $hit = @($all | Where-Object { $_.Name -eq $name.Trim() })
            if (-not $hit) { throw "The program is not found: $($name.Trim())" }
            $out += $hit | ForEach-Object { $_.Paths }
        }
        return $out
    }
    if (-not $all) { if ($out) { return $out } else { throw 'No programs were found. Name your own with the key -Program.' } }
    $past = @(Get-GuardPastVpn (Get-GuardNetwork))
    Write-Host 'Which programs may go to the internet only through the VPN?'
    for ($i = 0; $i -lt $all.Count; $i++) {
        $b = $all[$i]
        Write-Host "  $($i + 1). $($b.Name) — $((Get-GuardMarks $b $past $State.Programs) -join ', ')"
    }
    Write-Host 'An AI and a chat in a closed program stop without the VPN: this is on purpose.'
    Write-Host 'Advice: leave one browser without the protection, for websites that do not open through the VPN.'
    $answer = Read-Host 'Numbers separated by commas. An empty answer cancels'
    if (-not $answer.Trim()) { throw 'Cancelled. Nothing is changed.' }
    foreach ($n in $answer -split '[,\s]+' | Where-Object { $_ }) {
        if ($n -notmatch '^\d{1,2}$' -or [int]$n -lt 1 -or [int]$n -gt $all.Count) { throw "There is no such number: $n" }
        $out += $all[[int]$n - 1].Paths
    }
    return $out
}

# A new choice replaces the former one completely. Without this question the other closed programs would silently open.
function Add-GuardKept([object]$State, [string[]]$Chosen) {
    $kept = @(Get-GuardKept $State $Chosen)
    if (-not $kept) { return $Chosen }
    Write-Host 'Closed now and not chosen (or updated):'
    $kept | ForEach-Object { Write-Host "  $_" }
    if ($Pick -or $Program) { Write-Host 'They stay closed. To open them: "Turn protection off.cmd", then turn it on anew.' }
    elseif ((Read-Host 'Keep them closed? Enter — yes, "no" — let them go past the VPN').Trim() -in 'нет', 'н', 'no', 'n') { return $Chosen }
    return @($Chosen) + $kept
}

try {
    Assert-GuardPlatform
    if ($Action -in 'apply', 'remove') { $env:PSModulePath = Join-Path $PSHOME 'Modules' }  # only commands of the system
    switch ($Action) {
        'on' {
            $wall = Get-GuardFirewallProblem
            if ($wall) { throw $wall }
            $seen = Get-GuardNetwork
            if ($seen.Mode -eq 'none') { throw $seen.Problem }
            $was = Get-GuardState
            $chosen = @(Add-GuardKept $was @(Select-GuardPrograms $was))
            if ($chosen.Count -gt $script:GuardMaxFiles) { throw "Too many: $($chosen.Count) files, $($script:GuardMaxFiles) are allowed. Choose fewer programs." }
            foreach ($p in $chosen) { $bad = Get-GuardPathProblem $p; if ($bad) { throw "${p}: $bad" } }
            $code = Start-GuardElevated 'apply' (ConvertTo-GuardList $chosen) $seen.Mode
            if ($code -notin 0, 1, 2, 6) {  # the window was closed with the cross: see what really came out
                $now = Get-GuardState
                $open = @($chosen | Where-Object { $_ -notin $now.Programs })
                $code = if ($now.Pending) { 7 } elseif ($now.Whole -and -not $open) { 0 } elseif ($now.On) { 6 } else { 2 }
            }
            Write-Host $(switch ($code) {
                    0 { 'The protection is on. To turn it off: "Turn protection off.cmd".' }
                    1 { 'The protection is not on: the reason was in the administrator window.' }
                    2 { 'The protection is not on. The new rules are taken off.' }
                    6 { 'The new choice is not on. What is closed now is shown by "Protection status.cmd".' }
                    default { 'The window was closed without an answer. The new rules go away by themselves, within 6 minutes at the latest. Faster: "Turn protection off.cmd".' }
                })
        }
        'apply' {
            $paths = @(ConvertFrom-GuardList $List)
            Write-Host 'Closing the way past the VPN for the programs:'
            $paths | ForEach-Object { Write-Host "  $_" }
            switch (Enable-Guard $paths $Net) {
                'on' { Write-Host 'Done: the protection is on.' }
                'kept' { Write-Host 'The new rules are taken off. The former protection stays.'; $code = 6 }
                default { Write-Host 'The rules are taken off. The protection is off, the network is as before.'; $code = 2 }
            }
        }
        'off' {
            $code = Start-GuardElevated 'remove' '' ''
            if ($code -ne 0 -and -not (Get-GuardState).Rules) { $code = 0 }
            Write-Host $(if ($code -eq 0) { 'The protection is off. The programs work without a VPN too.' } else { 'Could not turn it off. Start this once more.' })
        }
        'remove' { Write-Host "Rules taken off: $(Disable-Guard). Left: 0." }
        'status' {
            $s = Get-GuardState
            if ($s.On) {
                Write-Host $(if ($s.Whole) { 'The protection is on. Only through the VPN go:' } else { 'The protection is not complete, the reason is below. There are rules for the programs:' })
                $s.Programs | ForEach-Object { Write-Host "  $_" }
            } elseif ($s.Programs -or ($s.Rules -and -not $s.Pending)) { Write-Host 'The protection is not complete: some rules are turned off or gone. Turn it on anew.' }
            elseif (-not $s.Rules) { Write-Host 'The protection is off.' }
            if ($s.Bare) { Write-Host "There is a new network adapter the protection does not cover. Turn it on anew: $($s.Bare -join '; ')" }
            if ($s.Missing) { Write-Host "A program moved after an update, the protection does not see it. Turn it on anew: $($s.Missing -join '; ')" }
            if ($s.Fresh) { Write-Host "There is a new version or a second copy of a closed program, it is open. Turn it on anew: $($s.Fresh -join '; ')" }
            if ($s.Old) { Write-Host 'The protection was turned on by a former module. Turn it on anew: the new one watches the network adapters too.' }
            if ($s.Pending) { Write-Host $(if ($s.Programs) { 'There are more rules that are not confirmed: a switch-on window is open or something was left over. There is no window — turn the protection on anew.' } else { 'The switch-on is not confirmed: the rules soon go away by themselves.' }) }
            if ($s.Wall) { Write-Host $s.Wall }
            $past = @(if ($s.Rules) { Get-GuardPastVpn (Get-GuardNetwork) | Where-Object { $_ -in $s.Programs } })
            if ($past) { Write-Host "There is an old connection past the VPN. Close the program and open it again: $($past -join '; ')" }
            $code = if (-not $s.Rules) { 3 } elseif (-not $s.Whole -or $past) { 4 } else { 0 }
        }
        'check' {
            $s = Get-GuardState
            if (-not $s.Rules) { Write-Host 'The protection is off, there is nothing to check.'; $code = 3; break }
            # The test copy may be closed while a chosen program is not. So the rules of all programs are compared first.
            if (-not $s.Whole) { Write-Host 'The protection is not complete. The reason is shown by "Protection status.cmd".'; $code = 4; break }
            $proof = Test-GuardBlock (Get-GuardNetwork) (Get-GuardUsedPaths (Get-GuardRunRules (Get-GuardConfirmed).Stamp) | Where-Object { $_ -in @(Get-GuardProbes) } | Select-Object -First 1)
            Write-Host @{ proven = 'Checked: a closed program does not go out past the VPN.'; leak = 'DANGER: a closed program went out past the VPN. The rules do not work.'; unknown = 'Could not check: the ordinary network is already closed by your VPN or is busy.' }[$proof]
            $code = @{ proven = 0; leak = 4; unknown = 5 }[$proof]
        }
    }
} catch { Write-Host "Error: $($_.Exception.Message)"; $code = 1 }
if ($Window) { Write-Host ''; [void](Read-Host 'Press Enter to close the window') }
Exit-Guard $code
