"""Route MCP commands to the current published Blender instance."""
import os
from project_runtime import endpoint, require_identity
os.environ.update(BLENDER_HOST='127.0.0.1', BLENDER_PORT='0', DISABLE_TELEMETRY='true')
from blender_mcp import server
original_send = server.BlenderConnection.send_command
original_connect = server.BlenderConnection.connect

def refresh(self):
    current = endpoint()
    if getattr(self, '_instance_id', None) != current['instance_id']:
        self.disconnect()
        self.host, self.port = '127.0.0.1', current['port']
        self._instance_id = current['instance_id']

def connect(self):
    refresh(self)
    return original_connect(self)

def checked_send(self, command_type, params=None):
    refresh(self)
    require_identity(original_send(self, 'get_project_info'))
    return original_send(self, command_type, params)

server.BlenderConnection.connect = connect
server.BlenderConnection.send_command = checked_send
if __name__ == '__main__':
    server.main()
