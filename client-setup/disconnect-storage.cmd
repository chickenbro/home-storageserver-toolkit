@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0disconnect-storage.ps1"
if errorlevel 1 echo Disconnection failed. Close open files first.
pause
