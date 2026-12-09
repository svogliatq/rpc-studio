import asyncio
import json
import re
import struct
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime
from typing import Any, Dict, List, Optional, Set

try:
    import psutil
except ImportError:
    psutil = None

from pypresence import Presence
from pypresence.exceptions import DiscordError, DiscordNotFound, InvalidID, InvalidPipe, PyPresenceException
from pypresence.utils import get_ipc_path

from config import DEFAULT_RPC_LOGO_URL


class CustomPresence(Presence):
    """Estende pypresence.Presence per catturare i dati utente dall'handshake IPC locale."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.handshake_user: Optional[Dict[str, Any]] = None

    async def handshake(self) -> None:
        ipc_path = get_ipc_path(self.pipe)
        if not ipc_path:
            raise DiscordNotFound

        await self.create_reader_writer(ipc_path)
        self.send_data(0, {"v": 1, "client_id": self.client_id})
        preamble = await self.sock_reader.read(8)
        if len(preamble) < 8:
            raise InvalidPipe
        _code, length = struct.unpack("<ii", preamble)
        data = json.loads(await self.sock_reader.read(length))
        if "code" in data:
            if data.get("message") == "Invalid Client ID":
                raise InvalidID
            raise DiscordError(data["code"], data.get("message", "Discord IPC Error"))
        if isinstance(data, dict):
            user = data.get("data", {}).get("user")
            if isinstance(user, dict):
                self.handshake_user = user
        if self._events_on:
            self.sock_reader.feed_data = self.on_event

ITALIAN_DAYS = [
    "Lunedì",
    "Martedì",
    "Mercoledì",
    "Giovedì",
    "Venerdì",
    "Sabato",
    "Domenica",
]
ENGLISH_DAYS = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
]


def format_uptime(seconds: float) -> str:
    """Formatta i secondi di attività in forma leggibile (es. 2g 04h 15m, 1h 23m o 45m 12s)."""
    total = max(0, int(seconds))
    days, rem_days = divmod(total, 86400)
    hours, remainder = divmod(rem_days, 3600)
    minutes, secs = divmod(remainder, 60)
    if days > 0:
        return f"{days}g {hours:02d}h {minutes:02d}m"
    if hours > 0:
        return f"{hours}h {minutes:02d}m"
    if minutes > 0:
        return f"{minutes}m {secs:02d}s"
    return f"{secs}s"


LEGACY_DEAD_KEYS = {"chill_cover", "night_cover", "afk_cover", "custom_cover", "status_online", "status_idle", "moon_icon"}
ASSET_KEY_RE = re.compile(r"^[A-Za-z0-9_-]{1,256}$")


def sanitize_rpc_image(raw: Any, fallback: str = "") -> str:
    """Restituisce un URL pubblico https:// valido o key asset valida, altrimenti fallback."""
    val = str(raw or "").strip()
    if not val or any(c.isspace() for c in val) or val in LEGACY_DEAD_KEYS:
        return fallback
    if val.lower().startswith(("http://", "https://")):
        parsed = urllib.parse.urlparse(val)
        host = (parsed.hostname or "").lower()
        if (
            parsed.scheme == "https"
            and host
            and host not in {"127.0.0.1", "localhost", "::1", "0.0.0.0"}
            and not host.startswith("127.")
        ):
            return val
        return fallback
    if ASSET_KEY_RE.match(val):
        return val
    return fallback


def get_live_system_vars(needed: Set[str], language: str = "it") -> Dict[str, str]:
    """Calcola in modo lazy solo le variabili di sistema richieste."""
    result: Dict[str, str] = {}
    lang = "en" if str(language).lower() == "en" else "it"
    if "date" in needed:
        result["date"] = datetime.now().strftime("%m/%d/%Y" if lang == "en" else "%d/%m/%Y")
    if "day" in needed:
        days = ENGLISH_DAYS if lang == "en" else ITALIAN_DAYS
        result["day"] = days[datetime.now().weekday()]
    if "cpu" in needed:
        try:
            result["cpu"] = f"CPU: {psutil.cpu_percent(interval=None):.0f}%" if psutil else "CPU: 0%"
        except Exception:
            result["cpu"] = "CPU: 0%"
    if "ram" in needed:
        try:
            result["ram"] = f"RAM: {psutil.virtual_memory().percent:.0f}%" if psutil else "RAM: 0%"
        except Exception:
            result["ram"] = "RAM: 0%"
    return result


