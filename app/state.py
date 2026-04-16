"""Global application state."""
from app.core.config import ConfigManager
from app.core.client import ProxyClient
from app.core.rotator import ProxyRotator


class GlobalState:
    def __init__(self):
        self.config: ConfigManager = None
        self.client: ProxyClient = None
        self.rotator: ProxyRotator = None


state = GlobalState()


def get_state():
    """Dependency function for routes to access global state"""
    return state
