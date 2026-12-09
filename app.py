import argparse
import hashlib
import hmac
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path
from typing import Any, Dict, List, Tuple

from flask import Flask, jsonify, redirect, render_template, request, send_from_directory, session
from werkzeug.serving import make_server
from werkzeug.utils import secure_filename

from config import (
    APP_VERSION,
    ASSETS_DIR,
    BASE_DIR,
    BUNDLE_DIR,
    DEFAULT_RPC_LOGO_URL,
    get_dashboard_pin,
    is_autostart_enabled,
    is_windows,
    load_config,
    localize_rotation_items,
    save_config,
    set_autostart,
)
from presets import PresetStore, RotationManager, localize_preset_activity
from rpc_manager import RPCManager, get_live_system_vars
from tray import TrayController

ALLOWED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
ASSETS_DIR.mkdir(parents=True, exist_ok=True)
ASSETS_META_PATH = BASE_DIR / "assets_meta.json"


def load_assets_meta() -> Dict[str, str]:
    if ASSETS_META_PATH.exists():
        try:
            data = json.loads(ASSETS_META_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except (json.JSONDecodeError, OSError):
            pass
    return {}


def save_assets_meta(meta: Dict[str, str]) -> None:
    ASSETS_META_PATH.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")


def upload_to_public_host(file_path: Path) -> str:
    """Carica un'immagine su un host pubblico senza auth (catbox.moe) con fallback silenzioso."""
    boundary = f"----RPCStudioBoundary{int(time.time() * 1000)}"
    raw = file_path.read_bytes()
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="reqtype"\r\n\r\nfileupload\r\n'
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="fileToUpload"; filename="{file_path.name}"\r\n'
        f"Content-Type: application/octet-stream\r\n\r\n"
    ).encode("utf-8") + raw + f"\r\n--{boundary}--\r\n".encode("utf-8")

    req = urllib.request.Request(
        "https://catbox.moe/user/api.php",
        data=body,
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "User-Agent": f"RPC-Studio/{APP_VERSION}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=8.0) as resp:
            url = resp.read().decode("utf-8").strip()
            if url.startswith("https://"):
                return url
    except Exception:
        pass
    return ""

app = Flask(
    __name__,
    template_folder=str(BUNDLE_DIR / "templates"),
    static_folder=str(BUNDLE_DIR / "static"),
)
app.secret_key = hashlib.sha256(
    f"discord-rpc-studio:{ASSETS_DIR}:{get_dashboard_pin()}".encode("utf-8")
).hexdigest()

config_lock = threading.RLock()
app_config: Dict[str, Any] = load_config()
if app_config.get("persistent_timer", True) and not app_config.get("start_timestamp"):
    app_config["start_timestamp"] = int(time.time())
    save_config(app_config)

preset_store = PresetStore()
rpc_manager = RPCManager(app_config)


def list_custom_assets() -> List[Dict[str, str]]:
    """Restituisce l'elenco delle immagini salvate in assets_custom/ con Asset Key e URL pubblico."""
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    meta = load_assets_meta()
    items: List[Dict[str, str]] = []
    for path in sorted(ASSETS_DIR.iterdir(), key=lambda p: p.name.lower()):
        if path.is_file() and path.suffix.lower() in ALLOWED_IMAGE_EXTS:
            key = re.sub(r"[^a-z0-9_]+", "_", path.stem.lower()).strip("_") or path.stem.lower()
            items.append({
                "filename": path.name,
                "key": key,
                "url": f"/assets_custom/{path.name}",
                "public_url": meta.get(path.name, ""),
            })
    return items


def handle_rotation_step(payload: Dict[str, Any], preset_label: str) -> None:
    """Callback invocata dal RotationManager ad ogni cambio automatico."""
    with config_lock:
        current = dict(app_config.get("activity", {}))
        if preset_label:
            merged = dict(payload)
            app_config["active_preset"] = preset_label
        else:
            merged = dict(current)
            for key in ("details", "state", "large_image", "large_text", "small_image", "small_text"):
                if key in payload:
                    merged[key] = payload[key]
        app_config["activity"] = merged
        save_config(app_config)
        persistent = bool(app_config.get("persistent_timer", True))
        reset_timer = (
            not persistent
            and bool(preset_label)
            and not bool(app_config.get("keep_timer_on_preset_change", False))
        )

    rpc_manager.update_activity(merged, reset_timer=reset_timer)


rotation_manager = RotationManager(
    app_config.get("rotation", {}),
    preset_store=preset_store,
    on_rotate=handle_rotation_step,
)


@app.before_request
def require_pin_if_configured():
    pin = get_dashboard_pin()
    if not pin:
        return None

    open_paths = {"/login", "/api/auth/login", "/sw.js"}
    if request.path in open_paths or request.path.startswith("/static/"):
        return None

    if session.get("authenticated") is True:
        return None

    if request.path.startswith("/api/"):
        return jsonify({"ok": False, "error": "Autenticazione PIN richiesta"}), 401
    return redirect("/login")


@app.route("/sw.js")
def service_worker():
    return send_from_directory(app.static_folder, "sw.js", mimetype="application/javascript")


@app.route("/login")
def login_page():
    if not get_dashboard_pin() or session.get("authenticated") is True:
        return redirect("/")
    return render_template("login.html")


@app.route("/api/auth/login", methods=["POST"])
def api_login():
    expected = get_dashboard_pin()
    if not expected:
        session["authenticated"] = True
        return jsonify({"ok": True})

    data = request.get_json(silent=True) or {}
    provided = str(data.get("pin", ""))
    if hmac.compare_digest(provided, expected):
        session["authenticated"] = True
        return jsonify({"ok": True})
    return jsonify({"ok": False, "error": "PIN errato"}), 401


@app.route("/api/auth/logout", methods=["POST"])
def api_logout():
    session.clear()
    return jsonify({"ok": True})


@app.route("/")
def index():
    return render_template("index.html", pin_enabled=bool(get_dashboard_pin()))


@app.route("/api/state", methods=["GET"])
def api_get_state():
    vars_param = request.args.get("vars", "").strip()
    needed_vars = {v.strip() for v in vars_param.split(",") if v.strip() in {"date", "day", "cpu", "ram"}}
    with config_lock:
        act = app_config.get("activity") or {}
        combined = " ".join(str(act.get(k, "")) for k in ("details", "state", "large_text", "small_text"))
        for tok, key in (("{cpu}", "cpu"), ("{ram}", "ram")):
            if tok in combined:
                needed_vars.add(key)
        live_vars = get_live_system_vars(needed_vars, language=app_config.get("language", "it")) if needed_vars else {}
        return jsonify({
            "app_version": APP_VERSION,
            "default_logo_url": DEFAULT_RPC_LOGO_URL,
            "live_vars": live_vars,
            "config": app_config,
            "rpc": rpc_manager.get_status(),
            "preview": rpc_manager.render_preview(),
            "presets": preset_store.load_all(),
            "assets": list_custom_assets(),
            "rotation": rotation_manager.get_status(),
            "autostart": {
                "supported": is_windows(),
                "enabled": is_autostart_enabled(),
            },
        })


def fetch_discord_app_name(client_id: str) -> str:
    """Recupera il nome pubblico dell'applicazione dal Discord API usando l'Application ID."""
    if not client_id or not client_id.isdigit():
        return ""
    try:
        req = urllib.request.Request(
            f"https://discord.com/api/v10/applications/{client_id}/rpc",
            headers={"User-Agent": f"RPCStudio/{APP_VERSION}"},
        )
        with urllib.request.urlopen(req, timeout=4) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            return str(payload.get("name") or "").strip()
    except Exception:
        return ""


@app.route("/api/client-id", methods=["POST"])
def api_set_client_id():
    data = request.get_json(silent=True) or {}
    client_id = str(data.get("client_id", "")).strip()
    connect_now = bool(data.get("connect_now", True))
    synced_name = fetch_discord_app_name(client_id)
    with config_lock:
        app_config["client_id"] = client_id
        app_config["auto_connect"] = connect_now
        if synced_name:
            activity = dict(app_config.get("activity") or {})
            activity["app_name"] = synced_name
            app_config["activity"] = activity
        save_config(app_config)
    rpc_manager.set_client_id(client_id, connect_now=connect_now)
    return jsonify({"ok": True, "rpc": rpc_manager.get_status(), "app_name": synced_name})


@app.route("/api/activity", methods=["POST"])
def api_update_activity():
    data = request.get_json(silent=True) or {}
    activity = data.get("activity", {})
    reset_timer = bool(data.get("reset_timer", False))
    keep_timer = data.get("keep_timer_on_preset_change")

    with config_lock:
        app_config["activity"] = activity
        if keep_timer is not None:
            app_config["keep_timer_on_preset_change"] = bool(keep_timer)
        app_config["active_preset"] = data.get("active_preset", app_config.get("active_preset", "Custom"))
        save_config(app_config)

    rpc_manager.update_activity(activity, reset_timer=reset_timer)
    return jsonify({
        "ok": True,
        "preview": rpc_manager.render_preview(),
        "rpc": rpc_manager.get_status(),
    })


@app.route("/api/timer/reset", methods=["POST"])
def api_reset_timer():
    new_ts = rpc_manager.reset_timer()
    with config_lock:
        app_config["start_timestamp"] = new_ts
        save_config(app_config)
    return jsonify({
        "ok": True,
        "start_timestamp": new_ts,
        "preview": rpc_manager.render_preview(),
        "rpc": rpc_manager.get_status(),
    })


@app.route("/api/timer/settings", methods=["POST"])
def api_timer_settings():
    data = request.get_json(silent=True) or {}
    persistent = bool(data.get("persistent_timer", True))
    keep_timer = data.get("keep_timer_on_preset_change")
    new_ts = rpc_manager.set_persistent_timer(persistent)
    with config_lock:
        app_config["persistent_timer"] = persistent
        if persistent and not app_config.get("start_timestamp"):
            app_config["start_timestamp"] = new_ts
        if keep_timer is not None:
            app_config["keep_timer_on_preset_change"] = bool(keep_timer)
        save_config(app_config)
    return jsonify({
        "ok": True,
        "persistent_timer": persistent,
        "start_timestamp": app_config.get("start_timestamp"),
        "rpc": rpc_manager.get_status(),
    })


@app.route("/api/rpc/pause", methods=["POST"])
def api_pause_rpc():
    rpc_manager.pause()
    return jsonify({"ok": True, "rpc": rpc_manager.get_status()})


@app.route("/api/rpc/resume", methods=["POST"])
def api_resume_rpc():
    rpc_manager.resume()
    return jsonify({"ok": True, "rpc": rpc_manager.get_status()})


@app.route("/api/rpc/reconnect", methods=["POST"])
def api_reconnect_rpc():
    rpc_manager.force_reconnect()
    return jsonify({"ok": True, "rpc": rpc_manager.get_status()})


_show_window_callback = None


def set_show_window_callback(cb) -> None:
    global _show_window_callback
    _show_window_callback = cb


@app.route("/api/window/show", methods=["POST"])
def api_show_window():
    has_window = _show_window_callback is not None
    if _show_window_callback is not None:
        try:
            _show_window_callback()
        except Exception:
            pass
    return jsonify({"ok": True, "has_window": has_window})


@app.route("/api/presets", methods=["POST"])
def api_save_preset():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    activity = data.get("activity")
    if not name:
        return jsonify({"ok": False, "error": "Nome preset obbligatorio"}), 400
    if not isinstance(activity, dict):
        with config_lock:
            activity = dict(app_config.get("activity", {}))
    presets = preset_store.upsert(name, activity)
    with config_lock:
        app_config["active_preset"] = name
        save_config(app_config)
    return jsonify({"ok": True, "presets": presets, "active_preset": name})


@app.route("/api/presets/<name>", methods=["DELETE"])
def api_delete_preset(name: str):
    presets = preset_store.delete(name)
    return jsonify({"ok": True, "presets": presets})


@app.route("/api/presets/apply", methods=["POST"])
def api_apply_preset():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    presets = preset_store.load_all()
    if name not in presets:
        return jsonify({"ok": False, "error": "Preset non trovato"}), 404

    raw_activity = dict(presets[name])
    with config_lock:
        lang = app_config.get("language", "it")
        activity = localize_preset_activity(name, raw_activity, lang)
        app_config["activity"] = activity
        app_config["active_preset"] = name
        save_config(app_config)
        persistent = bool(app_config.get("persistent_timer", True))
        reset_timer = not persistent and not bool(app_config.get("keep_timer_on_preset_change", False))

    rpc_manager.update_activity(activity, reset_timer=reset_timer)
    return jsonify({
        "ok": True,
        "activity": activity,
        "active_preset": name,
        "preview": rpc_manager.render_preview(),
    })


@app.route("/api/rotation", methods=["POST"])
def api_update_rotation():
    data = request.get_json(silent=True) or {}
    with config_lock:
        app_config["rotation"] = data
        save_config(app_config)
    rotation_manager.update_config(data)
    return jsonify({"ok": True, "rotation": rotation_manager.get_status()})


@app.route("/api/assets", methods=["GET", "POST"])
def api_assets():
    if request.method == "GET":
        return jsonify({"ok": True, "assets": list_custom_assets()})

    files = request.files.getlist("files") or request.files.getlist("file")
    if not files:
        return jsonify({"ok": False, "error": "Nessun file selezionato"}), 400

    saved: List[str] = []
    meta = load_assets_meta()
    for f in files:
        safe_name = secure_filename(f.filename or "")
        if not safe_name:
            continue
        ext = Path(safe_name).suffix.lower()
        if ext not in ALLOWED_IMAGE_EXTS:
            continue
        dest = ASSETS_DIR / safe_name
        f.save(dest)
        public_url = upload_to_public_host(dest)
        if public_url:
            meta[safe_name] = public_url
        saved.append(safe_name)

    save_assets_meta(meta)
    if not saved:
        return jsonify({"ok": False, "error": "Formato non supportato (usa PNG, JPG, WEBP o GIF)"}), 400

    return jsonify({"ok": True, "saved": saved, "assets": list_custom_assets()})


@app.route("/api/assets/<path:filename>", methods=["DELETE"])
def api_delete_asset(filename: str):
    safe_name = secure_filename(filename)
    target = ASSETS_DIR / safe_name
    if target.exists() and target.is_file():
        target.unlink()
    return jsonify({"ok": True, "assets": list_custom_assets()})


@app.route("/assets_custom/<path:filename>", methods=["GET"])
def serve_custom_asset(filename: str):
    return send_from_directory(ASSETS_DIR, filename)


def _parse_version(ver: str) -> Tuple[int, ...]:
    nums = re.findall(r"\d+", str(ver))
    return tuple(int(n) for n in nums) if nums else (0,)


@app.route("/api/check-update", methods=["GET"])
def api_check_update():
    with config_lock:
        manifest_url = str(app_config.get("update_manifest_url", "")).strip()

    if not manifest_url:
        return jsonify({
            "ok": True,
            "configured": False,
            "current_version": APP_VERSION,
            "update_available": False,
            "message": "Nessun URL di aggiornamento configurato.",
        })

    try:
        req = urllib.request.Request(
            manifest_url,
            headers={"User-Agent": f"RPC-Studio/{APP_VERSION}"},
        )
        with urllib.request.urlopen(req, timeout=4.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        latest = str(data.get("version") or data.get("latest_version") or APP_VERSION).strip()
        download_url = str(data.get("download_url") or data.get("url") or "").strip()
        notes = str(data.get("notes") or data.get("changelog") or "").strip()
        available = _parse_version(latest) > _parse_version(APP_VERSION)
        return jsonify({
            "ok": True,
            "configured": True,
            "current_version": APP_VERSION,
            "latest_version": latest,
            "update_available": available,
            "download_url": download_url,
            "notes": notes,
        })
    except Exception:
        return jsonify({
            "ok": True,
            "configured": True,
            "current_version": APP_VERSION,
            "update_available": False,
            "message": "Controllo offline o manifest non raggiungibile.",
        })


update_progress_lock = threading.Lock()
update_progress: Dict[str, Any] = {
    "status": "idle",
    "percent": 0,
    "message": "",
}


@app.route("/api/update-progress", methods=["GET"])
def api_update_progress():
    with update_progress_lock:
        return jsonify(dict(update_progress))


@app.route("/api/install-update", methods=["POST"])
def api_install_update():
    data = request.get_json(silent=True) or {}
    download_url = str(data.get("download_url", "")).strip()

    if not download_url:
        with config_lock:
            manifest_url = str(app_config.get("update_manifest_url", "")).strip()
        if manifest_url:
            try:
                req = urllib.request.Request(
                    manifest_url,
                    headers={"User-Agent": f"RPC-Studio/{APP_VERSION}"},
                )
                with urllib.request.urlopen(req, timeout=5.0) as resp:
                    manifest = json.loads(resp.read().decode("utf-8"))
                download_url = str(manifest.get("download_url") or manifest.get("url") or "").strip()
            except Exception:
                pass

    if not download_url or not download_url.startswith(("http://", "https://")):
        return jsonify({"ok": False, "error": "URL di download non valido o non disponibile"}), 400

    with update_progress_lock:
        if update_progress["status"] in ("downloading", "installing"):
            return jsonify({"ok": True, "already_running": True})
        update_progress["status"] = "downloading"
        update_progress["percent"] = 0
        update_progress["message"] = "Download aggiornamento in corso..."

    def _download_and_install() -> None:
        temp_installer = Path(tempfile.gettempdir()) / "RPC-Studio-Setup-Update.exe"
        try:
            req = urllib.request.Request(
                download_url,
                headers={"User-Agent": f"RPC-Studio/{APP_VERSION}"},
            )
            with urllib.request.urlopen(req, timeout=60.0) as resp:
                total = int(resp.headers.get("Content-Length") or 0)
                downloaded = 0
                with temp_installer.open("wb") as out:
                    while True:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        out.write(chunk)
                        downloaded += len(chunk)
                        if total > 0:
                            pct = min(99, int(downloaded * 100 / total))
                            with update_progress_lock:
                                update_progress["percent"] = pct

            with update_progress_lock:
                update_progress["status"] = "installing"
                update_progress["percent"] = 100
                update_progress["message"] = "Installazione silenziosa in corso..."

            time.sleep(0.8)
            subprocess.Popen(
                [str(temp_installer), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"],
                close_fds=True,
            )
            time.sleep(0.3)
            os._exit(0)
        except Exception as exc:
            with update_progress_lock:
                update_progress["status"] = "error"
                update_progress["message"] = f"Errore durante l'aggiornamento: {exc}"

    threading.Thread(target=_download_and_install, name="AutoUpdater", daemon=True).start()
    return jsonify({"ok": True})


@app.route("/api/profiles", methods=["POST"])
def api_save_profile():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    if not name:
        return jsonify({"ok": False, "error": "Nome profilo obbligatorio"}), 400

    with config_lock:
        profiles = dict(app_config.get("profiles", {}))
        client_id = str(data.get("client_id", app_config.get("client_id", ""))).strip()
        active_preset = str(data.get("active_preset", app_config.get("active_preset", "Custom"))).strip()
        activity = data.get("activity")
        if not isinstance(activity, dict):
            activity = dict(app_config.get("activity", {}))

        profiles[name] = {
            "client_id": client_id,
            "active_preset": active_preset,
            "activity": activity,
        }
        app_config["profiles"] = profiles
        app_config["active_profile"] = name
        save_config(app_config)

    return jsonify({
        "ok": True,
        "profiles": profiles,
        "active_profile": name,
    })


@app.route("/api/profiles/switch", methods=["POST"])
def api_switch_profile():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    with config_lock:
        profiles = app_config.get("profiles", {})
        if name not in profiles:
            return jsonify({"ok": False, "error": "Profilo non trovato"}), 404
        profile = dict(profiles[name])
        client_id = str(profile.get("client_id", "")).strip()
        activity = dict(profile.get("activity", app_config.get("activity", {})))
        active_preset = str(profile.get("active_preset", "Custom"))

        app_config["active_profile"] = name
        app_config["client_id"] = client_id
        app_config["active_preset"] = active_preset
        app_config["activity"] = activity
        app_config["auto_connect"] = True
        save_config(app_config)
        persistent = bool(app_config.get("persistent_timer", True))
        reset_timer = not persistent and not bool(app_config.get("keep_timer_on_preset_change", False))

    rpc_manager.set_client_id(client_id, connect_now=True)
    rpc_manager.update_activity(activity, reset_timer=reset_timer)
    return jsonify({
        "ok": True,
        "active_profile": name,
        "config": app_config,
        "rpc": rpc_manager.get_status(),
        "preview": rpc_manager.render_preview(),
    })


@app.route("/api/profiles/<path:name>", methods=["DELETE"])
def api_delete_profile(name: str):
    with config_lock:
        profiles = dict(app_config.get("profiles", {}))
        if name in profiles:
            del profiles[name]
            app_config["profiles"] = profiles
            if app_config.get("active_profile") == name:
                app_config["active_profile"] = next(iter(profiles.keys()), "")
            save_config(app_config)
    return jsonify({
        "ok": True,
        "profiles": app_config.get("profiles", {}),
        "active_profile": app_config.get("active_profile", ""),
    })


@app.route("/api/discord-user/sync", methods=["POST"])
def api_sync_discord_user():
    result = rpc_manager.sync_discord_user_cosmetics(wait=True)
    return jsonify({
        "ok": result.get("ok", False),
        "message": result.get("message", ""),
        "rpc": rpc_manager.get_status(),
    })


@app.route("/api/ui-prefs", methods=["POST"])
def api_ui_prefs():
    data = request.get_json(silent=True) or {}
    updated_activity = None
    updated_rotation = None
    with config_lock:
        if "ui_theme" in data:
            app_config["ui_theme"] = str(data["ui_theme"]).strip() or "midnight-oled"
        if "language" in data:
            lang = str(data["language"]).strip().lower()
            app_config["language"] = "it" if lang == "it" else "en"
            rpc_manager.set_language(app_config["language"])
            active_name = str(app_config.get("active_preset", ""))
            cur_act = dict(app_config.get("activity") or {})
            localized_act = localize_preset_activity(active_name, cur_act, app_config["language"])
            if localized_act != cur_act:
                app_config["activity"] = localized_act
                updated_activity = localized_act
            rot = dict(app_config.get("rotation") or {})
            if "items" in rot:
                new_items = localize_rotation_items(rot["items"], app_config["language"])
                if new_items != rot["items"]:
                    rot["items"] = new_items
                    app_config["rotation"] = rot
                    updated_rotation = rot
        if "banner_color" in data:
            app_config["banner_color"] = str(data["banner_color"]).strip() or "#5865f2"
        if "custom_banner_url" in data:
            app_config["custom_banner_url"] = str(data["custom_banner_url"]).strip()
        if "custom_decoration_url" in data:
            app_config["custom_decoration_url"] = str(data["custom_decoration_url"]).strip()
        if "preview_status" in data:
            app_config["preview_status"] = str(data["preview_status"]).strip() or "online"
        if "preview_subtitle" in data:
            app_config["preview_subtitle"] = str(data["preview_subtitle"]).strip()
        if "preview_clan_tag" in data:
            app_config["preview_clan_tag"] = str(data["preview_clan_tag"]).strip()
        if "preview_custom_status" in data:
            app_config["preview_custom_status"] = str(data["preview_custom_status"]).strip()
        if "profile_effect_preset" in data:
            app_config["profile_effect_preset"] = str(data["profile_effect_preset"]).strip() or "none"
        if "profile_effect_url" in data:
            app_config["profile_effect_url"] = str(data["profile_effect_url"]).strip()
        save_config(app_config)
    if updated_activity is not None:
        rpc_manager.update_activity(updated_activity, reset_timer=False)
    if updated_rotation is not None:
        rotation_manager.update_config(updated_rotation)
    resp = {
        "ok": True,
        "ui_theme": app_config.get("ui_theme", "midnight-oled"),
        "language": app_config.get("language", "en"),
        "banner_color": app_config.get("banner_color", "#5865f2"),
        "custom_banner_url": app_config.get("custom_banner_url", ""),
        "custom_decoration_url": app_config.get("custom_decoration_url", ""),
        "preview_status": app_config.get("preview_status", "online"),
        "preview_subtitle": app_config.get("preview_subtitle", ""),
        "preview_clan_tag": app_config.get("preview_clan_tag", ""),
        "preview_custom_status": app_config.get("preview_custom_status", ""),
        "profile_effect_preset": app_config.get("profile_effect_preset", "none"),
        "profile_effect_url": app_config.get("profile_effect_url", ""),
    }
    if updated_activity is not None:
        resp["activity"] = updated_activity
    if updated_rotation is not None:
        resp["rotation"] = updated_rotation
    return jsonify(resp)


@app.route("/api/autostart", methods=["GET", "POST"])
def api_set_autostart():
    if request.method == "GET":
        return jsonify({
            "ok": True,
            "supported": is_windows(),
            "enabled": is_autostart_enabled(),
        })
    data = request.get_json(silent=True) or {}
    enabled = bool(data.get("enabled", False))
    success = set_autostart(enabled)
    return jsonify({
        "ok": success,
        "supported": is_windows(),
        "enabled": is_autostart_enabled(),
    })


class ServerRunner:
    """Wrapper per avviare e fermare cleanly il server Flask."""

    def __init__(self, flask_app: Flask, host: str, port: int) -> None:
        self._server = make_server(host, port, flask_app, threaded=True)

    def serve_forever(self) -> None:
        self._server.serve_forever()

    def shutdown(self) -> None:
        self._server.shutdown()


def main() -> None:
    parser = argparse.ArgumentParser(description="Discord RPC Studio")
    parser.add_argument("--minimized", action="store_true", help="Avvia solo in System Tray senza aprire il browser")
    args = parser.parse_args()

    port = int(app_config.get("port", 5055))
    url = f"http://127.0.0.1:{port}"
    server = ServerRunner(app, "0.0.0.0", port)

    def open_dashboard() -> None:
        webbrowser.open(url)

    def toggle_pause() -> bool:
        if rpc_manager.get_status()["paused"]:
            rpc_manager.resume()
            return False
        rpc_manager.pause()
        return True

    def quit_app() -> None:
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

    open_browser = os.getenv("OPEN_BROWSER_ON_START", "true").lower() == "true"
    if not args.minimized and open_browser:
        threading.Timer(0.8, open_dashboard).start()

    try:
        server.serve_forever()
    finally:
        tray.stop()
        rotation_manager.shutdown()
        rpc_manager.shutdown()


if __name__ == "__main__":
    main()