def render_dynamic_text(
    text: str,
    app_start_time: float,
    sys_cache: Optional[Dict[str, str]] = None,
    language: str = "it",
) -> str:
    """Sostituisce {time}, {uptime}, {day}, {date}, {cpu} e {ram} nel testo."""
    if not text:
        return ""
    now = datetime.now()
    lang = "en" if str(language).lower() == "en" else "it"
    days = ENGLISH_DAYS if lang == "en" else ITALIAN_DAYS
    replacements = {
        "{time}": now.strftime("%H:%M"),
        "{uptime}": format_uptime(time.time() - app_start_time),
        "{day}": days[now.weekday()],
        "{date}": now.strftime("%m/%d/%Y" if lang == "en" else "%d/%m/%Y"),
    }
    cache = sys_cache if sys_cache is not None else {}
    needed: Set[str] = set()
    if "{cpu}" in text and "cpu" not in cache:
        needed.add("cpu")
    if "{ram}" in text and "ram" not in cache:
        needed.add("ram")
    if needed:
        cache.update(get_live_system_vars(needed, language=lang))

    if "{cpu}" in text:
        replacements["{cpu}"] = cache.get("cpu", "CPU: 0%")
    if "{ram}" in text:
        replacements["{ram}"] = cache.get("ram", "RAM: 0%")

    rendered = text
    for token, value in replacements.items():
        rendered = rendered.replace(token, value)
    return rendered


def has_dynamic_variables(activity: Dict[str, Any]) -> bool:
    """Verifica se l'attività contiene variabili dinamiche da aggiornare periodicamente."""
    tokens = ("{time}", "{uptime}", "{day}", "{date}", "{cpu}", "{ram}")
    fields = ("details", "state", "large_text", "small_text")
    return any(
        any(tok in str(activity.get(field, "")) for tok in tokens)
        for field in fields
    )


