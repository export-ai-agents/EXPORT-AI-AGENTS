# Тест модуля на выдуманных значениях в отдельной временной папке. Настоящее хранилище не открывается.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
. (Join-Path $root 'vault-common.ps1')
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$work = Join-Path $env:TEMP ('ai-kit-vault-test-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $work | Out-Null
$file = Join-Path $work 'passwords.json'
$script:pass = 0; $script:fail = 0
function Check([string]$Title, [bool]$Ok) {
    if ($Ok) { $script:pass++; Write-Output "PASS  $Title" } else { $script:fail++; Write-Output "FAIL  $Title" }
}
function Run([string]$Script, [string[]]$Rest) {
    $ErrorActionPreference = 'Continue'
    $text = & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root $Script) @Rest 2>&1 | Out-String
    return [pscustomobject]@{ Text = $text; Code = $LASTEXITCODE }
}
function Secure([string]$Text) { $s = New-Object Security.SecureString; foreach ($c in $Text.ToCharArray()) { $s.AppendChar($c) }; return $s }
function State([string]$Path) { if (Test-Path -LiteralPath $Path) { (Get-Item -LiteralPath $Path).LastWriteTimeUtc.Ticks } else { 'нет' } }

$realBefore = State (Get-VaultPath '')
$fake = 'Fake "q" \ & Жук ' + [guid]::NewGuid().ToString('N')

$r = Run 'list.ps1' @('-VaultFile', $file)
Check 'пустое хранилище: 0 записей, файл не создан' ($r.Code -eq 0 -and $r.Text -match 'Всего записей: 0' -and -not (Test-Path -LiteralPath $file))
Check 'запись сохранена' ((Set-VaultEntry -Path $file -Name 'Проба' -Login 'user' -Secret (Secure $fake) -Source 'test') -eq 'OK')
Check 'пароль читается обратно без изменений' ((Get-VaultPlain (Find-VaultEntry $file 'проба')) -ceq $fake)
Check 'в файле нет открытого пароля' (-not [IO.File]::ReadAllText($file).Contains($fake.Substring($fake.Length - 32)))
Check 'повтор без замены отклонён' ((Set-VaultEntry -Path $file -Name 'Проба' -Login '' -Secret (Secure 'x') -Source 'test') -eq 'EXISTS')
$r = Run 'list.ps1' @('-VaultFile', $file)
Check 'список показывает название и логин, но не пароль' ($r.Text -match 'Проба \| логин: user' -and -not $r.Text.Contains($fake))

$r = Run 'new-password.ps1' @('-Name', 'Новый', '-VaultFile', $file)
$made = Get-VaultPlain (Find-VaultEntry $file 'Новый')
Check 'создан пароль из 16 символов всех видов и не показан' ($r.Code -eq 0 -and $made.Length -eq 16 -and $made -cmatch '[A-Z]' -and $made -cmatch '[a-z]' -and $made -match '\d' -and $made -match '[^A-Za-z0-9]' -and -not $r.Text.Contains($made))
$r = Run 'new-password.ps1' @('-Name', 'Новый', '-VaultFile', $file)
Check 'существующий пароль не заменяется' ($r.Code -eq 2 -and (Get-VaultPlain (Find-VaultEntry $file 'Новый')) -ceq $made)

$r = Run 'show.ps1' @('-Name', 'Проба', '-VaultFile', $file)
Check 'помощнику показ запрещён' ($r.Code -eq 4 -and -not $r.Text.Contains($fake))
$r = Run 'add.ps1' @('-Name', 'Чужой', '-VaultFile', $file)
Check 'помощник не может ввести пароль за человека' ($r.Code -eq 1 -and -not (Find-VaultEntry $file 'Чужой'))

