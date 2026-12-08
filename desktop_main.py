import argparse
import json
import os
import signal
import socket
import sys
import threading
import time
import traceback
import urllib.request
import webbrowser
from pathlib import Path


def _get_log_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(os.getenv("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "RPC Studio"
    return Path(__file__).resolve().parent


def setup_logging() -> Path:
    """Reindirizza stdout/stderr su file log (essenziale con PyInstaller --windowed)."""
    log_dir = _get_log_dir()
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / "rpc_studio.log"
    log_file = open(log_path, "a", encoding="utf-8", buffering=1)
    if sys.stdout is None:
        sys.stdout = log_file
    if sys.stderr is None:
        sys.stderr = log_file
    return log_path


def write_startup_error(err_text: str) -> None:
    try:
        err_path = _get_log_dir() / "startup_error.log"
        err_path.write_text(err_text, encoding="utf-8")
    except Exception:
        pass


LOG_PATH = setup_logging()


def is_port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.4)
        return s.connect_ex(("127.0.0.1", port)) == 0


def wait_for_server(port: int, timeout: float = 5.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if is_port_in_use(port):
            return
        time.sleep(0.1)


def wake_existing_instance(port: int) -> None:
    url = f"http://127.0.0.1:{port}"
    try:
        req = urllib.request.Request(f"{url}/api/window/show", data=b"{}", method="POST")
        with urllib.request.urlopen(req, timeout=2.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if not data.get("has_window", False):
            webbrowser.open(url)
    except Exception as exc:
        print(f"[RPC Studio] Impossibile risvegliare istanza esistente: {exc}", flush=True)
        webbrowser.open(url)


def main() -> None:
    try:
        import webview

        from app import (
            ServerRunner,
            app,
            app_config,
            rotation_manager,
            rpc_manager,
            set_show_window_callback,
        )
        from tray import TrayController
    except Exception:
        err = traceback.format_exc()
        print(err, flush=True)
        write_startup_error(err)
        return

    parser = argparse.ArgumentParser(description="RPC Studio Desktop")
    parser.add_argument("--minimized", action="store_true", help="Avvia solo nella System Tray")
    args = parser.parse_args()

    port = int(app_config.get("port", 5055))
    url = f"http://127.0.0.1:{port}"

    if is_port_in_use(port):
        print(f"[RPC Studio] Porta {port} già attiva, risveglio finestra esistente.", flush=True)
        if not args.minimized:
            wake_existing_instance(port)
        return

    server = ServerRunner(app, "0.0.0.0", port)
    server_thread = threading.Thread(target=server.serve_forever, name="FlaskServer", daemon=True)
    server_thread.start()
    wait_for_server(port)
    print(f"[RPC Studio] Server avviato su 0.0.0.0:{port}", flush=True)

    window = webview.create_window(
        "RPC Studio",
        url,
        width=880,
        height=620,
        min_size=(720, 540),
        background_color="#080b10",
        maximized=False,
        hidden=args.minimized,
    )

    def open_dashboard() -> None:
        try:
            window.show()
            window.restore()
        except Exception as exc:
            print(f"[RPC Studio] Errore apertura finestra: {exc}", flush=True)

    set_show_window_callback(open_dashboard)

    def toggle_pause() -> bool:
        if rpc_manager.get_status()["paused"]:
            rpc_manager.resume()
            return False
        rpc_manager.pause()
        return True

    def quit_app() -> None:
        print("[RPC Studio] Chiusura completa richiesta.", flush=True)
        tray.stop()
        try:
            window.destroy()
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

    def on_closing() -> bool:
        print("[RPC Studio] Finestra nascosta nella System Tray.", flush=True)
        try:
            window.hide()
        except Exception as exc:
            print(f"[RPC Studio] Errore hide finestra: {exc}", flush=True)
        return False

    window.events.closing += on_closing

    def handle_sig(signum, frame) -> None:
        tray.stop()
        quit_app()

    signal.signal(signal.SIGINT, handle_sig)
    signal.signal(signal.SIGTERM, handle_sig)

    try:
        webview.start()
    except Exception:
        err = traceback.format_exc()
        print(err, flush=True)
        write_startup_error(err)
        webbrowser.open(url)
    finally:
        tray.stop()
        quit_app()


if __name__ == "__main__":
    main()
