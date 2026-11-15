param([string]$Python = '3.13', [switch]$Rebuild, [string]$ReposRoot, [ValidateSet('Ask', 'Install', 'Skip')][string]$CodexConfig = 'Ask', [ValidateSet('Ask', 'Install', 'Skip')][string]$ClaudeConfig = 'Ask')
$arguments = @{ProjectPath=(Split-Path (Split-Path $PSScriptRoot -Parent) -Parent); Python=$Python; CodexConfig=$CodexConfig; ClaudeConfig=$ClaudeConfig}
if ($Rebuild) { $arguments.Rebuild = $true }
if ($ReposRoot) { $arguments.ReposRoot = $ReposRoot }
& (Join-Path $PSScriptRoot 'Install-BlenderMcp.ps1') @arguments