$child = Join-Path $work 'child.ps1'
[IO.File]::WriteAllText($child, @'
param([string]$Hash, [string]$Mode)
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$v = if ($Mode -eq 'env') { $env:KIT_TEST_SECRET } else { [Console]::InputEncoding = [Text.UTF8Encoding]::new($false); [Console]::In.ReadLine() }
$h = [BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash([Text.Encoding]::UTF8.GetBytes($v)))
Write-Output "match=$($h -eq $Hash)"
Write-Output "raw=$v"
Write-Output ("b64=" + [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($v)))
Write-Output ("url=" + [Uri]::EscapeDataString($v))
[Console]::Error.WriteLine("err=$v")
exit 7
'@, (New-Object Text.UTF8Encoding $true))
$hash = [BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash([Text.Encoding]::UTF8.GetBytes($fake)))
$tail = $fake.Substring($fake.Length - 32)
$b64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($fake))
foreach ($mode in 'env', 'stdin') {
    $line = "-ArgumentLine:-NoProfile -ExecutionPolicy Bypass -File \`"$child\`" -Hash $hash -Mode $mode"
    $how = if ($mode -eq 'env') { @('-EnvVar', 'KIT_TEST_SECRET') } else { @('-Stdin') }
    $r = Run 'use-password.ps1' (@('-Name', 'Проба', '-VaultFile', $file, '-Program', 'powershell.exe', $line) + $how)
    Check "программа получила пароль ($mode), код возврата сохранён" ($r.Text -match 'match=True' -and $r.Code -eq 7)
    Check "в выводе пароля нет ($mode)" ($r.Text -match 'raw=\*\*\*' -and $r.Text -match 'err=\*\*\*' -and $r.Text -match 'b64=\*\*\*' -and -not $r.Text.Contains($tail) -and -not $r.Text.Contains($b64))
}
$r = Run 'use-password.ps1' @('-Name', 'Проба', '-VaultFile', $file, '-Program', 'powershell.exe', '-EnvVar', 'PATH')
Check 'занятая переменная не перезаписывается' ($r.Code -eq 1)
$r = Run 'use-password.ps1' @('-Name', 'Нет такой', '-VaultFile', $file, '-Program', 'powershell.exe', '-Stdin')
Check 'нет записи — понятная ошибка' ($r.Code -eq 1 -and $r.Text -match 'нет')
$r = Run 'use-password.ps1' @('-Name', 'Проба', '-VaultFile', $file, '-Program', 'powershell.exe', '-ArgumentLine:-NoProfile -Command Start-Sleep 60', '-Stdin', '-TimeoutSec', '2')
Check 'зависшая программа остановлена' ($r.Code -eq 124)

$pool = 'ABCabc019!@#$%^&*-_=+?<>"''\/ ;:.,~'.ToCharArray(); $rnd = New-Object Random 5; $leaks = 0
$utf = [Text.Encoding]::UTF8
foreach ($n in 1..60) {
    $s = -join (1..(8 + $n % 17) | ForEach-Object { $pool[$rnd.Next($pool.Length)] })
    $mask = Get-VaultMask $s
    $hex = [BitConverter]::ToString($utf.GetBytes($s)).Replace('-', '')
    foreach ($form in @($s, $s.Insert(4, "`r`n"), [Uri]::EscapeDataString($s).ToLowerInvariant(), $hex, $hex.ToLowerInvariant())) {
        foreach ($encoding in $utf, [Text.Encoding]::Unicode) {
            if ($encoding.GetString((Hide-VaultSecret $encoding.GetBytes("[$form]") $mask)).Contains($form)) { $leaks++ }
            if ((Hide-VaultSecret $encoding.GetBytes("[$form]") $mask).Length -gt 10) { $leaks++ }
        }
    }
    foreach ($login in 'u', 'us', 'use') {   # заголовок Basic: Base64 от «логин:пароль»
        $basic = [Convert]::ToBase64String($utf.GetBytes("${login}:$s"))
        $left = $utf.GetString((Hide-VaultSecret $utf.GetBytes($basic) $mask))
        if ($left -notmatch '\*\*\*' -or $left.Length -gt 14) { $leaks++ }
    }
}
Check '60 случайных паролей скрыты во всех обычных записях' ($leaks -eq 0)
$xml = 'Fake-12_x000D__x000A_</S><S S="Error">34-abcdef'
Check 'перенос строки в XML-ошибке PowerShell скрыт' ($utf.GetString((Hide-VaultSecret $utf.GetBytes($xml) (Get-VaultMask 'Fake-1234-abcdef'))) -ceq '***')
# Настоящая запись PowerShell, а не наша копия её правил.
$tricky = @('Fake_x9-abcdefgh', 'Fake_X0041_abcdefgh', ('Fake-' + [char]::ConvertFromUtf32(0x1F511) + '-abcdefgh'), 'Fake_x&<_x>"''-abcdefgh', "Fake`t_x-abcdefgh")
$open = @($tricky | Where-Object {
        $written = [Management.Automation.PSSerializer]::Serialize($_)
        $hidden = $utf.GetString((Hide-VaultSecret $utf.GetBytes($written) (Get-VaultMask $_)))
        -not $hidden.Contains('<S>***</S>')
    })
Check 'пароли с _x, эмодзи и знаками XML скрыты в записи PowerShell' ($open.Count -eq 0)
$inner = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes('Write-Error ("x" * 70 + $env:KIT_T)'))
# Вывод берём из файла: PowerShell иначе сам разбирает XML и прячет исходный вид.
$raw = Join-Path $work 'clixml.txt'
Start-Process powershell.exe -Wait -NoNewWindow -RedirectStandardError $raw -RedirectStandardOutput "$raw.out" -ArgumentList ("-NoProfile -ExecutionPolicy Bypass -File `"$root\use-password.ps1`" -Name Проба -VaultFile `"$file`" -Program powershell.exe -EnvVar KIT_T `"-ArgumentLine:-NoProfile -EncodedCommand $inner`"")
$seen = [IO.File]::ReadAllText($raw)
Check 'живая XML-ошибка без пароля' ($seen -match 'CLIXML' -and $seen -match '\*\*\*' -and -not ($seen -replace '_x000[DA]_|</S><S S="\w+">|[\r\n]').Contains($tail))
$text = $utf.GetBytes('Обычный вывод, 17470 строк')
Check 'обычный вывод не искажён' ($utf.GetString((Hide-VaultSecret $text (Get-VaultMask 'Fake-747-abc'))) -ceq 'Обычный вывод, 17470 строк')
Set-VaultEntry -Path $file -Name 'Код' -Login '' -Secret (Secure '747') -Source 'test' | Out-Null
$r = Run 'use-password.ps1' @('-Name', 'Код', '-VaultFile', $file, '-Program', 'powershell.exe', '-ArgumentLine:-NoProfile -Command (17000+470)', '-Stdin')
Check 'короткий пароль: вывод скрыт целиком' ($r.Code -eq 0 -and $r.Text -match 'вывод скрыт' -and $r.Text -notmatch '1\*|747')
$r = Run 'use-password.ps1' @('-Name', 'Проба', '-VaultFile', $file, '-Program', 'powershell.exe', '-ArgumentLine:-NoProfile -Command [Console]::Out.Write($env:KIT_T.Substring(0,40)); [Console]::Out.Flush(); Start-Sleep 60', '-EnvVar', 'KIT_T', '-TimeoutSec', '4')
Check 'по истечении времени часть пароля не видна' ($r.Code -eq 124 -and -not $r.Text.Contains('Fake'))
$message = ''; try { Set-VaultEntry -Path $file -Name 'Логин' -Login 'same-value' -Secret (Secure 'same-value') -Source 'test' | Out-Null } catch { $message = $_.Exception.Message }
Check 'пароль вместо логина не сохраняется' ($message -match 'совпадает')

$message = ''; try { Assert-VaultPlatform 'Unix' } catch { $message = $_.Exception.Message }
Check 'не Windows — честный отказ (имитация)' ($message -match 'только в Windows')
[IO.File]::WriteAllText($file, '{broken')
$message = ''; try { Set-VaultEntry -Path $file -Name 'После' -Login '' -Secret (Secure 'x') -Source 'test' | Out-Null } catch { $message = $_.Exception.Message }
Check 'повреждённый файл не перезаписан' ($message -match 'повреждён' -and [IO.File]::ReadAllText($file) -eq '{broken')
Check 'настоящее хранилище не изменилось' ((State (Get-VaultPath '')) -eq $realBefore)
Write-Output "ИТОГ: PASS $script:pass, FAIL $script:fail. Пробная папка: $work"
exit [int]($script:fail -gt 0)
