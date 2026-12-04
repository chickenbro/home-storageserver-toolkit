#Requires -Version 5.1
$ErrorActionPreference = 'Stop'
Write-Host '1. Production VPN (10.10.10.1)'
Write-Host '2. Docker Lab (native SMB, localhost port 445)'
Write-Host '3. Docker Lab (SMB test shell fallback)'
Write-Host '0. Exit'
$mode = (Read-Host 'Select (0 exit)').Trim()
if ($mode -eq '0' -or !$mode) { return }
if ($mode -eq '3') {
    & "$PSScriptRoot\lab-client.ps1"
    return
}
if ($mode -eq '2') {
    if (!(Get-Command docker -ErrorAction SilentlyContinue)) {
        throw 'Install Docker Desktop first, or use option 1 for Production.'
    }
    $server = '127.0.0.1'
    $labProject = if ($env:LAB_PROJECT_NAME) { $env:LAB_PROJECT_NAME } else { 'storage-lab' }
    $published = docker ps --filter "label=com.docker.compose.project=$labProject" --filter 'label=com.docker.compose.service=storage' --format '{{.Ports}}'
    if ($LASTEXITCODE -ne 0 -or ($published -join "`n") -notmatch '127\.0\.0\.1:445->445/tcp') {
        throw 'Start lab with Windows port 445 override (menu 11) first, or use option 3.'
    }
}
elseif ($mode -eq '1') {
    $server = '10.10.10.1'
    $route = Get-NetRoute -AddressFamily IPv4 -DestinationPrefix "$server/32" -ErrorAction SilentlyContinue | Where-Object { $_.InterfaceAlias -notmatch 'Loopback' }
    if (!$route) {
        throw 'Activate your WireGuard VPN first (storage-only /32 route missing).'
    }
}
else {
    throw 'Invalid selection.'
}
if (!(Test-NetConnection $server -Port 445 -InformationLevel Quiet -WarningAction SilentlyContinue)) {
    if ($mode -eq '1') {
        throw 'Storage unavailable. Check VPN and contact administrator.'
    }
    throw 'Local SMB port 445 unavailable. Check Docker Lab (menu 11) or use option 3.'
}
Write-Host '1. Standard project (PRJ001..PRJ99999999)'
Write-Host '2. FINANCE'
Write-Host '3. LIBRARY'
$rawProject = (Read-Host 'Select number or project share (PRJ001, FINANCE, LIBRARY; 0 cancel)').Trim().ToUpperInvariant()
if ($rawProject -eq '0' -or !$rawProject) { return }
if ($rawProject -eq '1') {
    $sub = (Read-Host 'Enter project number (e.g. 1 -> PRJ001) or ID (PRJ001)').Trim().ToUpperInvariant()
    if ($sub -match '^[1-9][0-9]{0,7}$') {
        $project = ('PRJ{0:D3}' -f [int]$sub)
    }
    else {
        $project = $sub
    }
}
elseif ($rawProject -eq '2') {
    $project = 'FINANCE'
}
elseif ($rawProject -eq '3') {
    $project = 'LIBRARY'
}
else {
    $project = $rawProject
}
if ($project -notmatch '^(PRJ[0-9]{3,8}|FINANCE|LIBRARY)$') {
    throw 'Invalid project name.'
}
$drive = (Read-Host 'Drive letter (default Z)').Trim().ToUpperInvariant()
if (!$drive) { $drive = 'Z' }
if ($drive -notmatch '^[D-Z]$') {
    throw 'Invalid drive letter.'
}
$letter = "${drive}:"
if (Get-PSDrive -Name $drive -ErrorAction SilentlyContinue) {
    throw 'Drive already in use. Choose another or disconnect it first.'
}
$unc = "\\$server\$project"
$existingSession = $false
if (Get-Command Get-SmbMapping -ErrorAction SilentlyContinue) {
    $existingSession = [bool](Get-SmbMapping -ErrorAction SilentlyContinue | Where-Object { $_.RemotePath -like "\\$server\*" })
}
else {
    $netUseOut = & net.exe use 2>$null
    if ($LASTEXITCODE -eq 0 -and ($netUseOut -join "`n") -match ([regex]::Escape("\\$server\"))) {
        $existingSession = $true
    }
}
if ($existingSession) {
    & net.exe use $letter $unc '/persistent:no'
    if ($LASTEXITCODE -ne 0) {
        throw 'Mapping failed under existing SMB session. Check project access or disconnect conflicting sessions first.'
    }
}
else {
    $user = (Read-Host 'Samba username').Trim()
    if ($user -notmatch '^[a-z][a-z0-9_]{0,23}$') {
        throw 'Invalid username.'
    }
    & net.exe use $letter $unc '*' "/user:$user" '/persistent:no'
    if ($LASTEXITCODE -ne 0) {
        throw 'Mapping failed. Check credentials, project access or conflicting SMB sessions.'
    }
}
Start-Process explorer.exe -ArgumentList "$letter\"
