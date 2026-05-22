@echo off
echo ============================================================
echo  Ballistic Lab  ^|  Online Mode (Cloudflare Tunnel)
echo ============================================================
echo.

:: Start the Flask server in a separate window
start "Ballistic Lab Server" python launcher.py

:: Wait for Flask to come up
echo [*] Starting server...
timeout /t 3 /nobreak >nul

:: Start the Cloudflare tunnel — public URL will appear in this window
echo [*] Opening Cloudflare tunnel...
echo.
echo  Your PUBLIC URL will appear below (look for trycloudflare.com)
echo  Share that link with anyone — it works worldwide.
echo.
echo  Close this window to stop the tunnel.
echo ============================================================
echo.

"cloudflared.exe" tunnel --url http://localhost:5000
