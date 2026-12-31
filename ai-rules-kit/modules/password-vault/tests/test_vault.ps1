# Test of the module with invented values in a temporary folder of its own. The real vault is not opened.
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
function State([string]$Path) { if (Test-Path -LiteralPath $Path) { (Get-Item -LiteralPath $Path).LastWriteTimeUtc.Ticks } else { 'none' } }

$realBefore = State (Get-VaultPath '')
$fake = 'Fake "q" \ & 日本 é ' + [guid]::NewGuid().ToString('N')

$r = Run 'list.ps1' @('-VaultFile', $file)
Check 'empty vault: 0 entries, no file is made' ($r.Code -eq 0 -and $r.Text -match 'Entries in all: 0' -and -not (Test-Path -LiteralPath $file))
Check 'the entry is saved' ((Set-VaultEntry -Path $file -Name 'Pröbe' -Login 'user' -Secret (Secure $fake) -Source 'test') -eq 'OK')
Check 'the password is read back unchanged' ((Get-VaultPlain (Find-VaultEntry $file 'PRÖBE')) -ceq $fake)
Check 'no open password in the file' (-not [IO.File]::ReadAllText($file).Contains($fake.Substring($fake.Length - 32)))
Check 'a repeat without a replacement is refused' ((Set-VaultEntry -Path $file -Name 'Pröbe' -Login '' -Secret (Secure 'x') -Source 'test') -eq 'EXISTS')
$r = Run 'list.ps1' @('-VaultFile', $file)
Check 'the list shows the name and the login, not the password' ($r.Text -match 'Pröbe \| login: user' -and -not $r.Text.Contains($fake))

$r = Run 'new-password.ps1' @('-Name', 'Neü', '-VaultFile', $file)
$made = Get-VaultPlain (Find-VaultEntry $file 'Neü')
Check 'a password of 16 characters of all kinds is made and not shown' ($r.Code -eq 0 -and $made.Length -eq 16 -and $made -cmatch '[A-Z]' -and $made -cmatch '[a-z]' -and $made -match '\d' -and $made -match '[^A-Za-z0-9]' -and -not $r.Text.Contains($made))
$r = Run 'new-password.ps1' @('-Name', 'Neü', '-VaultFile', $file)
Check 'a password that exists is not replaced' ($r.Code -eq 2 -and (Get-VaultPlain (Find-VaultEntry $file 'Neü')) -ceq $made)

$r = Run 'show.ps1' @('-Name', 'Pröbe', '-VaultFile', $file)
Check 'the assistant may not show a password' ($r.Code -eq 4 -and -not $r.Text.Contains($fake))
$r = Run 'add.ps1' @('-Name', 'Other', '-VaultFile', $file)
Check 'the assistant cannot type a password for the person' ($r.Code -eq 1 -and -not (Find-VaultEntry $file 'Other'))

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
    $r = Run 'use-password.ps1' (@('-Name', 'Pröbe', '-VaultFile', $file, '-Program', 'powershell.exe', $line) + $how)
    Check "the program got the password ($mode), the exit code is kept" ($r.Text -match 'match=True' -and $r.Code -eq 7)
    Check "no password in the output ($mode)" ($r.Text -match 'raw=\*\*\*' -and $r.Text -match 'err=\*\*\*' -and $r.Text -match 'b64=\*\*\*' -and -not $r.Text.Contains($tail) -and -not $r.Text.Contains($b64))
}
$r = Run 'use-password.ps1' @('-Name', 'Pröbe', '-VaultFile', $file, '-Program', 'powershell.exe', '-EnvVar', 'PATH')
Check 'a variable that is taken is not overwritten' ($r.Code -eq 1)
$r = Run 'use-password.ps1' @('-Name', 'No such', '-VaultFile', $file, '-Program', 'powershell.exe', '-Stdin')
Check 'no entry: a clear error' ($r.Code -eq 1 -and $r.Text -match 'There is no entry')
$r = Run 'use-password.ps1' @('-Name', 'Pröbe', '-VaultFile', $file, '-Program', 'powershell.exe', '-ArgumentLine:-NoProfile -Command Start-Sleep 60', '-Stdin', '-TimeoutSec', '2')
Check 'a program that hangs is stopped' ($r.Code -eq 124)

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
    foreach ($login in 'u', 'us', 'use') {   # the Basic header: Base64 of "login:password"
        $basic = [Convert]::ToBase64String($utf.GetBytes("${login}:$s"))
        $left = $utf.GetString((Hide-VaultSecret $utf.GetBytes($basic) $mask))
        if ($left -notmatch '\*\*\*' -or $left.Length -gt 14) { $leaks++ }
    }
}
Check '60 random passwords are hidden in all usual forms' ($leaks -eq 0)
$xml = 'Fake-12_x000D__x000A_</S><S S="Error">34-abcdef'
Check 'a line break in an XML error of PowerShell is hidden' ($utf.GetString((Hide-VaultSecret $utf.GetBytes($xml) (Get-VaultMask 'Fake-1234-abcdef'))) -ceq '***')
# What PowerShell really writes, not our copy of its rules.
$tricky = @('Fake_x9-abcdefgh', 'Fake_X0041_abcdefgh', ('Fake-' + [char]::ConvertFromUtf32(0x1F511) + '-abcdefgh'), 'Fake_x&<_x>"''-abcdefgh', "Fake`t_x-abcdefgh")
$open = @($tricky | Where-Object {
        $written = [Management.Automation.PSSerializer]::Serialize($_)
        $hidden = $utf.GetString((Hide-VaultSecret $utf.GetBytes($written) (Get-VaultMask $_)))
        -not $hidden.Contains('<S>***</S>')
    })
