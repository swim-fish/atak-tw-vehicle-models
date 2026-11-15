"""Install project launchers and an isolated environment from a shared Git worktree."""
import argparse
import contextlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import uuid
import re
import tomlkit

DEFAULT_REVISION = 'c5f35d9cc54451d785ac4c00c48bf9e98a2e8db9'
URL = 'https://github.com/ahujasid/blender-mcp.git'
BASE = Path(__file__).resolve().parent
FILES = ['Install-BlenderMcp.ps1', 'install_project.py', 'Setup-Mcp.ps1', 'Start-Mcp.ps1',
         'Start-Blender.ps1', 'Find-Blender.ps1', 'start_blender.py', 'run_server.py',
         'project_runtime.py', 'verify_mcp.py', 'README.md']


def run(*args):
    return subprocess.check_output([str(a) for a in args], text=True).strip()


def save(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text(encoding='utf-8-sig') == text:
        return
    if path.exists():
        backup = path.parent / '.installer-backups' / (path.name + '.' + uuid.uuid4().hex)
        backup.parent.mkdir(exist_ok=True)
        shutil.copy2(path, backup)
    temp = path.with_name(path.name + '.tmp-' + uuid.uuid4().hex)
    temp.write_text(text, encoding='utf-8')
    temp.replace(path)


@contextlib.contextmanager
def lock(root):
    path = root / '.blender-mcp-install.lock'
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise RuntimeError(f'Another installer holds {path}; retry after it completes')
    try:
        os.write(fd, str(os.getpid()).encode())
        yield
    finally:
        os.close(fd)
        path.unlink()


def choose_codex(mode, path):
    return choose_config(mode, path, 'Codex', '--codex-config')


def choose_claude(mode, path):
    return choose_config(mode, path, 'Claude Code', '--claude-config')


def choose_config(mode, path, client, option):
    if mode == 'install':
        return True
    if mode == 'skip':
        return False
    while True:
        try:
            answer = input(f'是否安裝／更新專案 {client} MCP 設定？\n{path}\n[y/N]：').strip().lower()
        except EOFError:
            raise RuntimeError(f'No interactive input; specify {option} install or skip')
        if answer in ('y', 'yes'):
            return True
        if answer in ('', 'n', 'no'):
            return False
        print('請輸入 y 或 n。')


def configure_codex(config_path, enabled):
    if not enabled:
        return
    doc = tomlkit.parse(config_path.read_text(encoding='utf-8-sig')) if config_path.exists() else tomlkit.document()
    # Preserve unrelated server tables and existing Blender tool policies.
    servers = doc.setdefault('mcp_servers', tomlkit.table())
    server = servers.setdefault('blender', tomlkit.table())
    server['command'] = 'powershell.exe'
    server['args'] = ['-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command', '$root = (Get-Location).Path; while ($root -and -not (Test-Path -LiteralPath (Join-Path $root "tools/blender-mcp/Start-Mcp.ps1"))) { $root = Split-Path $root -Parent }; if (-not $root) { throw "Open Codex inside the target project." }; & (Join-Path $root "tools/blender-mcp/Start-Mcp.ps1")']
    for name in ['cwd', 'url']:
        server.pop(name, None)
    server['enabled'] = True
    server.setdefault('startup_timeout_sec', 30)
    server.setdefault('tool_timeout_sec', 120)
    env = server.setdefault('env', tomlkit.table())
    env.pop('BLENDER_HOST', None)
    env.pop('BLENDER_PORT', None)
    env['DISABLE_TELEMETRY'] = 'true'
    save(config_path, tomlkit.dumps(doc))


def configure_claude(config_path, enabled):
    if not enabled:
        return
    doc = json.loads(config_path.read_text(encoding='utf-8-sig')) if config_path.exists() else {}
    # Preserve unrelated servers; Claude Code runs project servers from the project root.
    servers = doc.setdefault('mcpServers', {})
    server = servers.setdefault('blender', {})
    server['type'] = 'stdio'
    server['command'] = 'powershell.exe'
    server['args'] = ['-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', 'tools/blender-mcp/Start-Mcp.ps1']
    server.pop('url', None)
    env = server.setdefault('env', {})
    env.pop('BLENDER_HOST', None)
    env.pop('BLENDER_PORT', None)
    env['DISABLE_TELEMETRY'] = 'true'
    save(config_path, json.dumps(doc, indent=2, ensure_ascii=False) + '\n')


def install(args):
    # Relative targets are resolved against the invoking shell, never this file.
    project = Path(args.project).resolve()
    target = project / 'tools/blender-mcp'
    old = json.loads((target / 'project.json').read_text(encoding='utf-8-sig')) if (target / 'project.json').exists() else {}
    local = json.loads((target / 'local.json').read_text()) if (target / 'local.json').exists() else {}
    repos = Path(args.repos_root or os.environ.get('BLENDER_MCP_REPOS_ROOT') or local.get('repos_root') or Path.home() / 'source/repos').resolve()
    revision = args.revision or old.get('revision') or DEFAULT_REVISION
    if not re.fullmatch(r'[0-9a-f]{40}', revision):
        raise ValueError('Revision must be an immutable full lowercase Git commit hash')
    config_path = project / '.codex/config.toml'
    install_codex = choose_codex(args.codex_config, config_path)
    claude_path = project / '.mcp.json'
    install_claude = choose_claude(args.claude_config, claude_path)
    repos.mkdir(parents=True, exist_ok=True)
    with lock(repos):
        registry_file = repos / 'blender-mcp-projects.json'
        registry = json.loads(registry_file.read_text()) if registry_file.exists() else {}
        key = os.path.normcase(str(project))
        identifier = old.get('project_id') or str(uuid.uuid4())
        if any(v['project_id'] == identifier for k, v in registry.items() if k != key):
            identifier = str(uuid.uuid4())
        # Port zero delegates selection to the operating system at Blender startup.
        port = args.port or 0
        if port and not 1024 <= port <= 65535:
            raise ValueError('Preferred port must be 1024-65535')
        repository = repos / 'blender-mcp'
        if not repository.exists():
            run('git', 'clone', '--bare', URL, repository)
        if run('git', '-C', repository, 'remote', 'get-url', 'origin') != URL:
            raise RuntimeError('Shared repository origin differs; refusing to modify it')
        try:
            run('git', '-C', repository, 'cat-file', '-e', revision + '^{commit}')
        except subprocess.CalledProcessError:
            run('git', '-C', repository, 'fetch', 'origin', revision)
        source = repos / 'blender-mcp-versions' / revision
        source.parent.mkdir(exist_ok=True)
        if not source.exists():
            run('git', '-C', repository, 'worktree', 'add', '--detach', source, revision)
        if run('git', '-C', source, 'rev-parse', 'HEAD') != revision or run('git', '-C', source, 'status', '--porcelain'):
            raise RuntimeError('Shared version worktree is modified; refusing to use it')
        target.mkdir(parents=True, exist_ok=True)
        environment = target / '.venv'
        if args.rebuild and environment.exists():
            if environment.is_symlink() or environment.is_junction():
                raise RuntimeError('Refusing to move a linked environment')
            backup = target / ('.venv.backup-' + uuid.uuid4().hex)
            if environment.resolve().parent != target.resolve() or backup.parent != target:
                raise RuntimeError('Invalid environment backup path')
            environment.rename(backup)
            print(f'Environment backup: {backup}', flush=True)
        python = environment / 'Scripts/python.exe'
        if not environment.exists():
            run('uv', 'venv', environment, '--python', sys._base_executable)
        if not python.exists():
            raise RuntimeError('Incomplete environment; rerun with -Rebuild')
        run('uv', 'pip', 'install', '--python', python, source)
        run(python, '-c', 'from blender_mcp.server import main')
        for name in FILES:
            text = (BASE / name).read_text(encoding='utf-8-sig')
            save(target / name, text)
        guide = BASE.parents[1] / 'docs/blender-mcp.md'
        if guide.exists():
            save(project / 'docs/blender-mcp.md', guide.read_text(encoding='utf-8-sig'))
        settings = dict(project_id=identifier, port=port, revision=revision)
        save(target / 'project.json', json.dumps(settings, indent=2) + '\n')
        if args.repos_root:
            save(target / 'local.json', json.dumps({'repos_root': str(repos)}, indent=2) + '\n')
        launcher = '@echo off\nsetlocal\npowershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\\blender-mcp\\Start-Blender.ps1" -Visible -BlendFile "%~1"\nset "launch_result=%errorlevel%"\npause\nexit /b %launch_result%\n'
        save(project / 'Start-Blender-MCP.cmd', launcher)
        configure_codex(config_path, install_codex)
        configure_claude(claude_path, install_claude)
        for ignore, entries in [(target / '.gitignore', ['.venv/', '.venv.backup-*/', '.uv-cache/', '*.log', 'verification.json', '__pycache__/', 'local.json', 'runtime.json', 'runtime-*.tmp', 'instance.lock', '.installer-backups/', 'upstream/']), (project / '.gitignore', ['.codex/.installer-backups/', '.installer-backups/'])]:
            text = ignore.read_text(encoding='utf-8-sig') if ignore.exists() else ''
            text = text.rstrip() + '\n' + ''.join(e+'\n' for e in entries if e not in text.splitlines())
            save(ignore, text.lstrip('\n'))
        registry[key] = settings
        save(registry_file, json.dumps(registry, indent=2) + '\n')
        print(json.dumps({'project': str(project), 'repos_root': str(repos), **settings, 'status': 'installed', 'codex_config': 'installed' if install_codex else 'unchanged', 'claude_config': 'installed' if install_claude else 'unchanged'}, indent=2))

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--project', required=True)
    parser.add_argument('--codex-config', choices=['ask', 'install', 'skip'], default='ask')
    parser.add_argument('--claude-config', choices=['ask', 'install', 'skip'], default='ask')
    parser.add_argument('--repos-root')
    parser.add_argument('--port', type=int)
    parser.add_argument('--revision')
    parser.add_argument('--rebuild', action='store_true')
    install(parser.parse_args())
