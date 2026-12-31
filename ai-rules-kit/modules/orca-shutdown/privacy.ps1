#Requires -Version 5.1
<#
.SYNOPSIS
  Turns off telemetry (sending statistics and error reports) in Claude Code and Codex.
  Updates of Claude Code are NOT turned off: they bring security fixes.
  Sources: code.claude.com/docs/en/env-vars, developers.openai.com/codex/config-reference.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File privacy.ps1         # turn the protection on
  powershell -ExecutionPolicy Bypass -File privacy.ps1 -Undo   # bring back as it was
  powershell -ExecutionPolicy Bypass -File privacy.ps1 -Check  # only show the state
#>
[CmdletBinding(PositionalBinding = $false)]
param(
    [switch]$Undo, [switch]$Check,
    [switch]$SkipEnv,                 # for tests: do not touch the variables of Windows
    [string[]]$CodexFiles = @(
        (Join-Path $env:USERPROFILE '.codex\config.toml'),
        (Join-Path $env:APPDATA 'orca\codex-runtime-home\home\config.toml')
    )
)
$ErrorActionPreference = 'Stop'
# When started with -File the list comes as one line "a,b": it is split by commas.
$CodexFiles = @($CodexFiles | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$stateFile = Join-Path $dir 'privacy-state.json'

# Claude Code: user variables of Windows. They work for programs started AFTER the change.
$EnvVars = [ordered]@{
    'DISABLE_TELEMETRY'                  = '1'   # statistics of use
    'DISABLE_ERROR_REPORTING'            = '1'   # error reports
    'CLAUDE_CODE_DISABLE_FEEDBACK_SURVEY' = '1'  # surveys "How is Claude doing?"
    'DO_NOT_TRACK'                       = '1'   # the common refusal of tracking
}
# Codex: a block in config.toml (of the user and the one Orca uses), see the parameter CodexFiles.
$Begin = '# >>> Shutdown Claude Orca: telemetry off'
$End   = '# <<< Shutdown Claude Orca'
# The marks up to EAIA 1.2.0: a block written then is recognized and taken out too.
$Marks = @(@($Begin, $End), @('# >>> Выключение Claude Orca: телеметрия выкл', '# <<< Выключение Claude Orca'))
$Block = @($Begin, '[analytics]', 'enabled = false', '', '[feedback]', 'enabled = false', $End) -join "`n"

function Get-CodexStatus($f) {
    if (-not (Test-Path -LiteralPath $f)) { return 'no file' }
    $t = [IO.File]::ReadAllText($f)
    if ($Marks | Where-Object { $t.Contains($_[0]) }) { return 'off (our block)' }
    # Any own entry analytics/feedback (a table, a dotted key, an inline table) is not touched, so as not to break TOML.
    if ($t -match '(?m)^\s*\[\s*(analytics|feedback)\s*[\].]' -or $t -match '(?m)^\s*(analytics|feedback)\s*[.=]') {
        return 'has settings analytics/feedback of its own, not touched'
    }
    return 'ON (the default)'
}

if ($Check) {
    foreach ($k in $EnvVars.Keys) { "{0,-38} = {1}" -f $k, [Environment]::GetEnvironmentVariable($k, 'User') }
    foreach ($f in $CodexFiles) { "Codex $f : $(Get-CodexStatus $f)" }
    return
}

if ($Undo) {
    if ($SkipEnv) { 'The variables of Windows are skipped (-SkipEnv)' }
    elseif (Test-Path -LiteralPath $stateFile) {
        $prev = Get-Content -LiteralPath $stateFile -Raw -Encoding UTF8 | ConvertFrom-Json
        foreach ($k in $EnvVars.Keys) {
            $old = $prev.env.$k
            if ([string]::IsNullOrEmpty($old)) { [Environment]::SetEnvironmentVariable($k, $null, 'User') }
            else { [Environment]::SetEnvironmentVariable($k, $old, 'User') }
            "Brought back $k = '$old'"
        }
        # Not deleted but renamed, so that the next switch-on remembers the first state again.
        Move-Item -LiteralPath $stateFile -Destination (Join-Path $dir ("privacy-state.undone-{0}.json" -f (Get-Date -Format 'yyyy-MM-dd_HHmmss')))
    } else { 'There is no privacy-state.json, the variables are not touched' }
    foreach ($f in $CodexFiles) {
        if (-not (Test-Path -LiteralPath $f)) { continue }
        $t = [IO.File]::ReadAllText($f)
        foreach ($m in $Marks) {
            $i = $t.IndexOf($m[0]); $j = $t.IndexOf($m[1])
            if ($i -ge 0 -and $j -gt $i) {
                $t = $t.Remove($i, $j + $m[1].Length - $i).TrimEnd() + "`n"
                [IO.File]::WriteAllText($f, $t, (New-Object Text.UTF8Encoding $false))
                "Codex: the block is taken out of $f"
            }
        }
    }
    'Done. Restart Orca, so that the agents get the former settings.'
    return
}

# --- turn on ---
$backup = Join-Path $dir '_backup'
New-Item -ItemType Directory -Force -Path $backup | Out-Null
if (-not $SkipEnv -and -not (Test-Path -LiteralPath $stateFile)) {   # only the very first state is remembered
    $prevEnv = [ordered]@{}
    foreach ($k in $EnvVars.Keys) { $prevEnv[$k] = [Environment]::GetEnvironmentVariable($k, 'User') }
    [pscustomobject]@{ saved = (Get-Date -Format s); env = $prevEnv } | ConvertTo-Json | Out-File -LiteralPath $stateFile -Encoding utf8
}
foreach ($k in $EnvVars.Keys) {
    if ($SkipEnv) { break }
    [Environment]::SetEnvironmentVariable($k, $EnvVars[$k], 'User')
    "Claude: $k = $($EnvVars[$k])"
}
$stamp = Get-Date -Format 'yyyy-MM-dd_HHmmss'
foreach ($f in $CodexFiles) {
    $st = Get-CodexStatus $f
    if ($st -ne 'ON (the default)') { "Codex $f : $st, skipped"; continue }
    Copy-Item -LiteralPath $f -Destination (Join-Path $backup ("{0}_{1}_{2}" -f (Split-Path -Leaf (Split-Path -Parent $f)), $stamp, 'config.toml'))
    $t = [IO.File]::ReadAllText($f)
    $sep = if ($t.EndsWith("`n")) { "`n" } else { "`n`n" }
    [IO.File]::AppendAllText($f, $sep + $Block + "`n", (New-Object Text.UTF8Encoding $false))
    "Codex: telemetry is off in $f (a copy is in _backup)"
}
'Done. Agents started after a restart get the new settings, restart Orca.'
