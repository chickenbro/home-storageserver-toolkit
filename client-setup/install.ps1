#Requires -Version 5.1
$ErrorActionPreference = 'Stop'
Write-Host '1. Production (install WireGuard)'
Write-Host '2. Docker Lab (no VPN)'
$mode = Read-Host 'Select'
if ($mode -eq '2') {
    if (!(Get-Command docker.exe -ErrorAction SilentlyContinue)) { throw 'Install Docker Desktop first.' }
    Write-Host 'Run connect-storage.cmd and select Lab mode.'
    return
}
if ($mode -ne '1') { return }
if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
 Start-Process powershell.exe -Verb RunAs -ArgumentList ('-NoProfile -ExecutionPolicy Bypass -File "' + $PSCommandPath + '"')
 exit
}
$wg = Join-Path $env:ProgramFiles 'WireGuard\wireguard.exe'
if (!(Test-Path $wg)) {
 if (!(Get-Command winget.exe -ErrorAction SilentlyContinue)) { throw 'Install Microsoft App Installer first, or WireGuard from https://www.wireguard.com/install/ and rerun.' }
 winget install --id WireGuard.WireGuard --exact --source winget --accept-package-agreements --accept-source-agreements
 if ($LASTEXITCODE -ne 0 -or !(Test-Path $wg)) { throw 'WireGuard installation failed.' }
}
Write-Host 'WireGuard installed. Windows SMB client is built in.'
Write-Host 'Import your individual VPN configuration in WireGuard. Activate it before running connect-storage.cmd.'
Start-Process $wg
