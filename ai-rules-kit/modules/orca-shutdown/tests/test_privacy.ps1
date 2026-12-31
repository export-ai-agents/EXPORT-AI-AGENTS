#Requires -Version 5.1
# Test of privacy.ps1 on COPIES of config.toml of Codex. The variables of Windows are not touched (-SkipEnv).
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$ps = Join-Path $root 'privacy.ps1'
$chk = Join-Path $PSScriptRoot 'check_toml.py'
$tmp = Join-Path $PSScriptRoot '_tmp'
New-Item -ItemType Directory -Force -Path $tmp | Out-Null
$pass = 0; $fail = 0
function Check([string]$Name, [bool]$Ok) {
    if ($Ok) { $script:pass++; Write-Output "PASS  $Name" } else { $script:fail++; Write-Output "FAIL  $Name" }
}
$run = Get-Date -Format 'yyyyMMdd-HHmmss'
$real = Join-Path $env:USERPROFILE '.codex\config.toml'
$hasReal = Test-Path -LiteralPath $real
$realHash = if ($hasReal) { (Get-FileHash -LiteralPath $real).Hash } else { '' }
$a = Join-Path $tmp "codex-$run.toml"
$b = Join-Path $tmp "noeol-$run.toml"
# There is a real config.toml of Codex: the test runs on its copy; there is none: on a training file.
if ($hasReal) { Copy-Item -LiteralPath $real -Destination $a }
else { [IO.File]::WriteAllText($a, "model = `"x`"`n`n[tui]`nfoo = 1`n", (New-Object Text.UTF8Encoding $false)) }
# If the protection is on already on this PC, our block is taken out of the COPY, so that the test begins with the first form.
$ta = [IO.File]::ReadAllText($a)
$ta = [regex]::Replace($ta, '(?s)\r?\n*# >>> (?:Shutdown|Выключение) Claude Orca.*?# <<< (?:Shutdown|Выключение) Claude Orca\r?\n?', '')
[IO.File]::WriteAllText($a, $ta.TrimEnd() + "`n", (New-Object Text.UTF8Encoding $false))
[IO.File]::WriteAllText($b, "model = `"x`"`n[tui]`nfoo = 1", (New-Object Text.UTF8Encoding $false))   # without a line break at the end
$origA = [IO.File]::ReadAllBytes($a)

& python -I $chk $a expect_default | Out-Null; Check 'the copy: can be read at first, no [analytics]/[feedback] of its own' ($LASTEXITCODE -eq 0)

& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $ps -SkipEnv -CodexFiles "$a,$b" | Out-Null
# -File passes an array as one line, check that the script takes it into account
$txtA = [IO.File]::ReadAllText($a)
Check 'the block is added to the first file' ($txtA.Contains('>>> Shutdown Claude Orca'))
& python -I $chk $a expect_off; Check 'TOML can be read, analytics/feedback = false' ($LASTEXITCODE -eq 0)
& python -I $chk $b expect_off; Check 'a file without a line break at the end is correct too' ($LASTEXITCODE -eq 0)

& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $ps -SkipEnv -CodexFiles "$a,$b" | Out-Null
$cnt = ([regex]::Matches([IO.File]::ReadAllText($a), '>>> Shutdown Claude Orca')).Count
Check 'a second run does not double the block' ($cnt -eq 1)

& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $ps -SkipEnv -Undo -CodexFiles "$a,$b" | Out-Null
& python -I $chk $a expect_default; Check 'after -Undo the telemetry is at the default again' ($LASTEXITCODE -eq 0)
$afterA = [IO.File]::ReadAllText($a); $origTxt = [Text.Encoding]::UTF8.GetString($origA)
Check 'after -Undo the text is the same as the first one (without empty lines at the end)' ($afterA.TrimEnd() -eq $origTxt.TrimEnd())
if ($hasReal) { Check 'the test did not change the real config.toml' ((Get-FileHash -LiteralPath $real).Hash -eq $realHash) }
$c = Join-Path $tmp "ownfb-$run.toml"
[IO.File]::WriteAllText($c, "model = `"x`"`n[feedback]`nenabled = true`n", (New-Object Text.UTF8Encoding $false))
$d2 = Join-Path $tmp "dotted-$run.toml"
[IO.File]::WriteAllText($d2, "analytics.enabled = true`n[tui]`nfoo = 1`n", (New-Object Text.UTF8Encoding $false))
$hc = (Get-FileHash -LiteralPath $c).Hash; $hd = (Get-FileHash -LiteralPath $d2).Hash
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $ps -SkipEnv -CodexFiles "$c,$d2" | Out-Null
Check 'a [feedback] of its own: the file is not touched' ((Get-FileHash -LiteralPath $c).Hash -eq $hc)
Check 'a dotted analytics.enabled: the file is not touched' ((Get-FileHash -LiteralPath $d2).Hash -eq $hd)
$old = Join-Path $tmp "oldmarks-$run.toml"
[IO.File]::WriteAllText($old, "model = `"x`"`n`n# >>> Выключение Claude Orca: телеметрия выкл`n[analytics]`nenabled = false`n`n[feedback]`nenabled = false`n# <<< Выключение Claude Orca`n", (New-Object Text.UTF8Encoding $false))
$ho = (Get-FileHash -LiteralPath $old).Hash
& powershell -NoProfile -ExecutionPolicy Bypass -File $ps -SkipEnv -CodexFiles $old | Out-Null
Check 'a block with the former Russian marks is recognized, no second one' ((Get-FileHash -LiteralPath $old).Hash -eq $ho)
& powershell -NoProfile -ExecutionPolicy Bypass -File $ps -SkipEnv -Undo -CodexFiles $old | Out-Null
Check 'a block with the former Russian marks is taken out by -Undo' ([IO.File]::ReadAllText($old).Trim() -eq 'model = "x"')
Write-Output "RESULT: PASS $pass, FAIL $fail"
if ($fail -gt 0) { exit 1 }
