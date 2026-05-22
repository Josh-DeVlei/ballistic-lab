"""
Ballistic Lab launcher
  - Finds a free port (default 5000)
  - Binds to 0.0.0.0 so phones on the same WiFi can connect
  - Opens the local browser after a short delay
  - Prints both the local and network URLs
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


def get_local_ip():
    """Best-effort local network IP (not loopback)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(('8.8.8.8', 80))
            return s.getsockname()[0]
    except Exception:
        return '127.0.0.1'


def open_browser(port, delay=1.5):
    time.sleep(delay)
    webbrowser.open(f'http://127.0.0.1:{port}')


if __name__ == '__main__':
    # Force UTF-8 output so Unicode chars survive log-file redirection on Windows
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')

    port     = find_free_port(5000)
    local_ip = get_local_ip()

    t = threading.Thread(target=open_browser, args=(port,), daemon=True)
    t.start()

    print("=" * 52)
    print("  Ballistic Lab")
    print("=" * 52)
    print(f"  Local  :  http://127.0.0.1:{port}")
    print(f"  Network:  http://{local_ip}:{port}  <- open this on your phone")
    print()
    print("  Close this window to stop the server.")
    print("=" * 52)

    from app import app
    # Bind to all interfaces so phones on the same WiFi can connect
    app.run(host='0.0.0.0', port=port, debug=False, use_reloader=False)
