# Starts a program with a password so that the password does not get into the chat, the command or the output.
#   use-password.ps1 -Name "Website" -EnvVar SITE_TOKEN -Program python -ArgumentLine:"-I upload.py"
#   use-password.ps1 -Name "Website" -Stdin -Program tool.exe -ArgumentLine:"login --password-stdin"
# A colon is needed after -ArgumentLine. Write quotes inside the line as \". A complicated command is easier to put into a script file.
# The program takes the password from an environment variable or the standard input. In its output the password is replaced with ***.
param(
    [Parameter(Mandatory)][string]$Name, [Parameter(Mandatory)][string]$Program, [string]$ArgumentLine = '',
    [string]$EnvVar, [switch]$Stdin, [ValidateRange(1, 3600)][int]$TimeoutSec = 300, [string]$VaultFile
)
. (Join-Path $PSScriptRoot 'vault-common.ps1')
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$process = $null
try {
    Assert-VaultPlatform
    if ([bool]$EnvVar -eq [bool]$Stdin) { throw 'Give one of them: -EnvVar NAME or -Stdin.' }
    if ($EnvVar -and $EnvVar -notmatch '^[A-Za-z_][A-Za-z0-9_]{0,63}$') { throw 'Name of the variable: Latin letters, digits and _.' }
    if ($EnvVar -and (Test-Path -LiteralPath "Env:$EnvVar")) { throw "The variable $EnvVar is taken already. Choose another name." }
    $entry = Find-VaultEntry (Get-VaultPath $VaultFile) $Name.Trim()
    if (-not $entry) { throw "There is no entry `"$Name`". The list is — list.ps1." }
    $plain = Get-VaultPlain $entry
    if ($ArgumentLine.Contains($plain)) { throw 'The password is written right in the command. Take it out: the program gets the password by itself.' }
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
        try { $process.StandardInput.BaseStream.Write($bytes, 0, $bytes.Length); $process.StandardInput.BaseStream.Flush() } catch [IO.IOException] { }   # the program did not read the input
    }
    try { $process.StandardInput.Close() } catch [IO.IOException] { }
    $finished = $process.WaitForExit($TimeoutSec * 1000)
    if (-not $finished) { & "$env:SystemRoot\System32\taskkill.exe" /T /F /PID $process.Id 2>&1 | Out-Null }
    $complete = [Threading.Tasks.Task]::WaitAll($reads, 5000)
    # A broken off output may hold a part of the password, and a short password can be guessed by the place of the replacement.
    if (-not $finished) { Write-Output "Stop: the program did not finish in $TimeoutSec s. Its output is hidden."; exit 124 }
    if (-not $complete) { Write-Output 'The output of the program did not end together with it, so it is hidden.'; exit $process.ExitCode }
    if ($plain.Length -lt 8) { Write-Output "The password is shorter than 8 characters, so the output is hidden. Exit code: $($process.ExitCode)."; exit $process.ExitCode }
    $mask = Get-VaultMask $plain
    $plain = $null
    foreach ($pair in @(@($out, [Console]::OpenStandardOutput()), @($err, [Console]::OpenStandardError()))) {
        $bytes = Hide-VaultSecret $pair[0].ToArray() $mask
        $pair[1].Write($bytes, 0, $bytes.Length); $pair[1].Flush()
    }
    exit $process.ExitCode
} catch { Write-Output "Error: $($_.Exception.Message)"; exit 1 }
