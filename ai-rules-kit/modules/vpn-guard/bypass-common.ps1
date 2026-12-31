# Programs that get around blocking (zapret, GoodbyeDPI): find, turn off, bring back. The file itself changes nothing.
# Together with a VPN zapret breaks the voice in Discord: the fake packet goes into the tunnel before the voice, and the call does not connect.
# Loaded after guard-common.ps1. Only services the person answered "yes" about are changed. Their files are not touched.
$script:BypassExe = '(^|[\\/"\s])(?<exe>winws2?|goodbyedpi)\.exe'
$script:BypassVoicePorts = @(@(19294, 19344), @(50000, 50100))

function Get-BypassTitle([string]$Text) { if ($Text -match 'goodbyedpi') { return 'GoodbyeDPI' }; return 'zapret' }

# State: running — it works, stopped — installed but off, none — not there, unknown — could not find out.
# Ask: there is something to ask about: the program works or starts by itself with Windows.
function Get-GuardBypass {
    $out = [pscustomobject]@{ State = 'unknown'; Ask = $false; Items = @() }
    try {
        $services = @(Get-CimInstance -ClassName Win32_Service -ErrorAction Stop)
        $running = @(Get-CimInstance -ClassName Win32_Process -ErrorAction Stop)
    } catch { return $out }
    if (-not $services -or -not $running) { return $out }  # Windows never has empty lists: it did not show them to us
    $items = @(); $owners = @()
    foreach ($s in $services) {
        # The start line of zapret is longer than Windows gives in the common list: the path is empty there, the kind of start is "Unknown". It is taken from the registry.
        $named = "$($s.Name)" -match '^(zapret|goodbyedpi|winws)'
        if (-not $named -and $s.PathName -and "$($s.PathName)" -notmatch $script:BypassExe) { continue }
        try { $set = Get-BypassPath $s.Name } catch { if ($named) { return $out }; continue }
        if (-not $named -and $set.Path -notmatch $script:BypassExe) { continue }
        if ([int]$s.ProcessId) { $owners += [int]$s.ProcessId }
        $items += [pscustomobject]@{
            Title = Get-BypassTitle "$($s.Name) $($set.Path)"; Kind = 'service'; Name = "$($s.Name)"; Running = "$($s.State)" -ne 'Stopped'
            Start = $set.Start; Delayed = $set.Delayed; Voice = Test-BypassVoiceRule $set.Path
        }
    }
    $parents = @{}
    foreach ($p in $running) { $parents[[int]$p.ProcessId] = [int]$p.ParentProcessId }
    foreach ($p in $running) {
        if ("$($p.Name)" -notmatch $script:BypassExe) { continue }
        $id = [int]$p.ProcessId; $mine = $false
        for ($i = 0; $i -lt 8 -and $id; $i++) { if ($id -in $owners) { $mine = $true; break }; $id = [int]$parents[$id] }
        if ($mine) { continue }
        $title = Get-BypassTitle "$($p.Name)"
        if (@($items | Where-Object { $_.Kind -eq 'window' -and $_.Title -eq $title })) { continue }
        $items += [pscustomobject]@{ Title = $title; Kind = 'window'; Name = "$($p.Name)"; Running = $true; Start = ''; Delayed = $false; Voice = $false }
    }
    $out.Items = $items
    $out.Ask = [bool]@($items | Where-Object { $_.Running -or $_.Start -eq 'Auto' })
    $out.State = if (-not $items) { 'none' } elseif (@($items | Where-Object { $_.Running })) { 'running' } else { 'stopped' }
    return $out
}

function Get-BypassNames([object]$Found) { return (@($Found.Items | ForEach-Object { $_.Title } | Select-Object -Unique) -join ', ') }
function Get-BypassText([object]$Found) {
    $who = Get-BypassNames $Found
    switch ($Found.State) {
        'none' { return 'not found' }
        'running' { return "$who works. Together with a VPN this can break the voice in Discord" }
        'stopped' { return "$who is installed but off$(if ($Found.Ask) { '. It starts by itself with Windows' })" }
        default { return 'Could not check: Windows did not show the list of services or programs' }
    }
}

