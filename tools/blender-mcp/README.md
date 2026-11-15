# Blender MCP project tools

See [installation and operations](../../docs/blender-mcp.md).

- `Install-BlenderMcp.ps1 -ProjectPath . [-CodexConfig ...] [-ClaudeConfig ...]`: install into the current directory.
- `Setup-Mcp.ps1 [-Rebuild]`: install/rebuild this script's project environment.
- `test_installer_consent.py`, `test_dynamic_ports.py`: regression tests (no Blender GUI; development repository only).
- `Start-Blender.ps1 [-Visible]`: start Blender and verify project routing.
- `Start-Mcp.ps1`: STDIO entry point for Codex (`.codex/config.toml`) and Claude Code (`.mcp.json`).
- `Find-Blender.ps1`: resolve the Blender executable.
- `project.json`: portable identity, port, and pinned revision.
- `local.json`: optional machine-specific repos root; ignored by Git.
- `project_runtime.py`, `run_server.py`, `start_blender.py`: shared-source loading and identity checks.
- `verify_mcp.py [--codex-config | --claude-config]`: verify listener identity and MCP scene access.

Upstream source lives in the shared repos cache, not a project submodule.
