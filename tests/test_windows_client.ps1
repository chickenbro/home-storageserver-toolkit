#Requires -Version 5.1
$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$clientDir = Join-Path $repoRoot 'client-setup'

# 1. Parse all PowerShell scripts via AST Parser
Get-ChildItem $clientDir -Filter *.ps1 | ForEach-Object {
    $tokens = $null
    $errors = $null
    [void][System.Management.Automation.Language.Parser]::ParseFile($_.FullName, [ref]$tokens, [ref]$errors)
    if ($errors.Count) {
        throw ("Syntax error in $($_.Name):`n" + ($errors | Out-String))
    }
    Write-Host "PASS AST syntax: $($_.Name)"
}

# 2. Test install.ps1 Mode 2 (Docker Lab — no VPN, no elevation)
$global:inputs = [System.Collections.Generic.Queue[string]]::new([string[]]@('2'))
function global:Read-Host { $global:inputs.Dequeue() }
function global:docker { 'Docker version 27.0' }
& (Join-Path $clientDir 'install.ps1')
Write-Host 'PASS install.ps1 Mode 2 (Docker Lab without VPN/UAC)'

# 3. Test connect-storage.ps1 Mode 1 (Production VPN) blocks when /32 route is missing
$global:inputs = [System.Collections.Generic.Queue[string]]::new([string[]]@('1'))
function global:Get-NetRoute { @() }
$blocked = $false
try {
    & (Join-Path $clientDir 'connect-storage.ps1')
}
catch {
    if ($_.Exception.Message -match 'storage-only /32 route missing') {
        $blocked = $true
    }
    else {
        throw
    }
}
if (!$blocked) { throw 'Expected Production mode without VPN route to fail' }
Write-Host 'PASS connect-storage.ps1 Mode 1 enforces /32 WireGuard route'

# 4. Test connect-storage.ps1 Mode 1 first mapping + second project mapping (session reuse)
$global:netCalls = [System.Collections.Generic.List[string]]::new()
$global:activeMappings = [System.Collections.Generic.List[object]]::new()
function global:Get-NetRoute { @([pscustomobject]@{ InterfaceAlias = 'wg0'; DestinationPrefix = '10.10.10.1/32' }) }
function global:Test-NetConnection { $true }
function global:Get-SmbMapping { $global:activeMappings }
function global:Start-Process { param($FilePath, $ArgumentList) }
Set-Alias -Name net.exe -Value Invoke-MockNet -Scope Global
function global:Invoke-MockNet {
    $joined = ($args -join ' ')
    $global:netCalls.Add($joined)
    $global:LASTEXITCODE = 0
}

# First share: PRJ001 via numbered selection (1 -> 1 -> PRJ001) on Z:
$global:inputs = [System.Collections.Generic.Queue[string]]::new([string[]]@('1', '1', '1', 'Z', 'designer01'))
& (Join-Path $clientDir 'connect-storage.ps1')
if ($global:netCalls[-1] -ne 'use Z: \\10.10.10.1\PRJ001 * /user:designer01 /persistent:no') {
    throw "Unexpected first net.exe call: $($global:netCalls[-1])"
}
$global:activeMappings.Add([pscustomobject]@{ LocalPath = 'Z:'; RemotePath = '\\10.10.10.1\PRJ001' })

# Second share: LIBRARY via numbered selection (3 -> LIBRARY) on Y: — reuses session without /user:
$global:inputs = [System.Collections.Generic.Queue[string]]::new([string[]]@('1', '3', 'Y'))
& (Join-Path $clientDir 'connect-storage.ps1')
if ($global:netCalls[-1] -ne 'use Y: \\10.10.10.1\LIBRARY /persistent:no') {
    throw "Unexpected second net.exe call: $($global:netCalls[-1])"
}
$global:activeMappings.Add([pscustomobject]@{ LocalPath = 'Y:'; RemotePath = '\\10.10.10.1\LIBRARY' })
Write-Host 'PASS connect-storage.ps1 multi-project session reuse (prevents Windows Error 1219)'

# 5. Test connect-storage.ps1 Mode 2 (Docker Lab localhost:445 without VPN)
function global:Get-NetRoute { throw 'VPN route check must NOT run in Docker Lab mode!' }
function global:docker {
    $global:LASTEXITCODE = 0
    '127.0.0.1:445->445/tcp'
}
$global:activeMappings.Clear()
$global:inputs = [System.Collections.Generic.Queue[string]]::new([string[]]@('2', '2', 'X', 'acct01'))
& (Join-Path $clientDir 'connect-storage.ps1')
if ($global:netCalls[-1] -ne 'use X: \\127.0.0.1\FINANCE * /user:acct01 /persistent:no') {
    throw "Unexpected Lab Mode 2 net.exe call: $($global:netCalls[-1])"
}
Write-Host 'PASS connect-storage.ps1 Mode 2 (Docker Lab localhost:445 without VPN)'

# 6. Test disconnect-storage.ps1 single drive and bulk storage-only disconnect
$global:activeMappings.Add([pscustomobject]@{ LocalPath = 'Z:'; RemotePath = '\\10.10.10.1\PRJ001' })
$global:activeMappings.Add([pscustomobject]@{ LocalPath = 'W:'; RemotePath = '\\192.168.1.99\OTHER' })
$global:netCalls.Clear()
$global:inputs = [System.Collections.Generic.Queue[string]]::new([string[]]@('2'))
& (Join-Path $clientDir 'disconnect-storage.ps1')
if ($global:netCalls.Count -ne 1 -or $global:netCalls[0] -ne 'use Z: /delete /y') {
    throw "Unexpected disconnect calls: $($global:netCalls -join '; ')"
}
Write-Host 'PASS disconnect-storage.ps1 disconnects storage drives without touching unrelated shares'
