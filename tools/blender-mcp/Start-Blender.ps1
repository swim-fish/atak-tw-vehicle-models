param([string]$BlendFile, [switch]$Visible)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$settings = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'project.json') -Raw | ConvertFrom-Json
$port = [int]$settings.port
$script = Join-Path $PSScriptRoot 'start_blender.py'
Write-Host "Project: $projectRoot"
Write-Host "MCP port: automatic (preferred: $port)"
Write-Host "MCP launcher: $(Join-Path $PSScriptRoot 'Start-Mcp.ps1')"
Write-Host "MCP Python: $python"
if (Test-Path -LiteralPath $python) {
    & $python -c "import sys; from importlib.metadata import version; print('Python: ' + sys.version.split()[0]); print('Blender MCP: ' + version('blender-mcp'))"
    if ($LASTEXITCODE -ne 0) { throw 'MCP environment is invalid. Recreate .venv using the setup guide.' }
} else {
    throw 'MCP Python is missing. Follow docs/blender-mcp.md to create .venv.'
}
$blender = & (Join-Path $PSScriptRoot 'Find-Blender.ps1')
Write-Host "Blender executable: $blender"
$version = (Get-Item -LiteralPath $blender).VersionInfo.ProductVersion
Write-Host "Blender version: $version"
Write-Host "Addon script: $script"
Write-Host "STDOUT log: $(Join-Path $PSScriptRoot 'blender.stdout.log')"
Write-Host "STDERR log: $(Join-Path $PSScriptRoot 'blender.stderr.log')"
$existing = & $python (Join-Path $PSScriptRoot 'project_runtime.py')
if ($LASTEXITCODE -eq 0) {
    $runtime = $existing | ConvertFrom-Json
    Write-Host "MCP endpoint: 127.0.0.1:$($runtime.port)"
    Write-Host 'MCP status: READY (existing project instance)'
    return
}
$launchArgs = @()
if ($BlendFile) {
    $resolvedBlend = (Resolve-Path -LiteralPath $BlendFile).Path
    $launchArgs += ('"' + $resolvedBlend + '"')
    Write-Host "Blend file: $resolvedBlend"
}
$launchArgs += @('--python', ('"' + $script + '"'))
$windowStyle = if ($Visible) { 'Normal' } else { 'Hidden' }
$process = Start-Process -FilePath $blender -ArgumentList $launchArgs -WindowStyle $windowStyle -RedirectStandardOutput (Join-Path $PSScriptRoot 'blender.stdout.log') -RedirectStandardError (Join-Path $PSScriptRoot 'blender.stderr.log') -PassThru
Write-Host "Blender process: STARTED (PID $($process.Id))"
Write-Host 'Checking MCP handshake and scene access...'
# Allow GUI startup before the independent protocol check.
$deadline = (Get-Date).AddSeconds(20)
do {
    if ($process.HasExited) { throw 'Blender exited during startup. Check the logs above.' }
    $ready = Select-String -LiteralPath (Join-Path $PSScriptRoot 'blender.stdout.log') -SimpleMatch 'PROJECT_BLENDER_MCP_READY' -Quiet -ErrorAction SilentlyContinue
    if ($ready) { break }
    Start-Sleep -Milliseconds 250
} while ((Get-Date) -lt $deadline)
if (-not $ready) { throw 'Blender startup timed out. The process may still be starting; check the logs and run verify_mcp.py.' }
$verification = Start-Process -FilePath $python -ArgumentList ('"' + (Join-Path $PSScriptRoot 'verify_mcp.py') + '"') -WindowStyle Hidden -Wait -PassThru -RedirectStandardOutput (Join-Path $PSScriptRoot 'verification.log') -RedirectStandardError (Join-Path $PSScriptRoot 'verification.stderr.log')
if ($verification.ExitCode -ne 0) { throw "MCP verification FAILED. See $(Join-Path $PSScriptRoot 'verification.log')" }
$runtime = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'runtime.json') -Raw | ConvertFrom-Json
Write-Host "MCP endpoint: 127.0.0.1:$($runtime.port)"
Write-Host 'MCP status: READY (handshake, tool listing, and scene read passed)'
Write-Host "Verification report: $(Join-Path $PSScriptRoot 'verification.json')"
