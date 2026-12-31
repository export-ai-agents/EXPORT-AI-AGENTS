# Add a password. The person types it in this window, the typing is not shown.
# The assistant may open the window with the name filled in, the command is in README.md.
param([string]$Name, [string]$VaultFile, [switch]$Window)
. (Join-Path $PSScriptRoot 'vault-common.ps1')
function Stop-Here([string]$Text, [int]$Code) {
    Write-Host $Text
    if ($Window) { Read-Host 'Press Enter to close the window' | Out-Null }
    exit $Code
}
try {
    Assert-VaultPlatform
    if ([Console]::IsInputRedirected) { throw 'Only the person types a password, in the window. Open "Add a password.cmd" with a double click.' }
    $path = Get-VaultPath $VaultFile
    Write-Host '=== Add a password ==='
    if ($Name) { Write-Host "Name: $Name" } else { $Name = Read-Host 'Name, for example Mail' }
    $Name = $Name.Trim()
    if (-not (Test-VaultName $Name)) { Stop-Here 'Name: 1 to 100 characters. Nothing is saved.' 3 }
    $replace = $false
    if (Find-VaultEntry $path $Name) {
        $replace = (Read-Host "The entry `"$Name`" exists already. Replace the password? (yes/no)").Trim().ToLower() -in 'yes', 'y', 'да', 'д'
        if (-not $replace) { Stop-Here 'Nothing is changed.' 2 }
    }
    $login = (Read-Host 'Login or email, not the password (to skip it, press Enter)').Trim()
    $secret = Read-Host 'Password (not shown while you type)' -AsSecureString
    if ($secret.Length -eq 0) { Stop-Here 'The password is empty. Nothing is saved.' 3 }
    $result = Set-VaultEntry -Path $path -Name $Name -Login $login -Secret $secret -Source 'human' -Replace:$replace
    if ($result -ne 'OK') { Stop-Here "The entry `"$Name`" has just appeared. Nothing is changed." 2 }
} catch { Stop-Here "Error: $($_.Exception.Message)" 1 }
Stop-Here "Done: `"$Name`" is saved and encrypted." 0
