#Requires -Version 5.1
$ErrorActionPreference = 'Stop'
if (!(Get-Command docker.exe -ErrorAction SilentlyContinue)) {
    throw 'Install Docker Desktop on this lab PC first.'
}
$container = docker ps --filter 'label=com.docker.compose.project=storage-lab' --filter 'label=com.docker.compose.service=storage' --format '{{.ID}}'
if ($LASTEXITCODE -ne 0 -or @($container).Count -ne 1 -or !$container) {
    throw 'Start Docker Lab (menu 1) on this PC first.'
}
$project = (Read-Host 'Project (PRJ001, FINANCE, LIBRARY)').ToUpperInvariant()
if ($project -notmatch '^(PRJ[0-9]{3,8}|FINANCE|LIBRARY)$') { throw 'Invalid project' }
$user = Read-Host 'Samba username'
if ($user -notmatch '^[a-z][a-z0-9_]{0,23}$') { throw 'Invalid username' }
Write-Host 'SMB shell: ls, get, put, mkdir, del, exit. Password is prompted.'
& docker exec -it $container smbclient "//127.0.0.1/$project" -U $user
if ($LASTEXITCODE -ne 0) { throw 'SMB test failed' }
