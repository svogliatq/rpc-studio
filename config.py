import ctypes
import json
import locale
import os
import sys
from pathlib import Path
from typing import Any, Dict

from dotenv import load_dotenv, set_key

APP_VERSION = "1.0.5"
DEFAULT_UPDATE_MANIFEST_URL = "https://raw.githubusercontent.com/svogliatq/rpc-studio/main/version.json"
DEFAULT_RPC_LOGO_URL = "https://raw.githubusercontent.com/svogliatq/rpc-studio/main/static/icons/icon-512.png"


def detect_system_language() -> str:
    """Rileva la lingua di sistema ('it' se italiano, altrimenti 'en')."""
    try:
        if os.name == "nt":
            lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            return "it" if (lang_id & 0xFF) == 0x10 else "en"
        loc = (locale.getlocale()[0] or "").lower()
        return "it" if loc.startswith("it") else "en"
    except Exception:
        return "en"


def get_data_dir() -> Path:
    """Cartella persistente per config.json, presets.json, .env e assets_custom/."""
    if getattr(sys, "frozen", False):
        local_app_data = Path(os.getenv("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
        data_dir = local_app_data / "RPC Studio"
        data_dir.mkdir(parents=True, exist_ok=True)
        return data_dir
    return Path(__file__).resolve().parent


def get_bundle_dir() -> Path:
    """Cartella delle risorse statiche (templates/ e static/), inclusa _MEIPASS in PyInstaller."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    return Path(__file__).resolve().parent


BASE_DIR = get_data_dir()
BUNDLE_DIR = get_bundle_dir()
ENV_PATH = BASE_DIR / ".env"
CONFIG_PATH = BASE_DIR / "config.json"
PRESETS_PATH = BASE_DIR / "presets.json"
ASSETS_DIR = BASE_DIR / "assets_custom"

AUTOSTART_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
AUTOSTART_VALUE_NAME = "RPCStudio"

DEFAULT_CONFIG: Dict[str, Any] = {
    "client_id": "",
    "app_name": "Visual Studio Code",
    "port": 5055,
    "auto_connect": True,
    "keep_timer_on_preset_change": True,
    "persistent_timer": True,
    "start_timestamp": None,
    "active_preset": "Chill",
    "active_profile": "Default",
    "language": detect_system_language(),
    "update_manifest_url": DEFAULT_UPDATE_MANIFEST_URL,
    "ui_theme": "midnight-oled",
    "banner_color": "#5865f2",
    "profiles": {},
    "activity": {
        "app_name": "RPC Studio",
        "details": "listening & taking it easy ♪",
        "state": "{cpu} • {ram}",
        "large_image": DEFAULT_RPC_LOGO_URL,
        "large_text": "RPC Studio",
        "small_image": "",
        "small_text": "",
        "timer_mode": "elapsed",
        "countdown_minutes": 30,
        "buttons": [
            {"label": "", "url": ""},
            {"label": "", "url": ""},
        ],
    },
    "rotation": {
        "enabled": False,
        "interval_seconds": 30,
        "mode": "items",
        "preset_names": ["Chill", "Night Mode", "AFK"],
        "items": [
            {
                "details": "Esplorando nuovi progetti",
                "state": "Uptime: {uptime} • {day}",
                "large_image": "",
                "large_text": "",
                "small_image": "",
                "small_text": "",
            },
            {
                "details": "Pausa caffè ☕",
                "state": "Torno subito • {time}",
                "large_image": "",
                "large_text": "",
                "small_image": "",
                "small_text": "",
            },
        ],
    },
}


LEGACY_ROTATION_DEAD_KEYS = {"chill_cover", "status_online", "afk_cover", "status_idle", "night_cover", "moon_icon"}

LOCALIZED_DEFAULT_ROTATION_ITEMS = [
    {
        "it": {"details": "Esplorando nuovi progetti", "state": "Uptime: {uptime} • {day}"},
        "en": {"details": "Exploring new projects", "state": "Uptime: {uptime} • {day}"},
    },
    {
        "it": {"details": "Pausa caffè ☕", "state": "Torno subito • {time}"},
        "en": {"details": "Coffee break ☕", "state": "Be right back • {time}"},
    },
]


def localize_rotation_items(items: Any, language: str) -> Any:
    """Traduce le righe di default della rotazione dinamica alla lingua attiva e pulisce le vecchie chiavi fittizie."""
    if not isinstance(items, list):
        return items
    lang = "en" if str(language).lower() == "en" else "it"
    updated = []
    for item in items:
        if not isinstance(item, dict):
            updated.append(item)
            continue
        row = dict(item)
        if str(row.get("large_image", "")).strip() in LEGACY_ROTATION_DEAD_KEYS:
            row["large_image"] = ""
        if str(row.get("small_image", "")).strip() in LEGACY_ROTATION_DEAD_KEYS:
            row["small_image"] = ""
        cur_d = str(row.get("details", "")).strip()
        cur_s = str(row.get("state", "")).strip()
        for pair in LOCALIZED_DEFAULT_ROTATION_ITEMS:
            known_d = {v["details"] for v in pair.values()}
            known_s = {v["state"] for v in pair.values()}
            if cur_d in known_d and cur_s in known_s:
                row["details"] = pair[lang]["details"]
                row["state"] = pair[lang]["state"]
                break
        updated.append(row)
    return updated


def load_env() -> None:
    """Carica le variabili dal file .env se presente."""
    if ENV_PATH.exists():
        load_dotenv(dotenv_path=ENV_PATH, override=True)


def deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    """Unisce ricorsivamente due dizionari mantenendo i valori di default mancanti."""
    result = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def load_config() -> Dict[str, Any]:
    """Carica config.json unendolo con i default e con eventuali variabili .env."""
    load_env()
    config = dict(DEFAULT_CONFIG)
    if CONFIG_PATH.exists():
        try:
            with CONFIG_PATH.open("r", encoding="utf-8") as f:
                user_cfg = json.load(f)
            if isinstance(user_cfg, dict):
                config = deep_merge(DEFAULT_CONFIG, user_cfg)
        except (json.JSONDecodeError, OSError):
            pass

    env_client_id = os.getenv("DISCORD_CLIENT_ID", "").strip()
    if env_client_id:
        config["client_id"] = env_client_id

    env_port = os.getenv("APP_PORT", "").strip()
    if env_port.isdigit():
        config["port"] = int(env_port)

    env_update_url = os.getenv("UPDATE_MANIFEST_URL", "").strip()
    if env_update_url:
        config["update_manifest_url"] = env_update_url
    elif not str(config.get("update_manifest_url", "")).strip():
        config["update_manifest_url"] = DEFAULT_UPDATE_MANIFEST_URL

    if not config.get("profiles"):
        active_name = config.get("active_profile") or "Default"
        config["active_profile"] = active_name
        config["profiles"] = {
            active_name: {
                "client_id": config.get("client_id", ""),
                "active_preset": config.get("active_preset", "Custom"),
                "activity": dict(config.get("activity", {})),
            }
        }

    if isinstance(config.get("rotation"), dict) and "items" in config["rotation"]:
        orig_items = config["rotation"]["items"]
        new_items = localize_rotation_items(orig_items, config.get("language", "it"))
        if new_items != orig_items:
            config["rotation"]["items"] = new_items
            if CONFIG_PATH.exists():
                try:
                    save_config(config)
                except OSError:
                    pass

    return config


def save_config(config: Dict[str, Any]) -> None:
    """Salva la configurazione su config.json e aggiorna DISCORD_CLIENT_ID in .env."""
    with CONFIG_PATH.open("w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)

    client_id = str(config.get("client_id", "")).strip()
    if not ENV_PATH.exists():
        ENV_PATH.write_text(f"DISCORD_CLIENT_ID={client_id}\nAPP_PORT={config.get('port', 5055)}\n", encoding="utf-8")
    else:
        set_key(str(ENV_PATH), "DISCORD_CLIENT_ID", client_id)


def is_windows() -> bool:
    return sys.platform.startswith("win")


def get_dashboard_pin() -> str:
    """Restituisce il PIN opzionale configurato in .env (DASHBOARD_PIN)."""
    load_env()
    return os.getenv("DASHBOARD_PIN", "").strip()


def get_autostart_command() -> str:
    """Restituisce il comando da registrare per l'avvio automatico silenzioso su Windows."""
    if getattr(sys, "frozen", False):
        return f'"{Path(sys.executable).resolve()}" --minimized'
    vbs_script = BASE_DIR / "start_silent.vbs"
    if vbs_script.exists():
        return f'wscript.exe "{vbs_script}"'
    python_exe = Path(sys.executable)
    pythonw_exe = python_exe.with_name("pythonw.exe")
    executable = pythonw_exe if pythonw_exe.exists() else python_exe
    app_script = BASE_DIR / "app.py"
    return f'"{executable}" "{app_script}" --minimized'


def is_autostart_enabled() -> bool:
    """Verifica se l'avvio automatico con Windows è attivo nel Registro."""
    if not is_windows():
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_REG_PATH, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, AUTOSTART_VALUE_NAME)
            return True
    except OSError:
        return False


def set_autostart(enabled: bool) -> bool:
    """Abilita o disabilita l'avvio automatico con Windows tramite HKCU Run."""
    if not is_windows():
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_REG_PATH, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, AUTOSTART_VALUE_NAME, 0, winreg.REG_SZ, get_autostart_command())
            else:
                try:
                    winreg.DeleteValue(key, AUTOSTART_VALUE_NAME)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False
