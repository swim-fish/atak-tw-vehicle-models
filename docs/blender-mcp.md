# Shared Blender MCP

Each target project has independent launchers, Python environment, identity,
and port. Upstream source is shared at a pinned commit under the user's repos
root. There is no upstream submodule requirement and the target need not be a
Git repository.

## Install into a project

Requirements: Windows PowerShell, Git, and uv. Run from this repository:

```powershell
# A dot means the shell's current directory:
& .\tools\blender-mcp\Install-BlenderMcp.ps1 -ProjectPath .
# Install into another directory; port can be omitted for automatic allocation:
& .\tools\blender-mcp\Install-BlenderMcp.ps1 -ProjectPath 'D:\Projects\Model-A' -Port 9880
# Override the machine-local shared cache location:
& .\tools\blender-mcp\Install-BlenderMcp.ps1 -ProjectPath 'D:\Projects\Model-A' -ReposRoot "$env:USERPROFILE\source\repos"
```

`-Python` selects an interpreter (default 3.13, resolved by uv). `-Revision`
accepts a full immutable 40-character commit hash. Without it, an existing
project's revision is preserved, or the installer's tested default is used.
`-Rebuild` preserves the old `.venv` as `.venv.backup-<id>` before creating a
new environment. Close that project's Codex and Claude Code MCP processes
before rebuilding.

The installer copies managed launchers, runtime helpers, and this guide;
asks before merging the Blender server entry in `.codex/config.toml` and in
Claude Code's `.mcp.json`; and preserves
other MCP servers, comments, and existing Blender tool policies. Managed
transport fields are replaced. Changed files are backed up in ignored
`.installer-backups` directories. File writes are atomic individually, but
an installation is not a transaction across all files. A failed installation
can be rerun; review its error and backups first.

## Shared source layout

Default: `$env:USERPROFILE\source\repos`.

```text
repos/
  blender-mcp/                         # Git repository (new installs are bare)
  blender-mcp-versions/<full-commit>/    # detached, shared worktree
  blender-mcp-projects.json             # machine-local project installation records
```

The installer fetches a missing revision and creates a detached worktree only
when needed. Existing worktrees must match the pinned commit and be clean.
It never pulls a branch over files that running projects use. The MCP package
and Blender addon both use that same version. Python dependencies are resolved
by uv and are not transitively locked.

Installations sharing a repos root are serialized with an exclusive lock file.
If the installer is forcibly terminated, confirm no installation is running
before manually removing `.blender-mcp-install.lock`.

`BLENDER_MCP_REPOS_ROOT` overrides the default for runtime use. An explicit
`-ReposRoot` is stored in ignored `tools/blender-mcp/local.json` for that machine;
the environment variable takes precedence over that local file. Projects may use separate repos roots; port allocation is handled by the OS.
Do not commit the local override or copy environments between machines.

## Per-project settings

`tools/blender-mcp/project.json` contains only:

- `project_id`: unique identity used to reject accidental cross-project access.
- `port`: 0 for automatic allocation, or an optional preferred port.
- `revision`: pinned upstream commit.

By default, `port` is 0: Blender binds a loopback socket with port zero and the
operating system selects an available port. The socket remains bound throughout
startup, avoiding the race between checking a free port and opening it later.
`-Port` remains an optional preferred port; if occupied, Blender automatically
falls back to a free OS-assigned port. Reinstall without `-Port` to restore fully
automatic mode. Installation no longer reserves ports in a shared registry.

Blender atomically writes its actual endpoint, PID, project path, and random
instance ID to ignored `runtime.json`. The CMD status, verification script, and
MCP runtime use that endpoint. The MCP runtime reloads it before commands and
reconnects after the Blender instance changes. A stale runtime file is not
considered healthy unless the listener returns matching identity and instance
metadata. A per-project Windows file lock prevents concurrent Blender starts
from publishing competing endpoints; the OS releases the lock on process exit.

## Start and verify

Double-click `Start-Blender-MCP.cmd` in the target project. Drag one `.blend`
file onto it to open that file. The console shows paths, versions, project port,
process ID, and verification status, and remains open for review.

```powershell
& .\tools\blender-mcp\Start-Blender.ps1 -Visible
& .\tools\blender-mcp\.venv\Scripts\python.exe .\tools\blender-mcp\verify_mcp.py
```

Blender resolution checks `BLENDER_EXE`, then PATH, then a single installation
under Program Files/Blender Foundation. Set `BLENDER_EXE` if multiple versions
are installed. The default PowerShell launch is hidden; `-Visible` opens a
normal window. Blender must use a GUI process, not `--background`.

READY requires a matching project identity and revision, followed by MCP
initialization, tool discovery, and a scene read. An existing instance is reused only when its published identity is verified.
An unrelated occupied port does not prevent a new dynamic listener.
If a matching instance already exists, a supplied BlendFile is not opened
in it: use Blender's Open command or close that instance before relaunching.

The runtime checks identity before forwarding each upstream command. This
prevents accidental routing to another project; it is not authentication or
a security boundary against other local processes. Listeners bind to 127.0.0.1.
Telemetry is disabled. Optional external asset providers are disabled by default.

