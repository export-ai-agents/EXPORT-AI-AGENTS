#Requires -Version 5.1
# Тест privacy.ps1 на КОПИЯХ config.toml Codex. Переменные Windows не трогаются (-SkipEnv).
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
# Есть настоящий config.toml Codex — тест идёт на его копии; нет — на учебном файле.
if ($hasReal) { Copy-Item -LiteralPath $real -Destination $a }
else { [IO.File]::WriteAllText($a, "model = `"x`"`n`n[tui]`nfoo = 1`n", (New-Object Text.UTF8Encoding $false)) }
# Если защита уже включена на этом ПК — убираем наш блок из КОПИИ, чтобы тест начинал с исходного вида.
$ta = [IO.File]::ReadAllText($a)
$ta = [regex]::Replace($ta, '(?s)\r?\n*# >>> Выключение Claude Orca.*?# <<< Выключение Claude Orca\r?\n?', '')
[IO.File]::WriteAllText($a, $ta.TrimEnd() + "`n", (New-Object Text.UTF8Encoding $false))
[IO.File]::WriteAllText($b, "model = `"x`"`n[tui]`nfoo = 1", (New-Object Text.UTF8Encoding $false))   # без перевода строки в конце
$origA = [IO.File]::ReadAllBytes($a)

& python -I $chk $a expect_default | Out-Null; Check 'копия: исходно разбирается, своих [analytics]/[feedback] нет' ($LASTEXITCODE -eq 0)

& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $ps -SkipEnv -CodexFiles "$a,$b" | Out-Null
# -File передаёт массив одной строкой — проверим, что скрипт это учёл
$txtA = [IO.File]::ReadAllText($a)
Check 'блок добавлен в первый файл' ($txtA.Contains('>>> Выключение Claude Orca'))
& python -I $chk $a expect_off; Check 'TOML разбирается, analytics/feedback = false' ($LASTEXITCODE -eq 0)
& python -I $chk $b expect_off; Check 'файл без перевода строки в конце — тоже корректно' ($LASTEXITCODE -eq 0)

& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $ps -SkipEnv -CodexFiles "$a,$b" | Out-Null
$cnt = ([regex]::Matches([IO.File]::ReadAllText($a), '>>> Выключение Claude Orca')).Count
Check 'повторный запуск не дублирует блок' ($cnt -eq 1)

& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $ps -SkipEnv -Undo -CodexFiles "$a,$b" | Out-Null
& python -I $chk $a expect_default; Check 'после -Undo телеметрия снова по умолчанию' ($LASTEXITCODE -eq 0)
$afterA = [IO.File]::ReadAllText($a); $origTxt = [Text.Encoding]::UTF8.GetString($origA)
Check 'после -Undo текст совпадает с исходным (без учёта хвостовых пустых строк)' ($afterA.TrimEnd() -eq $origTxt.TrimEnd())
if ($hasReal) { Check 'реальный config.toml не изменён тестом' ((Get-FileHash -LiteralPath $real).Hash -eq $realHash) }
$c = Join-Path $tmp "ownfb-$run.toml"
[IO.File]::WriteAllText($c, "model = `"x`"`n[feedback]`nenabled = true`n", (New-Object Text.UTF8Encoding $false))
$d2 = Join-Path $tmp "dotted-$run.toml"
[IO.File]::WriteAllText($d2, "analytics.enabled = true`n[tui]`nfoo = 1`n", (New-Object Text.UTF8Encoding $false))
$hc = (Get-FileHash -LiteralPath $c).Hash; $hd = (Get-FileHash -LiteralPath $d2).Hash
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $ps -SkipEnv -CodexFiles "$c,$d2" | Out-Null
Check 'свой [feedback] — файл не тронут' ((Get-FileHash -LiteralPath $c).Hash -eq $hc)
Check 'точечный analytics.enabled — файл не тронут' ((Get-FileHash -LiteralPath $d2).Hash -eq $hd)
Write-Output "ИТОГ: PASS $pass, FAIL $fail"
if ($fail -gt 0) { exit 1 }
