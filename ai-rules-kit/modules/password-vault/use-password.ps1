# Запустить программу с паролем так, чтобы пароль не попал в чат, в команду и в вывод.
#   use-password.ps1 -Name "Сайт" -EnvVar SITE_TOKEN -Program python -ArgumentLine:"-I upload.py"
#   use-password.ps1 -Name "Сайт" -Stdin -Program tool.exe -ArgumentLine:"login --password-stdin"
# После -ArgumentLine нужно двоеточие. Кавычки внутри строки пиши как \". Сложную команду проще положить в файл-скрипт.
# Программа берёт пароль из переменной окружения или из стандартного ввода. В её выводе пароль заменяется на ***.
param(
    [Parameter(Mandatory)][string]$Name, [Parameter(Mandatory)][string]$Program, [string]$ArgumentLine = '',
    [string]$EnvVar, [switch]$Stdin, [ValidateRange(1, 3600)][int]$TimeoutSec = 300, [string]$VaultFile
)
. (Join-Path $PSScriptRoot 'vault-common.ps1')
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$process = $null
try {
    Assert-VaultPlatform
    if ([bool]$EnvVar -eq [bool]$Stdin) { throw 'Укажи одно: -EnvVar ИМЯ или -Stdin.' }
    if ($EnvVar -and $EnvVar -notmatch '^[A-Za-z_][A-Za-z0-9_]{0,63}$') { throw 'Имя переменной: латинские буквы, цифры и _.' }
    if ($EnvVar -and (Test-Path -LiteralPath "Env:$EnvVar")) { throw "Переменная $EnvVar уже занята. Выбери другое имя." }
    $entry = Find-VaultEntry (Get-VaultPath $VaultFile) $Name.Trim()
    if (-not $entry) { throw "Записи «$Name» нет. Список — list.ps1." }
    $plain = Get-VaultPlain $entry
    if ($ArgumentLine.Contains($plain)) { throw 'Пароль записан прямо в команде. Убери его: программа получит пароль сама.' }
    $info = New-Object Diagnostics.ProcessStartInfo($Program, $ArgumentLine)
    $info.UseShellExecute = $false; $info.CreateNoWindow = $true
    $info.RedirectStandardInput = $true; $info.RedirectStandardOutput = $true; $info.RedirectStandardError = $true
    $info.WorkingDirectory = (Get-Location).ProviderPath
    if ($EnvVar) { $info.EnvironmentVariables[$EnvVar] = $plain }
    $process = [Diagnostics.Process]::Start($info)
    $out = New-Object IO.MemoryStream; $err = New-Object IO.MemoryStream
    $reads = @($process.StandardOutput.BaseStream.CopyToAsync($out), $process.StandardError.BaseStream.CopyToAsync($err))
    if ($Stdin) {
        $bytes = [Text.Encoding]::UTF8.GetBytes($plain + "`n")
        try { $process.StandardInput.BaseStream.Write($bytes, 0, $bytes.Length); $process.StandardInput.BaseStream.Flush() } catch [IO.IOException] { }   # программа не стала читать ввод
    }
    try { $process.StandardInput.Close() } catch [IO.IOException] { }
    $finished = $process.WaitForExit($TimeoutSec * 1000)
    if (-not $finished) { & "$env:SystemRoot\System32\taskkill.exe" /T /F /PID $process.Id 2>&1 | Out-Null }
    $complete = [Threading.Tasks.Task]::WaitAll($reads, 5000)
    # Оборванный вывод может содержать часть пароля, а короткий пароль угадывается по месту замены.
    if (-not $finished) { Write-Output "Стоп: программа не закончила за $TimeoutSec с. Её вывод скрыт."; exit 124 }
    if (-not $complete) { Write-Output 'Вывод программы не закончился вместе с ней, поэтому скрыт.'; exit $process.ExitCode }
    if ($plain.Length -lt 8) { Write-Output "Пароль короче 8 символов, поэтому вывод скрыт. Код возврата: $($process.ExitCode)."; exit $process.ExitCode }
    $mask = Get-VaultMask $plain
    $plain = $null
    foreach ($pair in @(@($out, [Console]::OpenStandardOutput()), @($err, [Console]::OpenStandardError()))) {
        $bytes = Hide-VaultSecret $pair[0].ToArray() $mask
        $pair[1].Write($bytes, 0, $bytes.Length); $pair[1].Flush()
    }
    exit $process.ExitCode
} catch { Write-Output "Ошибка: $($_.Exception.Message)"; exit 1 }
