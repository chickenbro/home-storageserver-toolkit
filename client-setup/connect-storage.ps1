#Requires -Version 5.1
$ErrorActionPreference = 'Stop'
Write-Host '1. Production VPN'
Write-Host '2. Docker Lab (native SMB, optional port 445)'
Write-Host '3. Docker Lab (SMB test shell)'
$mode = Read-Host 'Select'
if ($mode -eq '3') { & "$PSScriptRoot\lab-client.ps1"; return }
if ($mode -eq '2') {
    $server = '127.0.0.1'
    $published = docker ps --filter 'label=com.docker.compose.project=storage-lab' --filter 'label=com.docker.compose.service=storage' --format '{{.Ports}}'
    if ($LASTEXITCODE -ne 0 -or $published -notmatch '127\.0\.0\.1:445->445/tcp') {
        throw 'Start lab with Windows port 445 override first, or use option 3.'
    }
} elseif ($mode -eq '1') {
    $server = '10.10.10.1'
$route = Get-NetRoute -AddressFamily IPv4 -DestinationPrefix "$server/32" -ErrorAction SilentlyContinue | Where-Object { $_.InterfaceAlias -notmatch 'Loopback' }
if (!$route) { throw 'Activate your WireGuard VPN first (storage-only /32 route missing).' }
} else { return }
if (!(Test-NetConnection $server -Port 445 -InformationLevel Quiet -WarningAction SilentlyContinue)) { throw 'Storage unavailable. Check VPN and contact administrator.' }
$project = (Read-Host 'Project share (PRJ001, FINANCE, LIBRARY)').ToUpperInvariant()
if ($project -notmatch '^(PRJ[0-9]{3,8}|FINANCE|LIBRARY)$') { throw 'Invalid project name.' }
$drive = (Read-Host 'Drive letter (default Z)').ToUpperInvariant()
if (!$drive) { $drive = 'Z' }
if ($drive -notmatch '^[D-Z]$') { throw 'Invalid drive letter.' }
$letter = "${drive}:"
if (Get-PSDrive -Name $drive -ErrorAction SilentlyContinue) { throw 'Drive already in use. Choose another or disconnect it first.' }
$user = Read-Host 'Samba username'
if ($user -notmatch '^[a-z][a-z0-9_]{0,23}$') { throw 'Invalid username.' }
$unc = "\\$server\$project"
& net.exe use $letter $unc '*' "/user:$user" '/persistent:no'
if ($LASTEXITCODE -ne 0) { throw 'Mapping failed. Check credentials, project access or conflicting SMB sessions.' }
Start-Process explorer.exe -ArgumentList "$letter\"
