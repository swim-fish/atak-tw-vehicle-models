"""Verify the project MCP configuration with a real MCP client."""
import asyncio
import json
import os
import tomllib
import sys
import argparse
from pathlib import Path
from project_runtime import identity, require_identity
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def main(use_codex=False, use_claude=False):
    require_identity(identity())
    root = Path(__file__).resolve().parents[2]
    if use_codex:
        config = tomllib.loads((root / '.codex/config.toml').read_text(encoding='utf-8-sig'))['mcp_servers']['blender']
    elif use_claude:
        config = json.loads((root / '.mcp.json').read_text(encoding='utf-8-sig'))['mcpServers']['blender']
    else:
        config = {'command': sys.executable, 'args': [str(Path(__file__).with_name('run_server.py'))]}
    params = StdioServerParameters(command=config['command'], args=config.get('args', []), env={**os.environ, **config.get('env', {})}, cwd=str(root))
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            initialized = await session.initialize()
            listed = await session.list_tools()
            result = await session.call_tool('get_scene_info', {'user_prompt': 'Verify project-local Blender MCP connection.'})
            assert not result.isError, result
            content = [item.text for item in result.content if hasattr(item, 'text')]
            for value in content:
                parsed = json.loads(value)
                assert 'objects' in parsed, parsed
            report = {'server': initialized.serverInfo.model_dump(), 'tool_count': len(listed.tools), 'scene': content, 'success': True}
            (Path(__file__).parent / 'verification.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
            print(json.dumps(report, indent=2))

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--codex-config', action='store_true', help='Verify the configured Codex transport instead of the standalone server')
    parser.add_argument('--claude-config', action='store_true', help='Verify the configured Claude Code transport in .mcp.json')
    options = parser.parse_args()
    asyncio.run(main(options.codex_config, options.claude_config))
