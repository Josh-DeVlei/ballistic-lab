"""
Ballistic Lab launcher
  - Finds a free port (default 5000)
  - Starts Flask in the main thread
  - Opens the browser after a short delay
"""
import sys
import os
import socket
import threading
import webbrowser
import time


def find_free_port(preferred=5000):
    """Return preferred port if free, otherwise pick any available port."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if s.connect_ex(('127.0.0.1', preferred)) != 0:
            return preferred
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def open_browser(port, delay=1.5):
    time.sleep(delay)
    webbrowser.open(f'http://127.0.0.1:{port}')


if __name__ == '__main__':
    port = find_free_port(5000)

    t = threading.Thread(target=open_browser, args=(port,), daemon=True)
    t.start()

    print(f"  Ballistic Lab running at  http://127.0.0.1:{port}")
    print("  Close this window to stop the server.\n")

    from app import app
    app.run(host='127.0.0.1', port=port, debug=False, use_reloader=False)
