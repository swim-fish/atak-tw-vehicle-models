"""Project configuration, dynamic listener publication, and identity checks."""
import json
import os
import socket
import uuid
from pathlib import Path

BASE = Path(__file__).resolve().parent

def config():
    value = json.loads((BASE / 'project.json').read_text(encoding='utf-8-sig'))
    if not 0 <= int(value.get('port', 0)) <= 65535:
        raise ValueError('Invalid preferred project port')
    return value

def repos_root():
    local = BASE / 'local.json'
    override = json.loads(local.read_text()).get('repos_root') if local.exists() else None
    return Path(os.environ.get('BLENDER_MCP_REPOS_ROOT') or override or (Path.home() / 'source/repos'))

def source_path():
    return repos_root() / 'blender-mcp-versions' / config()['revision']

def endpoint():
    value = json.loads((BASE / 'runtime.json').read_text(encoding='utf-8-sig'))
    require_identity(value, check_instance=False)
    if not 1 <= int(value['port']) <= 65535 or not value.get('instance_id'):
        raise RuntimeError('Invalid runtime endpoint')
    return value

def require_identity(result, check_instance=True):
    expected = config()
    scope = os.path.normcase(str(BASE.parent.parent.resolve()))
    if (result.get('project_id') != expected['project_id'] or result.get('revision') != expected['revision']
            or result.get('project_path') != scope):
        raise RuntimeError('Blender project/revision mismatch; refusing this listener')
    if check_instance and result.get('instance_id') != endpoint()['instance_id']:
        raise RuntimeError('Blender instance changed; retry the command')

def identity():
    address = endpoint()
    with socket.create_connection(('127.0.0.1', address['port']), timeout=5) as sock:
        sock.sendall(b'{"type":"get_project_info"}')
        data = b''
        while len(data) < 65536:
            chunk = sock.recv(4096)
            if not chunk:
                break
            data += chunk
            try:
                return json.loads(data)['result']
            except json.JSONDecodeError:
                continue
        raise RuntimeError('Invalid Blender project identity response')

def bind_listener(preferred=0):
    """Keep the OS-assigned port bound, eliminating probe-then-bind races."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            sock.bind(('127.0.0.1', preferred))
        except OSError:
            if not preferred:
                raise
            sock.bind(('127.0.0.1', 0))
        sock.listen(5)
        return sock
    except BaseException:
        sock.close()
        raise

def publish(port):
    value = dict(config(), port=port, pid=os.getpid(), instance_id=str(uuid.uuid4()),
                 project_path=os.path.normcase(str(BASE.parent.parent.resolve())))
    temp = BASE / ('runtime-' + uuid.uuid4().hex + '.tmp')
    temp.write_text(json.dumps(value, indent=2), encoding='utf-8')
    temp.replace(BASE / 'runtime.json')
    return value

def acquire_instance_lock():
    """Windows releases this byte-range lock even when Blender crashes."""
    import msvcrt
    handle = (BASE / 'instance.lock').open('a+b')
    handle.seek(0)
    try:
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        handle.close()
        raise RuntimeError('This project already has a Blender instance starting or running')
    return handle

if __name__ == '__main__':
    try:
        result = identity()
        require_identity(result)
        print(json.dumps(result))
    except Exception:
        raise SystemExit(1)
