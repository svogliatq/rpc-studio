import copy
import json
import threading
import time
from typing import Any, Callable, Dict, List

from config import DEFAULT_RPC_LOGO_URL, PRESETS_PATH

DEFAULT_PRESETS: Dict[str, Dict[str, Any]] = {
    "Chill": {
        "app_name": "RPC Studio",
        "details": "listening & taking it easy ♪",
        "state": "{cpu} • {ram}",
        "large_image": DEFAULT_RPC_LOGO_URL,
        "large_text": "RPC Studio",
        "small_image": "",
        "small_text": "",
        "timer_mode": "elapsed",
        "countdown_minutes": 30,
        "buttons": [],
    },
    "Night Mode": {
        "app_name": "RPC Studio",
        "details": "ᶻ 𝗓 𐰁 late night vibes ♡",
        "state": "{day} • {time}",
        "large_image": DEFAULT_RPC_LOGO_URL,
        "large_text": "RPC Studio",
        "small_image": "",
        "small_text": "",
        "timer_mode": "elapsed",
        "countdown_minutes": 60,
        "buttons": [],
    },
    "AFK": {
        "app_name": "RPC Studio",
        "details": "stepping away for a bit ✧",
        "state": "back soon • {time}",
        "large_image": DEFAULT_RPC_LOGO_URL,
        "large_text": "RPC Studio",
        "small_image": "",
        "small_text": "",
        "timer_mode": "countdown",
        "countdown_minutes": 15,
        "buttons": [],
    },
}


LEGACY_DEFAULT_DETAILS: Dict[str, str] = {
    "Chill": "Ascoltando musica lo-fi",
    "Night Mode": "Sessione notturna 🌙",
    "AFK": "Momentaneamente assente",
}

LOCALIZED_DEFAULT_PRESETS: Dict[str, Dict[str, Dict[str, str]]] = {
    "Chill": {
        "en": {"details": "listening & taking it easy ♪", "state": "{cpu} • {ram}"},
        "it": {"details": "in relax ascoltando musica ♪", "state": "{cpu} • {ram}"},
    },
    "Night Mode": {
        "en": {"details": "ᶻ 𝗓 𐰁 late night vibes ♡", "state": "{day} • {time}"},
        "it": {"details": "ᶻ 𝗓 𐰁 atmosfera notturna ♡", "state": "{day} • {time}"},
    },
    "AFK": {
        "en": {"details": "stepping away for a bit ✧", "state": "back soon • {time}"},
        "it": {"details": "momentaneamente assente ✧", "state": "torno tra poco • {time}"},
    },
}


def localize_preset_activity(name: str, activity: Dict[str, Any], language: str) -> Dict[str, Any]:
    """Adatta details/state dei 3 preset di default alla lingua attiva se non personalizzati."""
    result = dict(activity)
    variants = LOCALIZED_DEFAULT_PRESETS.get(name)
    if not variants:
        return result
    lang = "en" if str(language).lower() == "en" else "it"
    cur_details = str(result.get("details", "")).strip()
    cur_state = str(result.get("state", "")).strip()
    known_details = {v["details"] for v in variants.values()}
    known_states = {v["state"] for v in variants.values()}
    if cur_details in known_details and cur_state in known_states:
        result["details"] = variants[lang]["details"]
        result["state"] = variants[lang]["state"]
    return result


class PresetStore:
    """Gestisce il salvataggio e caricamento dei preset in presets.json."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        if not PRESETS_PATH.exists():
            self.save_all(DEFAULT_PRESETS)
        else:
            self._migrate_legacy_defaults()

    def _migrate_legacy_defaults(self) -> None:
        """Aggiorna i vecchi preset di default non personalizzati preservando quelli dell'utente."""
        presets = self.load_all()
        changed = False
        for name, legacy_details in LEGACY_DEFAULT_DETAILS.items():
            if (
                name in presets
                and isinstance(presets[name], dict)
                and str(presets[name].get("details", "")).strip() == legacy_details
            ):
                presets[name] = copy.deepcopy(DEFAULT_PRESETS[name])
                changed = True
        if (
            "Custom" in presets
            and isinstance(presets["Custom"], dict)
            and str(presets["Custom"].get("details", "")).strip() == "Personalizza questo testo"
        ):
            del presets["Custom"]
            changed = True
        if changed:
            self.save_all(presets)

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
