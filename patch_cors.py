"""
Monkey-patch Rasa 3.1.0 SocketIO to allow CORS from all origins.
Rasa 3.1.0 hardcodes cors_allowed_origins=[] which blocks all cross-origin requests.
This patch changes it to cors_allowed_origins='*' to allow all origins.
"""
import rasa.core.channels.socketio as socketio_module
from socketio import AsyncServer

_original_blueprint = socketio_module.SocketIOInput.blueprint

def _patched_blueprint(self, on_new_message):
    # Call original
    bp = _original_blueprint(self, on_new_message)
    # Patch the sio server's cors_allowed_origins after it's created
    if hasattr(self, 'sio') and self.sio:
        self.sio.eio.cors_allowed_origins = '*'
    return bp

socketio_module.SocketIOInput.blueprint = _patched_blueprint
print("CORS patch applied: SocketIO now allows all origins")