# ---------- the rule for the voice ----------

# The setting of zapret is one line of rules with "--new" between them. The voice rule: ports of the voice, the kind discord or stun, and a fake packet.
# The common rule for games with wide ports is not touched: it has a list of addresses of its own.
function Split-BypassRules([string]$Line) { return [regex]::Split($Line, '(?=\s--new(?:\s|$))') }
function Test-BypassVoicePart([string]$Part) {
    if ($Part -notmatch '--filter-l7[=\s]+\S*(discord|stun)' -or $Part -notmatch '--dpi-desync[=\s]+\S*fake') { return $false }
    foreach ($m in [regex]::Matches($Part, '--filter-udp[=\s]+([\d,\-]+)')) {
        foreach ($range in $m.Groups[1].Value -split ',') {
            if ($range -notmatch '^(\d{1,5})(?:-(\d{1,5}))?$') { continue }
            $from = [int]$Matches[1]; $to = if ($Matches[2]) { [int]$Matches[2] } else { $from }
            foreach ($v in $script:BypassVoicePorts) { if ($from -le $v[1] -and $to -ge $v[0]) { return $true } }
        }
    }
    return $false
}
function Test-BypassVoiceRule([string]$Line) { return [bool]@(Split-BypassRules $Line | Where-Object { Test-BypassVoicePart $_ }) }
# The rule itself stays: otherwise the voice would fall under the next, more common one.
function Remove-BypassVoiceRule([string]$Line) {
    return -join @(Split-BypassRules $Line | ForEach-Object { if (Test-BypassVoicePart $_) { $_ -replace '\s+--dpi-desync(?:=|\s+)[^\s-]\S*', '' } else { $_ } })
}

# ---------- a copy of the settings ----------

function Get-BypassFile { return Join-Path (Get-GuardDataDir) 'bypass.json' }
function Get-BypassSaved {
    $file = Get-BypassFile
    if (-not [IO.File]::Exists($file)) { return }
    $data = ConvertFrom-Json ([IO.File]::ReadAllText($file))
    foreach ($e in $data) { if ($e.Name) { $e } }
}
function Save-BypassSaved([object[]]$Entries) {
    [void](Initialize-GuardDataDir)
    $file = Get-BypassFile
    [IO.File]::WriteAllText($file, (ConvertTo-Json -Depth 3 -InputObject @($Entries)), (New-Object Text.UTF8Encoding $false))
    if (@(Get-BypassSaved).Count -ne @($Entries).Count) { throw 'The copy of the settings was not written. Nothing is changed.' }
}

# ---------- the service ----------