Check 'passwords with _x, emoji and XML characters are hidden in what is written by PowerShell' ($open.Count -eq 0)
$inner = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes('Write-Error ("x" * 70 + $env:KIT_T)'))
# The output is taken from a file: otherwise PowerShell takes the XML apart itself and hides how it looked.
$raw = Join-Path $work 'clixml.txt'
Start-Process powershell.exe -Wait -NoNewWindow -RedirectStandardError $raw -RedirectStandardOutput "$raw.out" -ArgumentList ("-NoProfile -ExecutionPolicy Bypass -File `"$root\use-password.ps1`" -Name Pröbe -VaultFile `"$file`" -Program powershell.exe -EnvVar KIT_T `"-ArgumentLine:-NoProfile -EncodedCommand $inner`"")
$seen = [IO.File]::ReadAllText($raw)
Check 'a live XML error without the password' ($seen -match 'CLIXML' -and $seen -match '\*\*\*' -and -not ($seen -replace '_x000[DA]_|</S><S S="\w+">|[\r\n]').Contains($tail))
$text = $utf.GetBytes('Usual output é, 17470 lines')
Check 'usual output is not distorted' ($utf.GetString((Hide-VaultSecret $text (Get-VaultMask 'Fake-747-abc'))) -ceq 'Usual output é, 17470 lines')
Set-VaultEntry -Path $file -Name 'Code' -Login '' -Secret (Secure '747') -Source 'test' | Out-Null
$r = Run 'use-password.ps1' @('-Name', 'Code', '-VaultFile', $file, '-Program', 'powershell.exe', '-ArgumentLine:-NoProfile -Command (17000+470)', '-Stdin')
Check 'short password: the whole output is hidden' ($r.Code -eq 0 -and $r.Text -match 'output is hidden' -and $r.Text -notmatch '1\*|747')
$r = Run 'use-password.ps1' @('-Name', 'Pröbe', '-VaultFile', $file, '-Program', 'powershell.exe', '-ArgumentLine:-NoProfile -Command [Console]::Out.Write($env:KIT_T.Substring(0,40)); [Console]::Out.Flush(); Start-Sleep 60', '-EnvVar', 'KIT_T', '-TimeoutSec', '4')
Check 'when the time is over no part of the password is seen' ($r.Code -eq 124 -and -not $r.Text.Contains('Fake'))
$message = ''; try { Set-VaultEntry -Path $file -Name 'Login' -Login 'same-value' -Secret (Secure 'same-value') -Source 'test' | Out-Null } catch { $message = $_.Exception.Message }
Check 'a password instead of the login is not saved' ($message -match 'same as the password')

$message = ''; try { Assert-VaultPlatform 'Unix' } catch { $message = $_.Exception.Message }
Check 'not Windows: an honest refusal (imitated)' ($message -match 'only in Windows')
[IO.File]::WriteAllText($file, '{broken')
$message = ''; try { Set-VaultEntry -Path $file -Name 'After' -Login '' -Secret (Secure 'x') -Source 'test' | Out-Null } catch { $message = $_.Exception.Message }
Check 'a damaged file is not overwritten' ($message -match 'damaged' -and [IO.File]::ReadAllText($file) -eq '{broken')
Check 'the real vault did not change' ((State (Get-VaultPath '')) -eq $realBefore)
Write-Output "RESULT: PASS $script:pass, FAIL $script:fail. Trial folder: $work"
exit [int]($script:fail -gt 0)
