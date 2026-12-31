# Programs that get around blocking and disturb the voice in Discord: ask — ask and turn off, off — turn off, on — bring back,
# novoice — bring back without the voice rule. apply-* is started by the administrator window itself.
param(
    [Parameter(Mandatory = $true)][ValidateSet('ask', 'off', 'on', 'novoice', 'apply-off', 'apply-on', 'apply-novoice')][string]$Action,
    [string]$List, [switch]$Window
)
. (Join-Path $PSScriptRoot 'guard-common.ps1')
. (Join-Path $PSScriptRoot 'bypass-common.ps1')
$code = 0
Start-GuardOutput

function Start-BypassElevated([string]$What, [string[]]$Names) {
    $line = "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`" -Action apply-$What -Window"
    if ($Names) { $line += " -List $(ConvertTo-GuardList $Names)" }
    Write-Host 'Windows asks for the permission of an administrator. Press "Yes" yourself.'
    try { $p = Start-Process -FilePath (Join-Path $PSHOME 'powershell.exe') -Verb RunAs -ArgumentList $line -Wait -PassThru }
    catch { throw 'The permission was not given. Nothing is changed.' }
    return $p.ExitCode
}
function Read-BypassYes([string]$Question) { return "$(Read-Host $Question)".Trim() -in 'да', 'д', 'yes', 'y' }

function Invoke-BypassBack([string]$What) {
    if ((Start-BypassElevated $What) -ne 0) { throw 'It could not be brought back: the reason was in the administrator window.' }
    Write-Host $(if ($What -eq 'on') { 'It is back as it was.' } else { 'It is back without the rule that breaks the voice. Check a call in Discord.' })
}

# A VPN connection that works proves nothing: without zapret only a new one may fail to open.
function Confirm-BypassVpn([string]$Before) {
    Write-Host ''
    if ($Before -eq 'none') { Write-Host 'VPN is off now, so it is not checked. Turn the VPN on and start "Check VPN.cmd". It does not open — "Bring bypass back.cmd".'; return }
    Write-Host 'Now turn the VPN off and on again in your program: only this shows whether it opens without this help.'
    Write-Host 'The chat with the AI may stop for this time.'
    [void](Read-Host 'Is the VPN on again? Press Enter and the check begins')
    & (Join-Path $PSHOME 'powershell.exe') -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'vpn-check.ps1') | Out-Host
    $result = $LASTEXITCODE
    if ($result -in 0, 5) { return }
    if ($result -notin 3, 4) { Write-Host 'The check did not get to the end, so nothing is known about the VPN. Start "Check VPN.cmd" later.'; return }
    $soft = [bool]@(Get-BypassSaved | Where-Object { $_.Active -and $_.NoVoicePath })
    Write-Host ''
    Write-Host $(if ($result -eq 3) { 'No VPN that is on was found. It does not turn on although it did before — the program that is off now may have helped it.' } else { 'The VPN is on, but there is a fault, it is named above. It was not there before — the program that is off now may have helped the VPN.' })
    Write-Host '  1 — bring back as it was'
    if ($soft) { Write-Host '  2 — bring back, but without the rule that breaks the voice' }
    $answer = "$(Read-Host 'The number. An empty answer leaves it off')".Trim()
    if ($answer -eq '1') { Invoke-BypassBack 'on' } elseif ($answer -eq '2' -and $soft) { Invoke-BypassBack 'novoice' }
    else { Write-Host 'It stays off. It can be brought back at any moment: "Bring bypass back.cmd".' }
}

function Invoke-BypassOff([object]$Found) {
    $before = (Get-GuardNetwork).Mode
    $names = @($Found.Items | Where-Object { $_.Kind -eq 'service' -and ($_.Running -or $_.Start -eq 'Auto') } | ForEach-Object { $_.Name })
    $hand = @($Found.Items | Where-Object { $_.Kind -eq 'window' })
    if ($names) {
        if ((Start-BypassElevated 'off' $names) -ne 0) { throw 'It could not be turned off: the reason was in the administrator window.' }
        $now = Get-GuardBypass
        if (@($now.Items | Where-Object { $_.Name -in $names -and ($_.Running -or $_.Start -eq 'Auto') }) -or $now.State -eq 'unknown') { throw 'The program does not seem to be off. Start this once more.' }
        Write-Host 'It is off. To bring it back: "Bring bypass back.cmd". Without a VPN Discord and YouTube may not open, bring it back then.'
    }
    if ($hand) {
        Write-Host "$(@($hand | ForEach-Object { $_.Title }) -join ', ') was started not as a service but separately. Close its window yourself: programs of others are not closed for you."
        [void](Read-Host 'Closed it? Press Enter')
        if (@((Get-GuardBypass).Items | Where-Object { $_.Kind -eq 'window' })) { Write-Host 'The program still works. The voice in Discord may not go through.'; return }
    }
    Confirm-BypassVpn $before
}

try {
    Assert-GuardPlatform
    if ($Action -like 'apply-*') { $env:PSModulePath = Join-Path $PSHOME 'Modules' }  # only commands of the system
    switch ($Action) {
        'ask' {
            $found = Get-GuardBypass
            if ($found.State -eq 'unknown') { Write-Host "$(Get-BypassText $found). If zapret or GoodbyeDPI is installed, the voice in Discord may not go through the VPN." }
            if (-not $found.Ask) { break }
            Write-Host "On this computer $(Get-BypassNames $found) $(if ($found.State -eq 'running') { 'works' } else { 'starts with Windows' }). Together with a VPN it can break the voice in Discord."
            if (Read-BypassYes 'Turn it off? It can be brought back at any moment (yes / no)') { Invoke-BypassOff $found } else { Write-Host 'Nothing is changed.' }
            Write-Host ''
        }
        'off' {
            $found = Get-GuardBypass
            if (-not $found.Ask) { Write-Host "Programs that get around blocking: $(Get-BypassText $found). There is nothing to turn off."; $code = if ($found.State -eq 'unknown') { 1 } else { 3 }; break }
            Write-Host "To be turned off: $(Get-BypassNames $found). The files of the program stay where they are."
            if (Read-BypassYes 'Go on? (yes / no)') { Invoke-BypassOff $found } else { Write-Host 'Nothing is changed.'; $code = 3 }
        }
        { $_ -in 'on', 'novoice' } {
            $saved = @(Get-BypassSaved | Where-Object { $_.Active -and ($Action -eq 'on' -or $_.NoVoicePath) })
            if (-not $saved) { Write-Host 'There is nothing to bring back: this module turned nothing off or has already brought everything back.'; $code = 3; break }
            Invoke-BypassBack $Action
        }
        'apply-off' {
            $names = @(ConvertFrom-GuardList $List)
            Write-Host "Turning off the services: $($names -join ', ')"
            Write-Host "Turned off: $(Disable-GuardBypass $names). Copy of the settings: $(Get-BypassFile)"
        }
        'apply-on' { Write-Host "Services brought back: $(Restore-GuardBypass)" }
        'apply-novoice' { Write-Host "Services brought back without the voice rule: $(Restore-GuardBypass -NoVoice)" }
    }
} catch { Write-Host "Error: $($_.Exception.Message)"; $code = 1 }
if ($Window) { Write-Host ''; [void](Read-Host 'Press Enter to close the window') }
Exit-Guard $code
