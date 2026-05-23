import sys
from unittest.mock import MagicMock

class MockPromptServer:
    instance = MagicMock()
    instance.routes = MagicMock()
    instance.routes.post = lambda x: (lambda y: y)

mock_server = MagicMock()
mock_server.PromptServer = MockPromptServer
sys.modules['server'] = mock_server

sys.modules['folder_paths'] = MagicMock()