function Get-BypassKey([string]$Name, [bool]$Write) {
    $key = [Microsoft.Win32.Registry]::LocalMachine.OpenSubKey("SYSTEM\CurrentControlSet\Services\$Name", $Write)
    if (-not $key) { throw "The settings of the service did not open: $Name." }
    return $key
}
function Get-BypassPath([string]$Name) {
    $key = Get-BypassKey $Name $false
    try {
        $path = "$($key.GetValue('ImagePath', '', 'DoNotExpandEnvironmentNames'))"
        return [pscustomobject]@{
            Path = $path; Kind = $(if ($path) { "$($key.GetValueKind('ImagePath'))" } else { '' })
            Start = "$(@{ 0 = 'Boot'; 1 = 'System'; 2 = 'Auto'; 3 = 'Manual'; 4 = 'Disabled' }[[int]$key.GetValue('Start', -1)])"; Delayed = [bool]$key.GetValue('DelayedAutostart', 0)
        }
    } finally { $key.Close() }
}
function Set-BypassPath([string]$Name, [string]$Path, [string]$Kind) {
    $key = Get-BypassKey $Name $true
    try { $key.SetValue('ImagePath', $Path, [Microsoft.Win32.RegistryValueKind]$Kind) } finally { $key.Close() }
}
function Set-BypassDelayed([string]$Name) {
    & (Join-Path ([Environment]::SystemDirectory) 'sc.exe') config $Name start= delayed-auto | Out-Null
    if ($LASTEXITCODE) { throw "The delayed start did not come back for the service $Name." }
}
function Set-BypassStart([string]$Name, [string]$Start, [bool]$Delayed) {
    $type = @{ Auto = 'Automatic'; Manual = 'Manual'; Disabled = 'Disabled' }[$Start]
    if (-not $type) { throw "Unknown kind of start of the service ${Name}: $Start" }
    Set-Service -Name $Name -StartupType $type -ErrorAction Stop
    if ($Delayed -and $Start -eq 'Auto') { Set-BypassDelayed $Name }
}
function Get-BypassService([string]$Name) { return Get-GuardBypass | ForEach-Object { $_.Items } | Where-Object { $_.Kind -eq 'service' -and $_.Name -eq $Name } | Select-Object -First 1 }
function Assert-BypassRunning([string]$Name, [bool]$Running) {
    # zapret with a wrong start line starts and closes at once, so it is looked at more than once.
    Start-Sleep -Seconds 3
    $s = Get-BypassService $Name
    if (-not $s -or $s.Running -ne $Running) { throw "The service $Name $(if ($Running) { 'does not start' } else { 'does not stop' })." }
}

# Turns off only the named services. Returns how many were turned off.
function Disable-GuardBypass([string[]]$Names) {
    $done = 0
    [void](Initialize-GuardDataDir)  # copies from a folder made by someone other than an administrator are not trusted
    $found = Get-GuardBypass
    if ($found.State -eq 'unknown') { throw "$(Get-BypassText $found). Nothing is changed." }
    foreach ($s in @($found.Items | Where-Object { $_.Kind -eq 'service' -and $_.Name -in $Names })) {
        if (-not $s.Running -and $s.Start -ne 'Auto') { continue }
        $path = Get-BypassPath $s.Name
        $saved = @(Get-BypassSaved)
        $entry = $saved | Where-Object { $_.Name -eq $s.Name } | Select-Object -First 1
        # The first setting matters more: our variant "without the voice rule" must not become the "former".
        $first = if ($entry -and $path.Path -ceq $entry.NoVoicePath) { $entry.Path } else { $path.Path }
        # Turned off, started by hand, turned off again: "manual" was set by us, the former start is in the copy.
        $old = if ($entry -and $entry.Active -and $entry.Path -ceq $first -and $s.Start -eq 'Manual') { $entry } else { $s }
        $new = [pscustomobject]@{ Name = $s.Name; Active = $true; Start = $old.Start; Delayed = [bool]$old.Delayed; WasRunning = $s.Running -or ($entry -and $entry.Active -and $entry.WasRunning); Path = $first; Kind = $path.Kind
            NoVoicePath = $(if (Test-BypassVoiceRule $first) { Remove-BypassVoiceRule $first } else { '' }); Date = (Get-Date).ToString('s') }
        Save-BypassSaved (@($saved | Where-Object { $_.Name -ne $s.Name }) + $new)
        try {
            if ($s.Start -eq 'Auto') { Set-BypassStart $s.Name 'Manual' $false }
            if ($s.Running) { Stop-Service -Name $s.Name -ErrorAction Stop; Assert-BypassRunning $s.Name $false }
        } catch {
            $why = $_.Exception.Message
            if ($s.Start -eq 'Auto') { Set-BypassStart $s.Name 'Auto' $s.Delayed }
            throw "$why The former start of the service is back."
        }
        $done++
    }
    return $done
}

