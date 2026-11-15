[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$ProjectPath,
    [string]$ReposRoot,
    [int]$Port = 0,
    [string]$Revision,
    [string]$Python = '3.13',
    [ValidateSet('Ask', 'Install', 'Skip')][string]$CodexConfig = 'Ask',
    [ValidateSet('Ask', 'Install', 'Skip')][string]$ClaudeConfig = 'Ask',
    [switch]$Rebuild
)
$ErrorActionPreference = 'Stop'
$previousCache = $env:UV_CACHE_DIR
$env:UV_CACHE_DIR = Join-Path $PSScriptRoot '.uv-cache'
try {
    $arguments = @('run', '--no-project', '--python', $Python, '--with', 'tomlkit==0.13.3', 'python', (Join-Path $PSScriptRoot 'install_project.py'), '--project', $ProjectPath, '--codex-config', $CodexConfig.ToLowerInvariant(), '--claude-config', $ClaudeConfig.ToLowerInvariant())
    if ($ReposRoot) { $arguments += @('--repos-root', $ReposRoot) }
    if ($Port) { $arguments += @('--port', $Port) }
    if ($Revision) { $arguments += @('--revision', $Revision) }
    if ($Rebuild) { $arguments += '--rebuild' }
    & uv @arguments
    if ($LASTEXITCODE -ne 0) { throw 'Blender MCP installation failed; review output above.' }
} finally { $env:UV_CACHE_DIR = $previousCache }
