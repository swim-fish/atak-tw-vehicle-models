$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Run Setup-Mcp.ps1 first.' }
& $python (Join-Path $PSScriptRoot 'run_server.py')
exit $LASTEXITCODE
