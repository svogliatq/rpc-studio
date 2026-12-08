import sys
import threading
import traceback
from pathlib import Path
from typing import Callable

from PIL import Image, ImageDraw
import pystray

from config import BUNDLE_DIR


def create_tray_icon_image() -> Image.Image:
    """Genera un'icona fallback con Pillow se il file icona non è disponibile."""
    size = 64
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((4, 4, 60, 60), radius=16, fill=(14, 19, 27, 255), outline=(186, 230, 253, 255), width=3)
    draw.rounded_rectangle((14, 20, 50, 44), radius=10, fill=(224, 242, 254, 255))
    draw.ellipse((20, 27, 28, 35), fill=(9, 12, 16, 255))
    draw.ellipse((36, 27, 44, 35), fill=(9, 12, 16, 255))
    draw.ellipse((43, 43, 59, 59), fill=(16, 185, 129, 255), outline=(9, 12, 16, 255), width=3)
    return image


def load_tray_icon_image() -> Image.Image:
    """Carica l'icona da _MEIPASS / executable dir, con fallback Pillow."""
    candidates = [
        BUNDLE_DIR / "static" / "icons" / "icon-192.png",
        BUNDLE_DIR / "static" / "icons" / "app.ico",
    ]
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        candidates.extend([
            exe_dir / "static" / "icons" / "icon-192.png",
            exe_dir / "_internal" / "static" / "icons" / "icon-192.png",
            exe_dir / "static" / "icons" / "app.ico",
            exe_dir / "_internal" / "static" / "icons" / "app.ico",
        ])

    for path in candidates:
        if path.exists():
            try:
                img = Image.open(path).convert("RGBA")
                return img.resize((64, 64), Image.Resampling.LANCZOS)
            except Exception:
                pass
    return create_tray_icon_image()


class TrayController:
    """Gestisce l'icona nella System Tray per l'esecuzione silenziosa in background."""

    def __init__(
        self,
        on_open_dashboard: Callable[[], None],
        on_toggle_pause: Callable[[], bool],
        on_reconnect: Callable[[], None],
        on_quit: Callable[[], None],
    ) -> None:
        self._on_open_dashboard = on_open_dashboard
        self._on_toggle_pause = on_toggle_pause
        self._on_reconnect = on_reconnect
        self._on_quit = on_quit
        self._is_paused = False
        self._icon = pystray.Icon(
            "RPCStudio",
            load_tray_icon_image(),
            "RPC Studio",
            menu=self._build_menu(),
        )

    def _build_menu(self) -> pystray.Menu:
        pause_label = "Riprendi RPC" if self._is_paused else "Pausa RPC"
        return pystray.Menu(
            pystray.MenuItem("Apri RPC Studio", self._handle_open, default=True),
            pystray.MenuItem(pause_label, self._handle_toggle_pause),
            pystray.MenuItem("Riconnetti a Discord", self._handle_reconnect),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Esci completamente", self._handle_quit),
        )

    def _handle_open(self, icon: pystray.Icon, item: pystray.MenuItem) -> None:
        self._on_open_dashboard()

    def _handle_toggle_pause(self, icon: pystray.Icon, item: pystray.MenuItem) -> None:
        self._is_paused = self._on_toggle_pause()
        icon.menu = self._build_menu()
        icon.update_menu()

    def _handle_reconnect(self, icon: pystray.Icon, item: pystray.MenuItem) -> None:
        self._on_reconnect()

    def _handle_quit(self, icon: pystray.Icon, item: pystray.MenuItem) -> None:
        try:
            icon.visible = False
            icon.stop()
        except Exception:
            pass
        self._on_quit()

    def _run_tray(self) -> None:
        try:
            def _setup(icon: pystray.Icon) -> None:
                icon.visible = True
                print("[RPC Studio] Icona System Tray visibile.", flush=True)

            self._icon.run(setup=_setup)
        except Exception:
            traceback.print_exc()

    def run_detached(self) -> threading.Thread:
        thread = threading.Thread(target=self._run_tray, name="SystemTray", daemon=True)
        thread.start()
        return thread

    def stop(self) -> None:
        try:
            self._icon.visible = False
            self._icon.stop()
        except Exception:
            pass
