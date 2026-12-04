#Requires -Version 5.1
param(
    [string]$Project = '',
    [string]$User = '',
    [string]$Password = '',
    [string]$SmbCommand = ''
)
$ErrorActionPreference = 'Stop'
if (!(Get-Command docker -ErrorAction SilentlyContinue)) {
    throw 'Install Docker Desktop on this lab PC first.'
}
$labProject = if ($env:LAB_PROJECT_NAME) { $env:LAB_PROJECT_NAME } else { 'storage-lab' }
$container = @(docker ps --filter "label=com.docker.compose.project=$labProject" --filter 'label=com.docker.compose.service=storage' --format '{{.ID}}' | Where-Object { $_ })
if ($LASTEXITCODE -ne 0 -or $container.Count -ne 1) {
    throw 'Start Docker Lab (menu 1) on this PC first.'
}
$cid = $container[0].Trim()
if (!$Project) {
    $projs = @(docker exec $cid python3 -c 'import json,pathlib; p=pathlib.Path("/var/lib/toolkit/state.json"); d=json.loads(p.read_text()) if p.exists() else {}; print("\n".join(d.get("projects",[])))' | Where-Object { $_ })
    for ($i = 0; $i -lt $projs.Count; $i++) {
        Write-Host ("{0}. {1}" -f ($i + 1), $projs[$i])
    }
    $rawProj = (Read-Host 'Select project number or ID (PRJ001, FINANCE, LIBRARY; 0 cancel)').Trim()
    if ($rawProj -eq '0' -or !$rawProj) { return }
    if ($rawProj -match '^[1-9][0-9]*$' -and [int]$rawProj -le $projs.Count) {
        $Project = $projs[[int]$rawProj - 1]
    }
    else {
        $Project = $rawProj.ToUpperInvariant()
    }
}
else {
    $Project = $Project.ToUpperInvariant()
}
if ($Project -notmatch '^(PRJ[0-9]{3,8}|FINANCE|LIBRARY)$') {
    throw 'Invalid project'
}
if (!$User) {
    $users = @(docker exec $cid python3 -c 'import json,pathlib; p=pathlib.Path("/var/lib/toolkit/state.json"); d=json.loads(p.read_text()) if p.exists() else {}; print("\n".join(sorted(d.get("users",{}))))' | Where-Object { $_ })
    for ($i = 0; $i -lt $users.Count; $i++) {
        Write-Host ("{0}. {1}" -f ($i + 1), $users[$i])
    }
    $rawUser = (Read-Host 'Select user number or Samba username (0 cancel)').Trim()
    if ($rawUser -eq '0' -or !$rawUser) { return }
    if ($rawUser -match '^[1-9][0-9]*$' -and [int]$rawUser -le $users.Count) {
        $User = $users[[int]$rawUser - 1]
    }
    else {
        $User = $rawUser
    }
}
if ($User -notmatch '^[a-z][a-z0-9_]{0,23}$') {
    throw 'Invalid username'
}
if ($SmbCommand) {
    $auth = if ($Password) { "$User%$Password" } else { $User }
    & docker exec $cid smbclient "//127.0.0.1/$Project" -U $auth -c $SmbCommand
}
else {
    Write-Host 'SMB shell: ls, get, put, mkdir, del, exit. Password is prompted.'
    & docker exec -it $cid smbclient "//127.0.0.1/$Project" -U $User
}
if ($LASTEXITCODE -ne 0) {
    throw 'SMB test failed'
}
