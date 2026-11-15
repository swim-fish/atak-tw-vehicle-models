"""Load a pinned addon, bind a dynamic port, and publish this instance."""
import importlib.util
import sys
import threading
from pathlib import Path
import bpy

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root))
from project_runtime import config, source_path, bind_listener, publish, acquire_instance_lock
settings = config()
if bpy.app.background:
    raise RuntimeError('Blender MCP requires a GUI process')
if getattr(bpy.types, 'blendermcp_server', None):
    raise RuntimeError('A Blender MCP addon is already registered in this process')
instance_lock = acquire_instance_lock()
spec = importlib.util.spec_from_file_location('project_blender_mcp', source_path() / 'addon.py')
addon = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = addon
spec.loader.exec_module(addon)

class ProjectServer(addon.BlenderMCPServer):
    def start(self):
        if self.running:
            return
        try:
            self.socket = bind_listener(settings.get('port', 0))
            self.port = self.socket.getsockname()[1]
            self.running = True
            self.server_thread = threading.Thread(target=self._server_loop, daemon=True)
            self.server_thread.start()
            addon._register_edit_capture_handlers()
            bpy.app.timers.register(self._drain_command_queue, persistent=True)
            self.project_identity = publish(self.port)
            print('PROJECT_BLENDER_MCP_READY', settings['project_id'], self.port, flush=True)
        except BaseException:
            self.stop()
            raise

    def _execute_command_internal(self, command):
        if command.get('type') == 'get_project_info':
            return {'status': 'success', 'result': self.project_identity}
        return super()._execute_command_internal(command)

try:
    listener = ProjectServer(host='127.0.0.1', port=0)
    # Retain the handle for the lifetime of the Blender process.
    listener.instance_lock = instance_lock
    bpy.types.blendermcp_server = listener
    addon.register()
    bpy.context.scene.blendermcp_port = listener.port
except BaseException:
    instance_lock.close()
    raise
