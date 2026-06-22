"""
Ballistic Lab — System Tray Launcher
Double-click 'Start Ballistic Lab.vbs' to launch this silently.
"""
import os
import sys
import socket
import threading
import webbrowser

try:
    import pystray
    from PIL import Image, ImageDraw
except ImportError:
    # Fallback: just run the server and open browser, no tray
    import subprocess
    subprocess.Popen([sys.executable, "launcher.py"])
    sys.exit(0)

# ── Resolve paths for both frozen (PyInstaller) and script mode ──────────────
_ROOT = sys._MEIPASS if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__))
os.chdir(_ROOT)

def _find_port(preferred=5000):
    import socket
    for port in [preferred] + list(range(5001, 5020)):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(('127.0.0.1', port)) != 0:
                return port
    return preferred

PORT = _find_port(5000)


def get_local_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"


def make_icon():
    """Generate a simple orange circle icon."""
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    # Orange filled circle
    draw.ellipse([4, 4, size - 4, size - 4], fill=(232, 93, 4, 255))
    # White B in centre
    draw.text((20, 14), "B", fill=(255, 255, 255, 255))
    return img


def start_flask():
    """Run Flask in background thread."""
    # Import here so the import happens inside the thread
    import app as flask_app
    flask_app.app.run(host="0.0.0.0", port=PORT, debug=False, use_reloader=False)


def open_browser(icon=None, item=None):
    webbrowser.open(f"http://127.0.0.1:{PORT}")


def copy_url(icon=None, item=None):
    ip = get_local_ip()
    url = f"http://{ip}:{PORT}"
    try:
        import subprocess
        subprocess.run(["clip"], input=url.encode(), check=True)
        # Brief notification via balloon (Windows)
        icon.notify(f"Copied: {url}", "Ballistic Lab")
    except Exception:
        pass


def stop_app(icon, item):
    icon.stop()
    os.kill(os.getpid(), 9)


def main():
    # Write PID file so next launch can cleanly kill this instance
    import atexit
    pid_file = os.path.join(_ROOT, 'ballistic_lab.pid')
    try:
        with open(pid_file, 'w') as f:
            f.write(str(os.getpid()))
    except Exception:
        pass
    atexit.register(lambda: os.path.exists(pid_file) and os.remove(pid_file))

    # Start Flask server in background
    server_thread = threading.Thread(target=start_flask, daemon=True)
    server_thread.start()

    # Wait briefly then open browser automatically
    import time
    time.sleep(1.5)
    open_browser()

    ip = get_local_ip()
    local_url  = f"http://127.0.0.1:{PORT}"
    network_url = f"http://{ip}:{PORT}"

    # Build tray icon
    icon_image = make_icon()

    menu = pystray.Menu(
        pystray.MenuItem(f"Ballistic Lab  —  running on :{PORT}", None, enabled=False),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Open in Browser",        open_browser),
        pystray.MenuItem(f"Copy network URL  ({ip})", copy_url),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Stop Server",            stop_app),
    )

    icon = pystray.Icon(
        "BallisticLab",
        icon_image,
        f"Ballistic Lab  ({local_url})",
        menu,
    )

    icon.run()


if __name__ == "__main__":
    main()
