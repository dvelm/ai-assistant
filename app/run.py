"""Avvio dell'app: server locale + finestra Chrome in modalità app.

Uso:
    python run.py                # apre la finestra
    python run.py --no-window    # solo server (poi apri l'URL a mano)
    python run.py --port 8800
"""

from __future__ import annotations

import argparse
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

CHROME_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
]


def find_browser() -> str | None:
    for candidate in CHROME_CANDIDATES:
        if candidate and Path(candidate).exists():
            return candidate
    for name in ("chrome", "google-chrome", "chromium", "msedge"):
        found = shutil.which(name)
        if found:
            return found
    return None


def free_port(preferred: int) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind(("127.0.0.1", preferred))
            return preferred
        except OSError:
            pass
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def wait_healthy(url: str, timeout: float = 25.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url + "/api/health", timeout=1.5) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(0.25)
    return False


def open_window(url: str) -> str:
    browser = find_browser()
    if not browser:
        import webbrowser

        webbrowser.open(url)
        return "browser predefinito"
    profile = ROOT / "data" / "chrome-profile"
    profile.mkdir(parents=True, exist_ok=True)
    args = [
        browser,
        f"--app={url}",
        "--window-size=1500,940",
        "--window-position=60,40",
        f"--user-data-dir={profile}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-features=Translate",
        "--autoplay-policy=no-user-gesture-required",
    ]
    subprocess.Popen(args, close_fds=True)
    return Path(browser).name


def main() -> int:
    parser = argparse.ArgumentParser(description="Copilota live per call center")
    parser.add_argument("--port", type=int, default=8760)
    parser.add_argument("--no-window", action="store_true", help="avvia solo il server")
    parser.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args()

    from copilot import server

    port = free_port(args.port)
    url = f"http://{args.host}:{port}"

    if not args.no_window:
        def _later() -> None:
            if wait_healthy(url):
                try:
                    kind = open_window(url)
                    print(f"\n  Finestra aperta con {kind}: {url}\n")
                except Exception as exc:  # noqa: BLE001
                    print(f"  Non riesco ad aprire la finestra ({exc}). Apri {url}")
            else:
                print(f"  Server non risponde. Apri {url} a mano.")

        threading.Thread(target=_later, name="window", daemon=True).start()

    print("=" * 66)
    print("  COPILOTA LIVE — assistente realtime per call center")
    print(f"  URL: {url}")
    print("  Ctrl+C per chiudere")
    print("=" * 66)
    try:
        server.run(host=args.host, port=port)
    except KeyboardInterrupt:
        print("\nchiuso")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
