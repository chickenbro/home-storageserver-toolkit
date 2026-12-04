@echo off
setlocal
set "drive="
set /p "drive=Drive letter to disconnect (example Z): "
powershell.exe -NoProfile -Command "if ($env:drive -notmatch '^[D-Zd-z]$') { exit 1 }; & net.exe use ($env:drive + ':') /delete; exit $LASTEXITCODE"
pause
