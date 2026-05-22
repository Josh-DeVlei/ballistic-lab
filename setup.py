"""
Ballistic Lab — Setup Wizard
Pure stdlib — no pip install needed before running.
Run via setup.bat (which requests admin rights automatically).
"""
import os, sys, socket, subprocess, threading, time, shutil, urllib.request

# Force UTF-8 console output so tick marks / arrows survive on Windows cp1252
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = 5000
TASK_SERVER  = "BallisticLabServer"
TASK_TUNNEL  = "BallisticLabTunnel"
CLOUDFLARED  = os.path.join(HERE, "cloudflared.exe")
START_SERVER = os.path.join(HERE, "start-server.bat")
START_TUNNEL = os.path.join(HERE, "start-tunnel.bat")
LOG_TUNNEL   = os.path.join(HERE, "cloudflared-quick.log")
PYTHON       = sys.executable              # same interpreter running this script


# ── helpers ──────────────────────────────────────────────────────────────────

def hr(char="─", n=56):
    print(char * n)

def banner(text):
    hr()
    print(f"  {text}")
    hr()

def run(cmd, **kw):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, **kw)

def run_visible(cmd):
    try:
        subprocess.check_call(cmd, shell=True)
        return 0
    except subprocess.CalledProcessError as e:
        return e.returncode

def sleep(secs):
    run(f"timeout /t {secs} /nobreak", timeout=secs + 3)

def get_local_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"

def ask(prompt, choices):
    """Prompt until the user types one of the valid choices."""
    while True:
        ans = input(f"\n{prompt} [{'/'.join(choices)}]: ").strip().lower()
        if ans in choices:
            return ans
        print(f"  Please type one of: {', '.join(choices)}")

def free_port():
    """Kill any process already using PORT so the server can bind."""
    ps = (
        f"Get-NetTCPConnection -LocalPort {PORT} -EA SilentlyContinue | "
        f"ForEach-Object {{ Stop-Process -Id $_.OwningProcess -Force -EA SilentlyContinue }}"
    )
    run(f'powershell -NoProfile -ExecutionPolicy Bypass -Command "{ps}"', timeout=8)


# ── cloudflared download ──────────────────────────────────────────────────────

CLOUDFLARED_URL = (
    "https://github.com/cloudflare/cloudflared/releases/latest/download/"
    "cloudflared-windows-amd64.exe"
)

