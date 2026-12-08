import copy
import json
import threading
import time
from typing import Any, Callable, Dict, List

from config import PRESETS_PATH

DEFAULT_PRESETS: Dict[str, Dict[str, Any]] = {
    "Chill": {
        "app_name": "Chill Session",
        "details": "Ascoltando musica lo-fi",
        "state": "In relax • {time}",
        "large_image": "chill_cover",
        "large_text": "Chill Vibes",
        "small_image": "status_online",
        "small_text": "Online da {uptime}",
        "timer_mode": "elapsed",
        "countdown_minutes": 30,
        "buttons": [
            {"label": "Playlist Lo-Fi", "url": "https://open.spotify.com"},
            {"label": "", "url": ""},
        ],
    },
    "Night Mode": {
        "app_name": "Night Owl",
        "details": "Sessione notturna 🌙",
        "state": "{day} • {time}",
        "large_image": "night_cover",
        "large_text": "Modalità Notte",
        "small_image": "moon_icon",
        "small_text": "Attivo da {uptime}",
        "timer_mode": "elapsed",
        "countdown_minutes": 60,
        "buttons": [],
    },
    "AFK": {
        "app_name": "Away From Keyboard",
        "details": "Momentaneamente assente",
        "state": "Torno tra poco • {time}",
        "large_image": "afk_cover",
        "large_text": "AFK",
        "small_image": "status_idle",
        "small_text": "In pausa",
        "timer_mode": "countdown",
        "countdown_minutes": 15,
        "buttons": [],
    },
    "Custom": {
        "app_name": "Custom Activity",
        "details": "Personalizza questo testo",
        "state": "Oggi è {day} ({time})",
        "large_image": "custom_cover",
        "large_text": "Custom RPC",
        "small_image": "status_online",
        "small_text": "Uptime: {uptime}",
        "timer_mode": "none",
        "countdown_minutes": 30,
        "buttons": [],
    },
}


class PresetStore:
    """Gestisce il salvataggio e caricamento dei preset in presets.json."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        if not PRESETS_PATH.exists():
            self.save_all(DEFAULT_PRESETS)

    def load_all(self) -> Dict[str, Dict[str, Any]]:
        with self._lock:
            if not PRESETS_PATH.exists():
                return copy.deepcopy(DEFAULT_PRESETS)
            try:
                with PRESETS_PATH.open("r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    return data
            except (json.JSONDecodeError, OSError):
                pass
            return copy.deepcopy(DEFAULT_PRESETS)

    def save_all(self, presets: Dict[str, Dict[str, Any]]) -> None:
        with self._lock:
            with PRESETS_PATH.open("w", encoding="utf-8") as f:
                json.dump(presets, f, indent=2, ensure_ascii=False)

    def upsert(self, name: str, activity: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
        presets = self.load_all()
        presets[name] = copy.deepcopy(activity)
        self.save_all(presets)
        return presets

    def delete(self, name: str) -> Dict[str, Dict[str, Any]]:
        presets = self.load_all()
        if name in presets:
            del presets[name]
            self.save_all(presets)
        return presets


class RotationManager:
    """Gestisce la rotazione automatica di frasi/immagini o preset ogni X secondi."""

    def __init__(
        self,
        initial_rotation: Dict[str, Any],
        preset_store: PresetStore,
        on_rotate: Callable[[Dict[str, Any], str], None],
    ) -> None:
        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()

        self._preset_store = preset_store
        self._on_rotate = on_rotate

        self.config: Dict[str, Any] = copy.deepcopy(initial_rotation)
        self._index: int = 0
        self._last_tick: float = 0.0

        self._thread = threading.Thread(target=self._run, name="RotationWorker", daemon=True)
        self._thread.start()

    def update_config(self, rotation_cfg: Dict[str, Any]) -> None:
        with self._lock:
            was_enabled = bool(self.config.get("enabled", False))
            self.config = copy.deepcopy(rotation_cfg)
            if not was_enabled and self.config.get("enabled", False):
                self._index = 0
                self._last_tick = 0.0
            self._wake_event.set()

    def get_status(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "enabled": bool(self.config.get("enabled", False)),
                "interval_seconds": max(15, int(self.config.get("interval_seconds", 30))),
                "mode": self.config.get("mode", "items"),
                "current_index": self._index,
            }

    def shutdown(self) -> None:
        self._stop_event.set()
        self._wake_event.set()
        self._thread.join(timeout=2.0)

    def _step(self) -> None:
        with self._lock:
            if not self.config.get("enabled", False):
                return
            mode = self.config.get("mode", "items")

            if mode == "presets":
                names: List[str] = [n for n in self.config.get("preset_names", []) if n]
                presets = self._preset_store.load_all()
                valid = [n for n in names if n in presets]
                if not valid:
                    return
                chosen_name = valid[self._index % len(valid)]
                self._index = (self._index + 1) % len(valid)
                payload = copy.deepcopy(presets[chosen_name])
                label = chosen_name
            else:
                items: List[Dict[str, Any]] = self.config.get("items", [])
                if not items:
                    return
                item = items[self._index % len(items)]
                self._index = (self._index + 1) % len(items)
                payload = copy.deepcopy(item)
                label = ""

        self._on_rotate(payload, label)

    def _run(self) -> None:
        while not self._stop_event.is_set():
            with self._lock:
                enabled = bool(self.config.get("enabled", False))
                interval = max(15, int(self.config.get("interval_seconds", 30)))
                elapsed = time.time() - self._last_tick

            if enabled and elapsed >= interval:
                self._last_tick = time.time()
                self._step()

            wait_time = 1.0 if enabled else 5.0
            self._wake_event.wait(timeout=wait_time)
            self._wake_event.clear()
