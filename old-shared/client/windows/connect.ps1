param([string]$Server='192.168.1.73',[ValidatePattern('^[A-Z]$')][string]$Drive='O')
$ErrorActionPreference='Stop'
$path="\\$Server\old-disk"
if (-not (Test-NetConnection $Server -Port 445 -InformationLevel Quiet)) { throw 'SMB port unavailable' }
if (Get-PSDrive -Name $Drive -ErrorAction SilentlyContinue) { throw 'Drive letter already in use' }
net.exe use "${Drive}:" $path /persistent:yes
if ($LASTEXITCODE -ne 0) { throw 'Mapping failed. Check Windows guest SMB policy and existing SMB sessions. See README.' }
