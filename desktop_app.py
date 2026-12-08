import argparse
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path
from typing import Optional

from app import ServerRunner, app, app_config, rotation_manager, rpc_manager
from tray import TrayController


def is_port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.4)
        return s.connect_ex(("127.0.0.1", port)) == 0


def find_chromium_browser() -> Optional[str]:
    """Cerca Edge, Chrome o Brave su Windows per la modalità --app dedicata."""
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\Application\brave.exe"),
    ]
    for path in candidates:
        if path and Path(path).exists():
            return path
    for cmd in ("msedge", "chrome", "brave"):
        found = shutil.which(cmd)
        if found:
            return found
    return None


def open_app_window_browser(url: str) -> None:
    """Apre l'interfaccia in finestra app dedicata (Edge/Chrome/Brave --app) o browser predefinito."""
    browser_exe = find_chromium_browser()
    if browser_exe:
        try:
            subprocess.Popen([browser_exe, f"--app={url}"])
            return
        except OSError:
            pass
    webbrowser.open(url)


def wait_for_server(port: int, timeout: float = 5.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if is_port_in_use(port):
            return
        time.sleep(0.1)


def main() -> None:
    parser = argparse.ArgumentParser(description="RPC Studio Desktop")
    parser.add_argument("--minimized", action="store_true", help="Avvia solo nella System Tray")
    args = parser.parse_args()

    port = int(app_config.get("port", 5055))
    url = f"http://127.0.0.1:{port}"

    if is_port_in_use(port):
        if not args.minimized:
            open_app_window_browser(url)
        return

    server = ServerRunner(app, "0.0.0.0", port)
    server_thread = threading.Thread(target=server.serve_forever, name="FlaskServer", daemon=True)
    server_thread.start()
    wait_for_server(port)

    webview_mod = None
    try:
        import webview  # type: ignore

        webview_mod = webview
    except Exception:
        webview_mod = None

    webview_window = None

    def open_dashboard() -> None:
        if webview_window is not None:
            try:
                webview_window.show()
                webview_window.restore()
                return
            except Exception:
                pass
        open_app_window_browser(url)

    def toggle_pause() -> bool:
        if rpc_manager.get_status()["paused"]:
            rpc_manager.resume()
            return False
        rpc_manager.pause()
        return True

    def quit_app() -> None:
        if webview_window is not None:
            try:
                webview_window.destroy()
            except Exception:
                pass
        rotation_manager.shutdown()
        rpc_manager.shutdown()
        server.shutdown()
        os._exit(0)

    tray = TrayController(
        on_open_dashboard=open_dashboard,
        on_toggle_pause=toggle_pause,
        on_reconnect=rpc_manager.force_reconnect,
        on_quit=quit_app,
    )
    tray.run_detached()

    def handle_sig(signum, frame) -> None:
        tray.stop()
        quit_app()

    signal.signal(signal.SIGINT, handle_sig)
    signal.signal(signal.SIGTERM, handle_sig)

    if webview_mod is not None and not args.minimized:
        try:
            webview_window = webview_mod.create_window(
                "RPC Studio",
                url,
                width=1160,
                height=780,
                min_size=(380, 600),
                background_color="#080b10",
            )

            def on_closing() -> bool:
                try:
                    webview_window.hide()
                except Exception:
                    pass
                return False

            webview_window.events.closing += on_closing
            webview_mod.start()
        except Exception:
            webview_window = None
            open_app_window_browser(url)
    elif not args.minimized:
        open_app_window_browser(url)

    try:
        while True:
            time.sleep(1.0)
    except KeyboardInterrupt:
        tray.stop()
        quit_app()


if __name__ == "__main__":
    main()