class RPCManager:
    """Gestisce la connessione ufficiale Discord RPC con riconnessione automatica."""

    def __init__(self, initial_config: Dict[str, Any]) -> None:
        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()

        self.app_start_time = time.time()
        self.client_id: str = str(initial_config.get("client_id", "")).strip()
        self.auto_connect: bool = bool(initial_config.get("auto_connect", True))
        self.persistent_timer: bool = bool(initial_config.get("persistent_timer", True))
        self.language: str = "en" if str(initial_config.get("language", "it")).lower() == "en" else "it"
        self.activity: Dict[str, Any] = dict(initial_config.get("activity", {}))

        self.paused: bool = False
        self.connected: bool = False
        self.status_message: str = "In attesa di configurazione"
        self.last_error: Optional[str] = None
        self.last_update_ts: float = 0.0
        self.discord_user: Optional[Dict[str, Any]] = None
        self._cosmetics_cache: Dict[str, Dict[str, Any]] = {}

        saved_start = initial_config.get("start_timestamp")
        if self.persistent_timer and isinstance(saved_start, (int, float)) and saved_start > 0:
            self._timer_start_ts: int = int(saved_start)
        else:
            self._timer_start_ts = int(time.time())

        minutes = int(self.activity.get("countdown_minutes") or 30)
        self._timer_end_ts: int = int(time.time()) + max(1, minutes) * 60

        self._rpc: Optional[Presence] = None
        self._connected_client_id: str = ""
        self._needs_update: bool = False
        self._needs_reconnect: bool = False
        self._last_sent_payload: Optional[Dict[str, Any]] = None

        self._worker = threading.Thread(target=self._run_loop, name="DiscordRPCWorker", daemon=True)
        self._worker.start()

    def _reset_timer_locked(self, activity: Dict[str, Any]) -> None:
        now = int(time.time())
        self._timer_start_ts = now
        minutes = int(activity.get("countdown_minutes") or 30)
        self._timer_end_ts = now + max(1, minutes) * 60

    def _get_uptime_origin_locked(self) -> float:
        return float(self._timer_start_ts) if self.persistent_timer else self.app_start_time

    def get_status(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "connected": self.connected,
                "paused": self.paused,
                "client_id": self.client_id,
                "status_message": self.status_message,
                "last_error": self.last_error,
                "persistent_timer": self.persistent_timer,
                "discord_user": self.discord_user,
                "app_uptime": format_uptime(time.time() - self._get_uptime_origin_locked()),
                "timer_start_ts": self._timer_start_ts,
                "timer_end_ts": self._timer_end_ts,
            }

    def render_preview(self, activity: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Restituisce l'attività con le variabili dinamiche già risolte per l'anteprima UI."""
        with self._lock:
            src = dict(activity if activity is not None else self.activity)
            uptime_origin = self._get_uptime_origin_locked()
            buttons = []
            for btn in src.get("buttons", [])[:2]:
                label = str(btn.get("label", "")).strip()
                url = str(btn.get("url", "")).strip()
                if label and url.startswith(("http://", "https://")):
                    buttons.append({"label": label[:32], "url": url})

            sys_cache: Dict[str, str] = {}
            lang = self.language
            return {
                "app_name": str(src.get("app_name", "")).strip() or "Custom Activity",
                "details": render_dynamic_text(str(src.get("details", "")).strip(), uptime_origin, sys_cache, lang),
                "state": render_dynamic_text(str(src.get("state", "")).strip(), uptime_origin, sys_cache, lang),
                "large_image": sanitize_rpc_image(src.get("large_image", ""), fallback=DEFAULT_RPC_LOGO_URL),
                "large_text": render_dynamic_text(str(src.get("large_text", "")).strip(), uptime_origin, sys_cache, lang),
                "small_image": sanitize_rpc_image(src.get("small_image", ""), fallback=""),
                "small_text": render_dynamic_text(str(src.get("small_text", "")).strip(), uptime_origin, sys_cache, lang),
                "timer_mode": str(src.get("timer_mode", "none")),
                "countdown_minutes": int(src.get("countdown_minutes") or 30),
                "timer_start_ts": self._timer_start_ts,
                "timer_end_ts": self._timer_end_ts,
                "buttons": buttons,
            }

    def set_language(self, language: str) -> None:
        with self._lock:
            new_lang = "en" if str(language).lower() == "en" else "it"
            if new_lang != self.language:
                self.language = new_lang
                self._needs_update = True
                self._wake_event.set()

    def set_client_id(self, client_id: str, connect_now: bool = True) -> None:
        with self._lock:
            clean_id = client_id.strip()
            if clean_id != self.client_id:
                self.client_id = clean_id
                self._needs_reconnect = True
            self.auto_connect = connect_now
            if connect_now:
                self.paused = False
            self._needs_update = True
            self._wake_event.set()

    def set_persistent_timer(self, enabled: bool) -> int:
        with self._lock:
            self.persistent_timer = bool(enabled)
            self._needs_update = True
            self._wake_event.set()
            return self._timer_start_ts

    def update_activity(self, activity: Dict[str, Any], reset_timer: bool = False) -> None:
        with self._lock:
            old_mode = self.activity.get("timer_mode")
            old_countdown = self.activity.get("countdown_minutes")
            self.activity = dict(activity)
            new_mode = self.activity.get("timer_mode")
            new_countdown = self.activity.get("countdown_minutes")

            if reset_timer and not self.persistent_timer:
                self._reset_timer_locked(self.activity)
            elif new_mode == "countdown" and (new_mode != old_mode or new_countdown != old_countdown):
                minutes = int(self.activity.get("countdown_minutes") or 30)
                self._timer_end_ts = int(time.time()) + max(1, minutes) * 60

            self._needs_update = True
            self._wake_event.set()

    def reset_timer(self) -> int:
        with self._lock:
            self._reset_timer_locked(self.activity)
            self._needs_update = True
            self._wake_event.set()
            return self._timer_start_ts

    def pause(self) -> None:
        with self._lock:
            self.paused = True
            self.auto_connect = False
            self.status_message = "In pausa"
            self._wake_event.set()

    def resume(self) -> None:
        with self._lock:
            self.paused = False
            self.auto_connect = True
            self._needs_update = True
            self._wake_event.set()

    def _parse_japi_payload(self, user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        d = payload.get("data") if isinstance(payload.get("data"), dict) else payload
        parsed: Dict[str, Any] = {}

        av_hash = str(d.get("avatar") or "").strip()
        av_url = str(d.get("avatarURL") or "").strip()
        if av_hash:
            ext = "gif" if av_hash.startswith("a_") else "png"
            parsed["avatar_url"] = f"https://cdn.discordapp.com/avatars/{user_id}/{av_hash}.{ext}?size=128"
        elif av_url:
            parsed["avatar_url"] = av_url

        b_hash = str(d.get("banner") or "").strip()
        b_url = str(d.get("bannerURL") or "").strip()
        if b_hash:
            b_ext = "gif" if b_hash.startswith("a_") else "png"
            parsed["banner_url"] = f"https://cdn.discordapp.com/banners/{user_id}/{b_hash}.{b_ext}?size=600"
        elif b_url:
            parsed["banner_url"] = b_url

        if d.get("banner_color"):
            parsed["banner_color"] = str(d["banner_color"])
        elif isinstance(d.get("accent_color"), int):
            parsed["banner_color"] = f"#{d['accent_color']:06x}"

        deco = d.get("avatar_decoration_data") or d.get("avatar_decoration") or {}
        if isinstance(deco, dict) and deco.get("asset"):
            asset = str(deco["asset"])
            parsed["avatar_decoration_url"] = (
                f"https://cdn.discordapp.com/avatar-decoration-presets/{asset}.png?size=160&passthrough=true"
            )

        badges = d.get("public_flags_array") or d.get("badges") or []
        if isinstance(badges, list):
            parsed["badges"] = [str(b) for b in badges if b]

        clan = d.get("primary_guild") or d.get("clan") or {}
        if isinstance(clan, dict) and clan.get("tag") and clan.get("identity_enabled", True):
            parsed["clan_tag"] = str(clan["tag"]).strip()
            gid = str(clan.get("identity_guild_id") or "").strip()
            cbadge = str(clan.get("badge") or "").strip()
            if gid and cbadge:
                parsed["clan_badge_url"] = f"https://cdn.discordapp.com/clan-badges/{gid}/{cbadge}.png?size=32"

        return parsed

    def _fetch_user_cosmetics(self, user_id: str, force: bool = False) -> Dict[str, Any]:
        if not user_id:
            return {"ok": False, "message": "Nessun utente Discord connesso"}
        if not force and user_id in self._cosmetics_cache:
            self._merge_cosmetics(user_id, self._cosmetics_cache[user_id])
            return {"ok": True, "message": "Cosmetici caricati dalla cache"}

        endpoints = [
            f"https://japi.rest/discord/v1/user/{user_id}",
            f"https://discordlookup.mesalytic.moe/v1/user/{user_id}",
        ]
        last_err = ""
        for url in endpoints:
            try:
                req = urllib.request.Request(
                    url,
                    headers={"User-Agent": "Mozilla/5.0"},
                )
                with urllib.request.urlopen(req, timeout=6.0) as resp:
                    raw = json.loads(resp.read().decode("utf-8"))
                if not isinstance(raw, dict):
                    continue
                parsed = self._parse_japi_payload(user_id, raw)
                if parsed:
                    self._cosmetics_cache[user_id] = parsed
                    self._merge_cosmetics(user_id, parsed)
                    found_parts = []
                    if parsed.get("banner_url"):
                        found_parts.append("banner")
                    if parsed.get("avatar_decoration_url"):
                        found_parts.append("decorazione")
                    if parsed.get("badges"):
                        found_parts.append("badge")
                    summary = ", ".join(found_parts) if found_parts else "profilo base"
                    return {"ok": True, "message": f"Sincronizzato ({summary})"}
            except Exception as exc:
                last_err = str(exc)

        return {"ok": False, "message": f"Sincronizzazione fallita: {last_err or 'nessuna risposta'}"}

    def _fetch_user_cosmetics_async(self, user_id: str, force: bool = False) -> None:
        if not user_id:
            return
        threading.Thread(
            target=self._fetch_user_cosmetics,
            args=(user_id, force),
            name="DiscordCosmeticsFetch",
            daemon=True,
        ).start()

    def _merge_cosmetics(self, user_id: str, cosmetics: Dict[str, Any]) -> None:
        with self._lock:
            if not self.discord_user or self.discord_user.get("id") != user_id:
                return
            merged = dict(self.discord_user)
            for key in ("avatar_url", "banner_url", "banner_color", "avatar_decoration_url", "badges", "clan_tag", "clan_badge_url"):
                if cosmetics.get(key):
                    merged[key] = cosmetics[key]
            self.discord_user = merged

    def sync_discord_user_cosmetics(self, wait: bool = False) -> Dict[str, Any]:
        with self._lock:
            uid = self.discord_user.get("id") if self.discord_user else ""
        if not uid:
            return {"ok": False, "message": "Discord non connesso"}
        if wait:
            return self._fetch_user_cosmetics(str(uid), force=True)
        self._fetch_user_cosmetics_async(str(uid), force=True)
        return {"ok": True, "message": "Sincronizzazione avviata"}

    def force_reconnect(self) -> None:
        with self._lock:
            self.paused = False
            self.auto_connect = True
            self._needs_reconnect = True
            self._needs_update = True
            self._wake_event.set()

    def shutdown(self) -> None:
        self._stop_event.set()
        self._wake_event.set()
        self._worker.join(timeout=3.0)

    def _close_rpc(self) -> None:
        if self._rpc is not None:
            try:
                self._rpc.clear()
            except Exception:
                pass
            try:
                self._rpc.close()
            except Exception:
                pass
        self._rpc = None
        self._connected_client_id = ""
        self._last_sent_payload = None
        with self._lock:
            self.connected = False
            self.discord_user = None

    def _build_payload(self) -> Dict[str, Any]:
        rendered = self.render_preview()
        payload: Dict[str, Any] = {}

        if len(rendered["details"]) >= 2:
            payload["details"] = rendered["details"][:128]
        if len(rendered["state"]) >= 2:
            payload["state"] = rendered["state"][:128]

        large_img = sanitize_rpc_image(rendered["large_image"], fallback=DEFAULT_RPC_LOGO_URL)
        if large_img:
            payload["large_image"] = large_img[:256]
            if rendered["large_text"]:
                payload["large_text"] = rendered["large_text"][:128]

        small_img = sanitize_rpc_image(rendered["small_image"], fallback="")
        if small_img:
            payload["small_image"] = small_img[:256]
            if rendered["small_text"]:
                payload["small_text"] = rendered["small_text"][:128]

        timer_mode = rendered["timer_mode"]
        if timer_mode == "elapsed":
            payload["start"] = rendered["timer_start_ts"]
        elif timer_mode == "countdown":
            payload["end"] = rendered["timer_end_ts"]

        buttons: List[Dict[str, str]] = rendered["buttons"]
        if buttons:
            payload["buttons"] = buttons

        return payload

    def _connect_if_needed(self) -> bool:
        with self._lock:
            client_id = self.client_id
            paused = self.paused
            auto_connect = self.auto_connect
            needs_reconnect = self._needs_reconnect

        if paused or not auto_connect:
            if self._rpc is not None:
                self._close_rpc()
            with self._lock:
                self.status_message = "In pausa" if paused else "Disconnesso"
            return False

        if not client_id or not client_id.isdigit():
            if self._rpc is not None:
                self._close_rpc()
            with self._lock:
                self.connected = False
                self.status_message = "Inserisci un Client ID numerico valido"
                self.last_error = None
            return False

        if needs_reconnect or (self._rpc is not None and self._connected_client_id != client_id):
            self._close_rpc()
            with self._lock:
                self._needs_reconnect = False

        if self._rpc is not None and self.connected:
            return True

        try:
            rpc = CustomPresence(client_id)
            rpc.connect()
            self._rpc = rpc
            self._connected_client_id = client_id
            user_info: Optional[Dict[str, Any]] = None
            if isinstance(rpc.handshake_user, dict):
                u = rpc.handshake_user
                uid = str(u.get("id", "")).strip()
                uname = str(u.get("username", "")).strip()
                gname = str(u.get("global_name") or uname or "").strip()
                av = str(u.get("avatar") or "").strip()
                av_url = ""
                if uid and av:
                    ext = "gif" if av.startswith("a_") else "png"
                    av_url = f"https://cdn.discordapp.com/avatars/{uid}/{av}.{ext}?size=128"
                user_info = {
                    "id": uid,
                    "username": uname,
                    "global_name": gname,
                    "avatar": av,
                    "avatar_url": av_url,
                    "banner_url": "",
                    "banner_color": "",
                    "avatar_decoration_url": "",
                    "badges": [],
                    "clan_tag": "",
                    "clan_badge_url": "",
                }
            with self._lock:
                self.connected = True
                self.discord_user = user_info
                self.status_message = "Connesso a Discord"
                self.last_error = None
                self._needs_update = True
            if user_info and user_info.get("id"):
                self._fetch_user_cosmetics_async(user_info["id"], force=False)
            return True
        except DiscordNotFound:
            with self._lock:
                self.connected = False
                self.status_message = "Discord non rilevato (in attesa di avvio...)"
                self.last_error = "Client Discord desktop non trovato"
            return False
        except InvalidID:
            with self._lock:
                self.connected = False
                self.status_message = "Client ID non valido"
                self.last_error = "Discord ha rifiutato il Client ID"
            return False
        except (PyPresenceException, OSError, ValueError) as exc:
            with self._lock:
                self.connected = False
                self.status_message = "Riconnessione a Discord in corso..."
                self.last_error = str(exc)
            return False

    def _apply_presence(self) -> None:
        if self._rpc is None:
            return
        payload = self._build_payload()
        if self._last_sent_payload == payload:
            with self._lock:
                self.last_update_ts = time.time()
                self._needs_update = False
                self.connected = True
                self.status_message = "Rich Presence attiva"
                self.last_error = None
            return
        try:
            self._rpc.update(**payload)
            self._last_sent_payload = dict(payload)
            with self._lock:
                self.last_update_ts = time.time()
                self._needs_update = False
                self.connected = True
                self.status_message = "Rich Presence attiva"
                self.last_error = None
        except (PyPresenceException, OSError, ValueError) as exc:
            self._close_rpc()
            with self._lock:
                self.status_message = "Connessione persa, riconnessione..."
                self.last_error = str(exc)

    def _run_loop(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

        try:
            while not self._stop_event.is_set():
                connected = self._connect_if_needed()

                with self._lock:
                    needs_update = self._needs_update
                    dynamic = has_dynamic_variables(self.activity)
                    elapsed_since_update = time.time() - self.last_update_ts

                if connected:
                    if needs_update or (dynamic and elapsed_since_update >= 15.0):
                        self._apply_presence()
                    wait_seconds = 5.0
                else:
                    wait_seconds = 5.0

                self._wake_event.wait(timeout=wait_seconds)
                self._wake_event.clear()
        finally:
            self._close_rpc()
            try:
                loop.close()
            except Exception:
                pass
