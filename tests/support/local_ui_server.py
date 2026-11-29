"""Serve the real packaged assets for browser source-editing checks."""
from contextlib import contextmanager
from threading import Thread
from unittest.mock import patch

from towr.adapters.local_ui import LocalUiServer


@contextmanager
def serve_ui_page(initial_request, page):
    with patch('towr.adapters.local_ui.PAGE', page), \
            LocalUiServer(0, initial_request, manual=True) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f'http://127.0.0.1:{server.server_port}/'
        finally:
            server.shutdown()
            thread.join(5)