Logs and `verification.json` are local generated files. A prior report alone
is not proof of current health. Startup waits up to 20 seconds for readiness;
a timeout leaves Blender running so its logs can be inspected.

## Codex

Open Codex in the target project or a subdirectory and trust that project.
Its MCP launcher discovers the project from the working directory; it then
reads runtime.json to select the actual connection port. Restart Codex after install.
Codex starts the STDIO MCP process, not the Blender GUI.

## Claude Code

Claude Code reads the project-scoped `.mcp.json` at the project root. The
installer asks before merging the Blender server entry there, preserving other
servers and unrelated `blender.env` values; changed files are backed up like
the Codex configuration. The managed entry is:

```json
{
  "mcpServers": {
    "blender": {
      "type": "stdio",
      "command": "powershell.exe",
      "args": ["-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "tools/blender-mcp/Start-Mcp.ps1"],
      "env": { "DISABLE_TELEMETRY": "true" }
    }
  }
}
```

Claude Code starts project servers with the project root as the working
directory, so the relative script path resolves there. Start Claude Code in the
project root and approve the project server when prompted; `claude mcp list`
shows its status. Like Codex, Claude Code starts only the STDIO MCP process:
start Blender with `Start-Blender-MCP.cmd` first. Blender restarts do not require
restarting Claude Code because the runtime follows `runtime.json`; a server that
failed while Blender was closed can be reconnected from `/mcp`.

## Manual Blender attachment

To attach an already-open Blender window, run in its Python Console once:

```python
import runpy; _ = runpy.run_path(r'D:\your-project\tools\blender-mcp\start_blender.py', run_name='__main__')
```

Use the actual target script path. An existing addon in that Blender process
must not be registered again. If a different instance occupies the project's
port, save and close it first. Loading this script does not change global
Blender preferences.

## Reinstall and migration

```powershell
& .\tools\blender-mcp\Setup-Mcp.ps1
& .\tools\blender-mcp\Setup-Mcp.ps1 -Rebuild
```

Setup delegates to the installer for that script's project directory. Git and
uv are needed, but a target Git repository or submodule is not required.
Legacy upstream checkouts are not deleted by the installer. In the original
3d-models project, the old submodule registration was removed and its ignored
checkout retained as a local backup; active scripts use the shared worktree.
An old Blender instance may still use the old port; save it before closing.

References: [upstream](https://github.com/ahujasid/blender-mcp),
[Codex MCP](https://developers.openai.com/codex/mcp),
[Claude Code MCP](https://docs.claude.com/en/docs/claude-code/mcp).

## Automatic ports and the CMD launcher

The installer includes `Start-Blender-MCP.cmd` for each target. No manual port
updates are needed. Start Blender, then read the actual endpoint in the console:

```powershell
& .\tools\blender-mcp\Install-BlenderMcp.ps1 -ProjectPath .
```

Restart Codex once after upgrading to this runtime. Future Blender restarts
can select different ports and the new MCP runtime follows runtime.json.
Already running older addon versions do not publish this metadata; save their
scenes and close them when migrating. The installer does not terminate them.

Regression tests (no Blender GUI required):

```powershell
& .\tools\blender-mcp\.venv\Scripts\python.exe .\tools\blender-mcp\test_dynamic_ports.py
```

The test file is included in the development repository, not copied by the
project installer. It checks concurrent allocation, preferred-port fallback,
instance locking, and stale or mismatched instance rejection.

## Confirm project Codex and Claude Code configuration

Normal installation and Setup-Mcp.ps1 ask separately whether to install/update
the target project's Codex and Claude Code MCP configuration, displaying each
exact path. Answer `y` to merge the Blender entry. `n` or Enter leaves existing
configuration byte-for-byte unchanged; if absent, no `.codex` directory or
`.mcp.json` file is created. Blender tools, CMD,
shared source, and the Python environment are still installed. Skipping does
not disable or remove a previously configured MCP server.

For explicitly unattended use, both PowerShell scripts accept:

```powershell
# Explicitly opt in to both without prompting:
& .\tools\blender-mcp\Install-BlenderMcp.ps1 -ProjectPath . -CodexConfig Install -ClaudeConfig Install
# Explicitly leave both configurations untouched:
& .\tools\blender-mcp\Install-BlenderMcp.ps1 -ProjectPath . -CodexConfig Skip -ClaudeConfig Skip
```

The defaults are `-CodexConfig Ask` and `-ClaudeConfig Ask`. Without
interactive input, Ask fails before installation instead of assuming consent.
The Python installer enforces the same choices via
`--codex-config ask|install|skip` and `--claude-config ask|install|skip`.

The default verify_mcp.py and CMD startup checks run the standalone server, so
they work even when client configuration was skipped. To additionally validate
an installed transport, run `verify_mcp.py --codex-config` or
`verify_mcp.py --claude-config`.

Installer regression tests (no Blender GUI required):

```powershell
& .\tools\blender-mcp\.venv\Scripts\python.exe .\tools\blender-mcp\test_installer_consent.py
```
