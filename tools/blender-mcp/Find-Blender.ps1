# Resolve Blender without depending on one user's installation path.
if ($env:BLENDER_EXE) {
    if (-not (Test-Path -LiteralPath $env:BLENDER_EXE -PathType Leaf)) {
        throw 'BLENDER_EXE must point to an existing blender.exe.'
    }
    return (Resolve-Path -LiteralPath $env:BLENDER_EXE).Path
}
$onPath = Get-Command blender.exe -ErrorAction SilentlyContinue
if ($onPath) { return $onPath.Source }
$installRoot = Join-Path $env:ProgramFiles 'Blender Foundation'
$candidates = @(Get-ChildItem -LiteralPath $installRoot -Directory -ErrorAction SilentlyContinue |
    ForEach-Object { Join-Path $_.FullName 'blender.exe' } |
    Where-Object { Test-Path -LiteralPath $_ -PathType Leaf })
if ($candidates.Count -eq 1) { return $candidates[0] }
throw 'Set BLENDER_EXE to the desired blender.exe (no unique installation found).'
