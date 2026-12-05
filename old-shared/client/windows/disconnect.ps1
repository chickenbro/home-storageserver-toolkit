param([ValidatePattern('^[A-Z]$')][string]$Drive='O')
net.exe use "${Drive}:" /delete
if ($LASTEXITCODE -ne 0) { throw 'Disconnect failed' }
