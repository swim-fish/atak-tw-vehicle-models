@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\blender-mcp\Start-Blender.ps1" -Visible -BlendFile "%~1"
set "launch_result=%errorlevel%"
pause
exit /b %launch_result%
