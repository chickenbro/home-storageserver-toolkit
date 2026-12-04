#Requires -Version 5.1
$ErrorActionPreference = 'Stop'
$server = '10.10.10.1'
$route = Get-NetRoute -AddressFamily IPv4 -DestinationPrefix "$server/32" -ErrorAction SilentlyContinue | Where-Object { $_.InterfaceAlias -notmatch 'Loopback' }
if (!$route) { throw 'Activate your WireGuard VPN first (storage-only /32 route missing).' }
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