def ensure_cloudflared():
    if os.path.exists(CLOUDFLARED):
        print("  cloudflared.exe already present — skipping download.")
        return
    print("  Downloading cloudflared.exe …")
    try:
        def _reporthook(count, block, total):
            if total > 0:
                pct = min(100, count * block * 100 // total)
                print(f"\r  {pct}%  ", end="", flush=True)
        urllib.request.urlretrieve(CLOUDFLARED_URL, CLOUDFLARED, _reporthook)
        print("\r  Download complete.      ")
    except Exception as e:
        print(f"\n  ERROR: could not download cloudflared: {e}")
        print(f"  Download manually from: {CLOUDFLARED_URL}")
        print(f"  Place it at: {CLOUDFLARED}")
        sys.exit(1)


# ── Task Scheduler helpers ────────────────────────────────────────────────────

def register_task(task_name, bat_path, delay="0000:30"):
    """Register a .bat to run at every Windows boot (requires admin)."""
    run_visible(
        f'schtasks /create /tn "{task_name}" /tr "{bat_path}" '
        f'/sc ONSTART /delay {delay} /rl HIGHEST /f'
    )
    print(f"  ✓  Task Scheduler: '{task_name}' registered (starts on boot).")

def delete_task(task_name):
    run(f'schtasks /delete /tn "{task_name}" /f')

def task_exists(task_name):
    r = run(f'schtasks /query /tn "{task_name}"')
    return r.returncode == 0


# ── start-server.bat writer ───────────────────────────────────────────────────

def write_start_server_bat():
    content = (
        "@echo off\n"
        f'cd /d "{HERE}"\n'
        f'"{PYTHON}" launcher.py >> server.log 2>&1\n'
    )
    with open(START_SERVER, "w") as f:
        f.write(content)
    print(f"  ✓  Created: start-server.bat")


# ── start Flask right now ─────────────────────────────────────────────────────

def wait_for_port(port, timeout=12):
    """Poll until something is listening on port, return True if found in time."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.5)
    return False


def start_server_now():
    free_port()
    print(f"  Starting Flask server on port {PORT} …")
    log_path = os.path.join(HERE, "server.log")
    subprocess.Popen(
        [PYTHON, os.path.join(HERE, "launcher.py")],
        cwd=HERE,
        creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
        stdout=open(log_path, "a"),
        stderr=subprocess.STDOUT,
    )
    if wait_for_port(PORT):
        print(f"  ✓  Server is up on :{PORT}")
    else:
        print(f"  ⚠  Server still starting — if browser fails to load, wait 10s and refresh.")


# ── quick tunnel (Mode 2) ─────────────────────────────────────────────────────

def start_quick_tunnel():
    """Spawn cloudflared writing to log file, then poll the file for the URL."""
    import re

    print("  Starting Cloudflare quick tunnel …")

    # Let cloudflared write directly to the log file — avoids Windows pipe
    # buffering that prevents bytes from arriving until the buffer fills up.
    log_f = open(LOG_TUNNEL, "w")
    child = subprocess.Popen(
        [CLOUDFLARED, "tunnel", "--url", f"http://localhost:{PORT}", "--protocol", "http2"],
        stdout=log_f,
        stderr=log_f,
        cwd=HERE,
    )
    log_f.close()   # our handle; cloudflared keeps its own copy

    # Poll the log file until we see a URL or time out
    print("  Waiting for tunnel URL", end="", flush=True)
    url = None
    deadline = time.time() + 60
    while time.time() < deadline:
        print(".", end="", flush=True)
        time.sleep(1)
        try:
            with open(LOG_TUNNEL, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()
            m = re.search(r"https://[^\s|<>\"]+trycloudflare\.com", content)
            if m:
                url = m.group(0).strip().rstrip("|").strip()
                break
        except OSError:
            pass
    print()

    if not url:
        print(f"  ✗  Timed out — cloudflared may still be starting.")
        print(f"  Open this file and search for 'trycloudflare.com':")
        print(f"  {LOG_TUNNEL}")
        return None

    print(f"\n  ✓  URL found: {url}")

    # trycloudflare.com uses wildcard DNS — *.trycloudflare.com always resolves
    # immediately to Cloudflare's IPs.  What takes time (5-30s) is the edge
    # routing for this specific subdomain.  So we must check HTTP reachability:
    #   502 Bad Gateway  = Cloudflare edge reached but tunnel not ready yet → wait
    #   any other status = tunnel is routing correctly (Flask is responding)    → ready
    #   network error    = wait

    print(f"  Waiting for tunnel to be ready", end="", flush=True)
    ready = False
    for _ in range(60):
        print(".", end="", flush=True)
        try:
            urllib.request.urlopen(url, timeout=5)
            ready = True        # 200 OK
            break
        except urllib.error.HTTPError as e:
            if e.code != 502:
                ready = True    # Flask returned something (404, 500…) = tunnel works
                break
            # 502 = edge can't reach cloudflared yet, keep waiting
        except Exception:
            pass                # network/SSL error, keep waiting
        time.sleep(1)
    print()

    if ready:
        print(f"  ✓  Tunnel is live!")
    else:
        print(f"  ⚠  Tunnel still not responding after 60s.")
        print(f"  Try reloading the browser tab in a few seconds.")

    print(f"  (URL changes on reboot — find the new URL in: cloudflared-quick.log)")
    return url


def write_start_tunnel_bat():
    content = (
        "@echo off\n"
        f'cd /d "{HERE}"\n'
        f'"{CLOUDFLARED}" tunnel --url http://localhost:{PORT} --protocol http2 '
        f'>> "{LOG_TUNNEL}" 2>&1\n'
    )
    with open(START_TUNNEL, "w") as f:
        f.write(content)
    print(f"  ✓  Created: start-tunnel.bat")


# ── named tunnel (Mode 3) ─────────────────────────────────────────────────────

def setup_named_tunnel():
    ensure_cloudflared()

    print()
    hr("─")
    print("  Mode 3 — Permanent HTTPS (named Cloudflare tunnel)")
    hr("─")
    print("""
  Requirements:
    • A domain managed in Cloudflare (any registrar → add to Cloudflare free plan)
    • A Cloudflare account (free)

  What this does:
    1. Opens your browser to log in to Cloudflare
    2. Creates a named tunnel called 'ballistic-lab'
    3. Points a subdomain of YOUR choice to it
    4. Installs cloudflared as a Windows service (starts on every boot)
""")
    domain = input("  Enter subdomain (e.g. ballistic.myrange.com): ").strip()
    if not domain:
        print("  Cancelled — no domain entered.")
        return

    print("\n  Step 1: Log in to Cloudflare (browser will open) …")
    run_visible(f'"{CLOUDFLARED}" tunnel login')

    print("\n  Step 2: Create named tunnel …")
    run_visible(f'"{CLOUDFLARED}" tunnel create ballistic-lab')

    print("\n  Step 3: Route DNS …")
    run_visible(f'"{CLOUDFLARED}" tunnel route dns ballistic-lab {domain}')

    # Write config.yml
    cf_dir  = os.path.join(os.path.expanduser("~"), ".cloudflared")
    os.makedirs(cf_dir, exist_ok=True)

    # Find tunnel UUID from list output
    r = run(f'"{CLOUDFLARED}" tunnel list')
    uuid = None
    for line in r.stdout.splitlines():
        if "ballistic-lab" in line:
            uuid = line.split()[0]
            break

    if uuid:
        cfg = os.path.join(cf_dir, "config.yml")
        with open(cfg, "w") as f:
            f.write(
                f"tunnel: {uuid}\n"
                f"credentials-file: {cf_dir}\\{uuid}.json\n\n"
                f"ingress:\n"
                f"  - hostname: {domain}\n"
                f"    service: http://localhost:{PORT}\n"
                f"  - service: http_status:404\n"
            )
        print(f"  ✓  config.yml written to {cfg}")
    else:
        print("  ⚠  Could not auto-detect tunnel UUID — edit ~/.cloudflared/config.yml manually.")

    print("\n  Step 4: Install as Windows service (auto-start on boot) …")
    run_visible(f'"{CLOUDFLARED}" service install')
    run_visible("net start cloudflared")

    print(f"\n  ✓  Permanent URL: https://{domain}")
    print("  The service will start automatically on every Windows boot.")


# ── open browser ──────────────────────────────────────────────────────────────

def open_browser(url):
    import webbrowser
    webbrowser.open(url)


# ── main wizard ───────────────────────────────────────────────────────────────

def main():
    banner("Ballistic Lab — Setup Wizard")
    print("""
  This wizard sets up Ballistic Lab so it starts automatically
  and is reachable from any device.

  Choose a mode:

    1  Local network only   — phones on the same WiFi
    2  Free public HTTPS    — share with anyone (URL changes on reboot)
    3  Permanent HTTPS      — your own domain, never changes
""")
    mode = ask("Select mode", ["1", "2", "3"])

    # ── Mode 1 ────────────────────────────────────────────────────────────────
    if mode == "1":
        banner("Mode 1 — Local network only")
        ip = get_local_ip()
        write_start_server_bat()
        register_task(TASK_SERVER, START_SERVER)
        start_server_now()
        url = f"http://127.0.0.1:{PORT}"
        net_url = f"http://{ip}:{PORT}"
        print(f"""
  ✓  Setup complete!

     Local URL  : {url}
     Network URL: {net_url}  ← open this on any phone on your WiFi

  The server will start automatically on every Windows boot.
""")
        open_browser(url)

    # ── Mode 2 ────────────────────────────────────────────────────────────────
    elif mode == "2":
        banner("Mode 2 — Free public HTTPS (trycloudflare.com)")
        ensure_cloudflared()
        write_start_server_bat()
        write_start_tunnel_bat()
        register_task(TASK_SERVER, START_SERVER)
        register_task(TASK_TUNNEL, START_TUNNEL, delay="0001:00")   # 1 min after server
        start_server_now()
        tunnel_url = start_quick_tunnel()
        if tunnel_url:
            print(f"""
  ✓  Setup complete!

     Public URL : {tunnel_url}
     (After reboot, check cloudflared-quick.log for the new URL)

  Opening in browser …
""")
            open_browser(tunnel_url)
        else:
            print("  Setup done but could not confirm tunnel URL — check cloudflared-quick.log.")

    # ── Mode 3 ────────────────────────────────────────────────────────────────
    elif mode == "3":
        write_start_server_bat()
        register_task(TASK_SERVER, START_SERVER)
        start_server_now()
        setup_named_tunnel()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n  Cancelled.")