# Brings the services back as they were. -NoVoice — the same, but without the fake packet in the voice rule.
function Restore-GuardBypass([switch]$NoVoice) {
    $done = 0; $problems = @()
    [void](Initialize-GuardDataDir)
    $saved = @(Get-BypassSaved)
    foreach ($e in @($saved | Where-Object { $_.Active })) {
        if ($NoVoice -and -not $e.NoVoicePath) { continue }
        $s = Get-BypassService $e.Name
        if (-not $s) { $problems += "The service $($e.Name) is gone or cannot be seen."; continue }
        $now = (Get-BypassPath $e.Name).Path
        $ours = $now -ceq $e.Path -or ($e.NoVoicePath -and $now -ceq $e.NoVoicePath)
        $want = if (-not $ours) { $now } elseif ($NoVoice) { $e.NoVoicePath } else { $e.Path }  # the program was installed again: its new line is not overwritten
        if ($NoVoice -and -not $ours) { $problems += "The service $($e.Name) was installed again. Turn it off anew first."; continue }
        try {
            if ($now -cne $want) {
                if ($s.Running) { Stop-Service -Name $e.Name -ErrorAction Stop; Assert-BypassRunning $e.Name $false; $s.Running = $false }
                Set-BypassPath $e.Name $want $e.Kind
            }
            $run = $e.WasRunning -and -not $s.Running
            # Windows does not start a service whose start is forbidden: first "manual", then the former ban.
            if ($run -and $e.Start -eq 'Disabled') { Set-BypassStart $e.Name 'Manual' $false } else { Set-BypassStart $e.Name $e.Start ([bool]$e.Delayed) }
            if ($run) { Start-Service -Name $e.Name -ErrorAction Stop; Assert-BypassRunning $e.Name $true }
            if ($run -and $e.Start -eq 'Disabled') { Set-BypassStart $e.Name 'Disabled' $false }
        } catch {
            $problems += "$($_.Exception.Message)"
            if ($NoVoice) {  # the variant did not suit: it stays off with the former line
                try { Set-BypassPath $e.Name $e.Path $e.Kind; if ($e.Start -eq 'Auto') { Set-BypassStart $e.Name 'Manual' $false } } catch { $problems += "$($_.Exception.Message)" }
            }
            continue
        }
        # After the variant "without the voice rule" the copy is still needed: the first setting comes back from it.
        if (-not $NoVoice) { $e.Active = $false }
        $done++
    }
    if ($done) { Save-BypassSaved $saved }
    if ($problems) { throw ($problems -join ' ') }
    return $done
}

# ---------- the voice ----------

# A short question "what is my address" (STUN), a call in Discord begins with it too. The answer is not read and not shown.
function Invoke-GuardStun([string]$Address, [int]$Port) {
    $udp = New-Object Net.Sockets.UdpClient
    try {
        $udp.Client.ReceiveTimeout = 1500
        $udp.Connect($Address, $Port)
        for ($i = 0; $i -lt 4; $i++) {
            [byte[]]$ask = @(0, 1, 0, 0, 0x21, 0x12, 0xA4, 0x42) + [guid]::NewGuid().ToByteArray()[0..11]
            try {
                [void]$udp.Send($ask, $ask.Length)
                $from = New-Object Net.IPEndPoint ([Net.IPAddress]::Any), 0
                $got = $udp.Receive([ref]$from)
                if ($got.Length -ge 20 -and $got[0] -eq 1 -and $got[1] -eq 1) { return $true }
            } catch [Net.Sockets.SocketException] {}
        }
        return $false
    } finally { $udp.Close() }
}

# One server, two ports: the usual one and one of those the Discord voice uses. fine, broken or unknown.
$script:GuardVoiceHost = 'stun.l.google.com'
function Test-GuardVoice([object]$Net) {
    $way = Get-GuardSiteWay $script:GuardVoiceHost $Net
    if ($way.Past -or -not $way.Address) { return 'unknown' }  # past the VPN the server would see the usual address
    $voice = Invoke-GuardStun $way.Address 19302
    if ($voice) { return 'fine' }
    if (Invoke-GuardStun $way.Address 3478) { return 'broken' }
    return 'unknown'
}
