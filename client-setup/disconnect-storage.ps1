#Requires -Version 5.1
$ErrorActionPreference = 'Stop'
Write-Host '1. Disconnect specific drive letter (D-Z)'
Write-Host '2. Disconnect all storage shares (10.10.10.1 / 127.0.0.1)'
Write-Host '0. Exit'
$choice = (Read-Host 'Select number or enter drive letter (e.g. Z; 0 cancel)').Trim().ToUpperInvariant()
if ($choice -eq '0' -or !$choice) { return }
if ($choice -eq '2') {
    $targets = @()
    if (Get-Command Get-SmbMapping -ErrorAction SilentlyContinue) {
        $targets = @(Get-SmbMapping -ErrorAction SilentlyContinue | Where-Object { $_.RemotePath -match '^\\\\(10\.10\.10\.1|127\.0\.0\.1)\\' -and $_.LocalPath } | ForEach-Object { $_.LocalPath })
    }
    if ($targets.Count -eq 0) {
        Write-Host 'No active storage drive mappings found.'
        return
    }
    foreach ($t in $targets) {
        & net.exe use $t /delete /y
        if ($LASTEXITCODE -ne 0) {
            throw "Failed to disconnect $t. Close open CAD files first."
        }
    }
    return
}
$drive = if ($choice -eq '1') { (Read-Host 'Drive letter to disconnect (example Z)').Trim().ToUpperInvariant() } else { $choice.TrimEnd(':') }
if ($drive -notmatch '^[D-Z]$') {
    throw 'Invalid drive letter.'
}
& net.exe use "${drive}:" /delete /y
if ($LASTEXITCODE -ne 0) {
    throw "Failed to disconnect ${drive}:. Close open files or verify mapping."
}
