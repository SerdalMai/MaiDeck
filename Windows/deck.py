import base64
import binascii
import ctypes
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import socket
import subprocess
import threading
import time
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from android_release import AndroidRelease
from desktop_controls import (DesktopControlError, audio_mixer, close_window, game_audio, list_windows,
                              move_window, shortcut_windows)
from storage import save_json
from layout_backup import LayoutBackup
from heart_rate import HeartRate
from now_playing import NowPlaying
import psutil
from obs import ObsController, ObsError, pulsoid_widget
from telemetry import PerformanceModeError, Telemetry

PORT = 8765
PAIR_SECONDS = 5 * 60
SESSION_SECONDS = 90 * 24 * 60 * 60
COOKIE_NAME = "mai_deck"
DISCOVERY_VALUE = re.compile(r"[0-9a-f]{64}")
PIN_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
PIN_FAILURE_LIMIT = 12
SLOT_COUNT = 8
ICON_PRESETS = frozenset(("music", "files", "browser", "settings", "tasks", "notes", "app",
                          "game", "chat", "film", "star", "headphones", "bolt", "heart", "spotify", "obs"))
ICON_PREFIX = "data:image/png;base64,"
MEDIA_KEYS = {
    "next": 0xB0, "previous": 0xB1, "stop": 0xB2, "play": 0xB3,
    "mute": 0xAD, "quieter": 0xAE, "louder": 0xAF,
}
WINDOWS_SHORTCUTS = {"gamebar": (0x5B, 0x47), "screenshot": (0x5B, 0x2C)}
FAVORITE_GAMES = ("EA SPORTS FC 27", "Football Manager 27", "Counter-Strike 2",
                  "PUBG BATTLEGROUNDS", "VALORANT", "EA SPORTS FC 26")
LOCAL_NETS = tuple(map(ipaddress.ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))
APP_SUFFIXES = {".exe", ".lnk", ".url"}
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/deck.css": ("deck.css", "text/css; charset=utf-8"),
    "/deck.js": ("deck.js", "text/javascript; charset=utf-8"),
    "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"),
    "/icon-32.png": ("icon-32.png", "image/png"),
    "/icon-180.png": ("icon-180.png", "image/png"),
    "/icon-192.png": ("icon-192.png", "image/png"),
    "/icon-512.png": ("icon-512.png", "image/png"),
}


def lan_addresses():
    candidates = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.0.2.1", 9))
            candidates.append(probe.getsockname()[0])
    except OSError:
        pass
    try:
        candidates.extend(item[4][0] for item in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET))
    except OSError:
        pass
    return list(dict.fromkeys(address for address in candidates
                              if any(ipaddress.ip_address(address) in net for net in LOCAL_NETS)))


def identifier(key, path):
    digest = hashlib.sha256(os.path.normcase(str(path)).encode("utf-8")).hexdigest()[:24]
    return f"{key}-{digest}"


def session_digest(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def discovery_mac(digest, purpose, authority, nonce, *extra):
    message = "\n".join(("MAIDECK/1", purpose, authority, nonce, *extra)).encode("ascii")
    return hmac.new(bytes.fromhex(digest), message, hashlib.sha256).hexdigest()


def validate_icon(icon):
    if isinstance(icon, str):
        if not icon or icon in ICON_PRESETS:
            return icon
        if icon.startswith(ICON_PREFIX) and len(icon) <= 36064:
            try:
                png = base64.b64decode(icon[len(ICON_PREFIX):], validate=True)
            except (ValueError, binascii.Error):
                png = b""
            if (len(png) >= 33 and png.startswith(bytes.fromhex("89504e470d0a1a0a0000000d49484452"))
                    and 0 < int.from_bytes(png[16:20], "big") <= 80
                    and 0 < int.from_bytes(png[20:24], "big") <= 80
                    and png.endswith(bytes.fromhex("0000000049454e44ae426082"))):
                return icon
    raise ValueError("Geçersiz simge. Bir hazır simge veya fotoğraf seç.")


class LayoutChanged(Exception):
    pass


def shortcut_catalog():
    windows = Path(os.environ.get("WINDIR", r"C:\Windows"))
    chrome_folder = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
    base = {
        "music": {"name": "YouTube Music", "target": "https://music.youtube.com/", "icon": "music"},
        "spotify": {"name": "Spotify", "icon": "spotify",
                    "target": r"shell:AppsFolder\SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify",
                    "fallback": "https://open.spotify.com/"},
        "files": {"name": "Dosya Gezgini", "target": str(windows / "explorer.exe"), "icon": "files"},
        "settings": {"name": "Windows Ayarları", "target": "ms-settings:", "icon": "settings"},
        "tasks": {"name": "Görev Yöneticisi", "target": str(windows / "System32" / "Taskmgr.exe"), "icon": "tasks"},
        "notepad": {"name": "Not Defteri", "target": str(windows / "System32" / "notepad.exe"), "icon": "notes"},
    }
    chrome = chrome_folder / "Google" / "Chrome" / "Application" / "chrome.exe"
    if chrome.is_file():
        base["chrome"] = {"name": "Google Chrome", "target": str(chrome), "icon": "browser"}
    obs = chrome_folder / "obs-studio" / "bin" / "64bit" / "obs64.exe"
    if obs.is_file():
        base["obs"] = {"name": "OBS Studio", "target": str(obs), "icon": "obs"}
    roots = (os.environ.get("APPDATA"), os.environ.get("ProgramData"))
    seen = {item["name"].casefold() for item in base.values()}
    for root in filter(None, roots):
        folder = Path(root) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
        for path in sorted(folder.rglob("*"), key=lambda item: item.name.casefold()):
            if path.suffix.lower() in (".lnk", ".url") and path.is_file() and path.stem.casefold() not in seen:
                key = "obs" if path.stem.casefold() == "obs studio" else identifier("start", path)
                base[key] = {"name": path.stem, "target": str(path), "icon": "obs" if key == "obs" else "app"}
                seen.add(path.stem.casefold())
    return base


def press_media(action):
    key = MEDIA_KEYS[action]
    send = ctypes.windll.user32.keybd_event
    send.argtypes = (ctypes.c_ubyte, ctypes.c_ubyte, ctypes.c_ulong, ctypes.c_size_t)
    send.restype = None
    send(key, 0, 0x01, 0)
    send(key, 0, 0x01 | 0x02, 0)


def press_windows_shortcut(action):
    keys = WINDOWS_SHORTCUTS[action]
    send = ctypes.windll.user32.keybd_event
    send.argtypes = (ctypes.c_ubyte, ctypes.c_ubyte, ctypes.c_ulong, ctypes.c_size_t)
    send.restype = None
    for key in keys:
        send(key, 0, 1 if key in (0x5B, 0x2C) else 0, 0)
    for key in reversed(keys):
        send(key, 0, 3 if key in (0x5B, 0x2C) else 2, 0)


def launch_windows(target):
    if Path(target).name.casefold() == "obs64.exe":
        os.startfile(target, cwd=str(Path(target).parent))
    else:
        os.startfile(target)


def process_running(name):
    return any((process.info.get("name") or "").casefold() == name.casefold()
               for process in psutil.process_iter(["name"]))


class DeckState:
    def __init__(self, settings, catalog=None, launch=None, media=None, obs=None, game_store=None, windows_key=None):
        self.settings = Path(settings)
        self.session_file = self.settings.with_name("devices.json")
        self.catalog = shortcut_catalog() if catalog is None else dict(catalog)
        self.launch = launch_windows if launch is None else launch
        self.media = press_media if media is None else media
        self.now_playing = NowPlaying()
        self.heart_rate = HeartRate()
        self.pulsoid_widget = pulsoid_widget()
        self.obs = ObsController() if obs is None else obs
        self.telemetry = Telemetry(self.settings.with_name("stream-stats.json"),
                                   Path(__file__).resolve().with_name("SensorReader.exe"))
        self.game_store = (Path(game_store) if game_store is not None else
                           Path(os.environ.get("LOCALAPPDATA", "")) / "YASB" / "GameDock" / "games.json")
        self.windows_key = press_windows_shortcut if windows_key is None else windows_key
        self.lock = threading.RLock()
        self.workflow_lock = threading.Lock()
        self.backup = LayoutBackup(self)
        self.alerts = None
        self.sessions = self._load_sessions()
        self.custom = {}
        self.pair_token = ""
        self.pair_pin = ""
        self.pin_failures = 0
        self.deadline = 0
        defaults = ["music", "chrome", "files", "settings", "notepad", "tasks", "", ""]
        self.profile = "broadcast"
        self.layouts = {"broadcast": [{"app": key if key in self.catalog else "", "icon": ""} for key in defaults]}
        self.revision = 0
        self._load()
        self.layouts.setdefault("gaming", self.layouts["broadcast"].copy())

    @property
    def slots(self):
        return self.layouts[self.profile]

    def _load(self):
        try:
            values = json.loads(self.settings.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(values, dict):
            return
        custom = values.get("custom")
        if isinstance(custom, dict):
            for key, item in custom.items():
                if (isinstance(item, dict) and isinstance(item.get("name"), str)
                        and isinstance(item.get("target"), str) and key.startswith("custom-")
                        and Path(item["target"]).suffix.lower() in APP_SUFFIXES):
                    self.custom[key] = {"name": item["name"], "target": item["target"], "icon": "app"}
            self.catalog.update(self.custom)
        for profile, key in (("broadcast", "slots"), ("gaming", "gameSlots")):
            slots = values.get(key)
            if isinstance(slots, list) and len(slots) == SLOT_COUNT:
                self.layouts[profile] = [self._load_slot(item) for item in slots]
        if values.get("profile") == "gaming":
            self.profile = "gaming"
        revision = values.get("revision")
        if type(revision) is int and revision >= 0:
            self.revision = revision

    @staticmethod
    def _load_slot(item):
        if isinstance(item, str):
            return {"app": item, "icon": ""}
        if not isinstance(item, dict):
            return {"app": "", "icon": ""}
        key = item.get("app", "")
        try:
            icon = validate_icon(item.get("icon", ""))
        except ValueError:
            icon = ""
        return {"app": key if isinstance(key, str) else "", "icon": icon}

    def _save(self, layouts, custom, revision, profile):
        save_json(self.settings, {"slots": layouts["broadcast"], "gameSlots": layouts["gaming"],
                                  "profile": profile, "custom": custom, "revision": revision})

    def _commit_layout(self, updated):
        revised = self.revision + 1
        layouts = {**self.layouts, self.profile: updated}
        self._save(layouts, self.custom, revised, self.profile)
        self.layouts, self.revision = layouts, revised
        return self.snapshot()

    def select_profile(self, profile, revision):
        if profile not in ("broadcast", "gaming"):
            raise ValueError("Yayın veya Oyun profilini seç.")
        with self.lock:
            self._check_revision(revision)
            if profile != self.profile:
                revised = self.revision + 1
                self._save(self.layouts, self.custom, revised, profile)
                self.profile, self.revision = profile, revised
            return self.snapshot()

    def _check_revision(self, expected):
        if type(expected) is not int or expected != self.revision:
            raise LayoutChanged("Tuş düzeni değişti. Güncel düzeni kontrol edip yeniden dene.")

    @staticmethod
    def _check_slot(index):
        if type(index) is not int or not 0 <= index < SLOT_COUNT:
            raise ValueError("Geçersiz tuş.")

    def _load_sessions(self):
        try:
            saved = json.loads(self.session_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        if not isinstance(saved, dict):
            return {}
        now = time.time()
        return {key: deadline for key, deadline in saved.items()
                if DISCOVERY_VALUE.fullmatch(key) and type(deadline) in (int, float)
                and now < deadline <= now + SESSION_SECONDS}

    def issue_pairing(self, revoke=False):
        with self.lock:
            if revoke:
                save_json(self.session_file, {})
                self.sessions = {}
            self.pair_token = secrets.token_urlsafe(24)
            self.pair_pin = "".join(secrets.choice(PIN_ALPHABET) for _ in range(8))
            self.pin_failures = 0
            self.deadline = time.monotonic() + PAIR_SECONDS
            return self.pair_token

    def pair(self, candidate, manual=False):
        with self.lock:
            if (not isinstance(candidate, str) or not candidate.isascii() or not self.pair_token
                    or self.deadline < time.monotonic()):
                return None
            if manual:
                if self.pin_failures >= PIN_FAILURE_LIMIT:
                    return None
                pin = candidate.replace("-", "").strip().upper()
                if not secrets.compare_digest(pin, self.pair_pin):
                    self.pin_failures += 1
                    return None
            elif not secrets.compare_digest(candidate, self.pair_token):
                return None
            now = time.time()
            updated = {key: deadline for key, deadline in self.sessions.items() if deadline > now}
            session = secrets.token_urlsafe(32)
            updated[session_digest(session)] = now + SESSION_SECONDS
            save_json(self.session_file, updated)
            self.sessions = updated
            self.pair_token = self.pair_pin = ""
            if self.alerts:
                self.alerts.put("Telefon bağlandı")
            return session

    def authorized(self, token):
        return self.sessions.get(session_digest(token), 0) > time.time()

    def discovery_proof(self, authority, nonce, lookup):
        if not all(isinstance(value, str) and DISCOVERY_VALUE.fullmatch(value) for value in (nonce, lookup)):
            return None
        now = time.time()
        with self.lock:
            for digest, deadline in self.sessions.items():
                if deadline <= now:
                    continue
                expected = discovery_mac(digest, "lookup", authority, nonce)
                if secrets.compare_digest(lookup, expected):
                    remaining = int(deadline - now)
                    return {"proof": discovery_mac(digest, "host", authority, nonce, str(remaining)),
                            "max_age": remaining}
        return None

    def snapshot(self):
        with self.lock:
            def public(key, item):
                return {"id": key, "name": item["name"], "icon": item["icon"]}
            apps = sorted((public(key, item) for key, item in self.catalog.items()),
                          key=lambda item: item["name"].casefold())
            slots = []
            for slot in self.slots:
                key = slot["app"]
                card = public(key, self.catalog[key]) if key in self.catalog else {"id": "", "name": "", "icon": "empty"}
                card["customIcon"] = slot["icon"]
                slots.append(card)
            return {"apps": apps, "slots": slots, "revision": self.revision, "profile": self.profile,
                    "pulsoid": bool(self.pulsoid_widget)}

    def _games(self):
        try:
            entries = json.loads(self.game_store.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            return {}
        if not isinstance(entries, list):
            return {}
        games = {}
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            name, target = entry.get("Name"), entry.get("Path")
            if not isinstance(name, str) or not isinstance(target, str):
                continue
            path = Path(target)
            if path.is_absolute() and path.suffix.lower() in APP_SUFFIXES and path.is_file():
                games[identifier("game", path)] = {"name": name, "target": str(path), "icon": "game"}
        return games

    def game_cards(self):
        games = self._games()
        favorites = {name.casefold(): index for index, name in enumerate(FAVORITE_GAMES)}
        prioritized = sorted(games.items(), key=lambda pair: favorites.get(pair[1]["name"].casefold(), len(favorites)))
        return [{"id": key, "name": item["name"]} for key, item in prioritized]

    def open_game(self, key):
        item = self._games().get(key) if isinstance(key, str) else None
        if not item:
            raise ValueError("Oyun kısayolu bulunamadı. Sağdaki oyun dock’unu kontrol et.")
        return self.launch_item(item)

    def workflow(self, action, revision):
        if action not in ("prepare-pubg", "finish-game", "prepare-broadcast"):
            raise ValueError("Geçersiz hazırlık işlemi.")
        with self.workflow_lock:
            with self.lock:
                self._check_revision(revision)
                if action == "prepare-pubg":
                    game = next((item for item in self._games().values()
                                 if item["name"].casefold() == "pubg battlegrounds"), None)
                    if not game:
                        raise ValueError("Sağdaki oyun dock’unda PUBG BATTLEGROUNDS kısayolu bulunamadı.")
                    self.select_profile("gaming", self.revision)
                elif action == "prepare-broadcast":
                    self.select_profile("broadcast", self.revision)
            sound = self.settings.with_name("game-audio.json")
            if action == "finish-game":
                restored, pending = game_audio(sound, restore=True)
                message = "Önceki ses düzeyleri geri yüklendi." if restored else "Geri yüklenecek açık ses oturumu yok."
                if pending:
                    message += " Uygulama yeniden ses çalınca tekrar dene."
            elif action == "prepare-pubg":
                audio_error = None
                try:
                    adjusted = game_audio(sound)
                except DesktopControlError as exc:
                    audio_error = str(exc)
                try:
                    running = process_running("TslGame.exe")
                    if not running:
                        self.launch_item(game)
                except OSError:
                    if not audio_error and adjusted:
                        game_audio(sound, restore=True)
                    raise
                message = "Oyun profili hazır. " + ("PUBG zaten açık." if running else "PUBG açılıyor.")
                if audio_error:
                    message += " " + audio_error
                elif not adjusted:
                    message += " Değiştirilecek Spotify veya Discord sesi yok."
            else:
                deadline = time.monotonic() + 16
                if not process_running("obs64.exe"):
                    self.quick_open("obs")
                while True:
                    try:
                        obs = self.obs.run("prepare")
                        break
                    except ObsError as exc:
                        if time.monotonic() >= deadline or process_running("obs64.exe") and "ulaşılamadı" not in str(exc):
                            raise
                        time.sleep(.5)
                self.telemetry.youtube.observe_obs("status", obs)
                return {**self.snapshot(), "message": obs["message"], "obs": obs}
            return {**self.snapshot(), "message": message}

    def reload_backup(self, action, revision):
        if action not in ("save", "restore"):
            raise ValueError("Geçersiz yedek işlemi.")
        with self.lock:
            self._check_revision(revision)
            if action == "save":
                self.backup.save()
                return {**self.snapshot(), "message": "Düzen yedeği Belgeler’e kaydedildi."}
            self.backup.restore()
        yasbc = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "YASB" / "yasbc.exe"
        message = "Deck düzeni ve dock sırası geri yüklendi."
        try:
            subprocess.run([str(yasbc), "reload"], check=True, timeout=4,
                           creationflags=subprocess.CREATE_NO_WINDOW, capture_output=True)
        except (OSError, subprocess.SubprocessError):
            message += " Dock, YASB yeniden yüklenince güncellenir."
        return {**self.snapshot(), "message": message}

    def desktop_tool(self, action):
        if not isinstance(action, str) or action not in WINDOWS_SHORTCUTS:
            raise ValueError("Geçersiz Windows kısayolu.")
        self.windows_key(action)

    def assign(self, slot, app_id, revision):
        self._check_slot(slot)
        if not isinstance(app_id, str):
            raise ValueError("Geçersiz uygulama.")
        with self.lock:
            if app_id and app_id not in self.catalog:
                raise ValueError("Uygulama listede bulunamadı.")
            self._check_revision(revision)
            updated = self.slots.copy()
            updated[slot] = dict(updated[slot], app=app_id)
            return self._commit_layout(updated)

    def set_icon(self, slot, icon, revision):
        self._check_slot(slot)
        icon = validate_icon(icon)
        with self.lock:
            self._check_revision(revision)
            updated = self.slots.copy()
            updated[slot] = dict(updated[slot], icon=icon)
            return self._commit_layout(updated)

    def move(self, source, destination, revision):
        self._check_slot(source)
        self._check_slot(destination)
        with self.lock:
            self._check_revision(revision)
            if source == destination:
                return self.snapshot()
            updated = self.slots.copy()
            updated.insert(destination, updated.pop(source))
            return self._commit_layout(updated)

    def add_shortcut(self, path):
        path = Path(path)
        if not path.is_file() or path.suffix.lower() not in APP_SUFFIXES:
            raise ValueError("Bir Windows kısayolu veya uygulama seç.")
        with self.lock:
            key = identifier("custom", path)
            item = {"name": path.stem, "target": str(path), "icon": "app"}
            updated = dict(self.custom, **{key: item})
            self._save(self.layouts, updated, self.revision, self.profile)
            self.custom = updated
            self.catalog[key] = item
            return item["name"]

    def trigger(self, slot, revision):
        self._check_slot(slot)
        with self.lock:
            if revision is not None:
                self._check_revision(revision)
            item = self.catalog.get(self.slots[slot]["app"])
            if not item:
                raise ValueError("Bu tuşa bir uygulama ata.")
            return self.launch_item(item)

    def shortcut_activity(self):
        with self.lock:
            revision = self.revision
            targets = {index: self.catalog[slot["app"]]["target"] for index, slot in enumerate(self.slots)
                       if slot["app"] in self.catalog}
        return {"revision": revision, "slots": {
            index: [{"id": window["id"], "title": window["title"]} for window in matches.values()]
            for index, matches in shortcut_windows(targets).items()}}

    def close_shortcut_window(self, slot, revision, window):
        self._check_slot(slot)
        with self.lock:
            self._check_revision(revision)
            app = self.catalog.get(self.slots[slot]["app"])
            if not app:
                raise ValueError("Bu tuşa bir uygulama ata.")
            matches = shortcut_windows({slot: app["target"]})
            return close_window(window, matches.get(slot, {}))

    def quick_open(self, app):
        if app == "youtube-studio":
            self.launch("https://www.youtube.com/livestreaming")
            return "YouTube Studio"
        if app in ("obs", "spotify", "music"):
            item = self.catalog.get(app)
            if item:
                return self.launch_item(item)
        raise ValueError("Bu uygulama Windows’ta bulunamadı.")

    def launch_item(self, item):
        try:
            self.launch(item["target"])
        except OSError:
            if not item.get("fallback"):
                raise
            self.launch(item["fallback"])
        return item["name"]


class DeckServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, port, state, assets, apk=None):
        self.state = state
        self.assets = {path: ((Path(assets) / name).read_bytes(), content_type)
                       for path, (name, content_type) in ASSETS.items()}
        self.android_release = AndroidRelease(apk)
        super().__init__((address, port), DeckRequests)
        self.authority = f"{address}:{self.server_port}"
        self.url = f"http://{self.authority}"


class DeckRequests(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(5)

    def log_message(self, *args):
        pass

    def body(self, status, payload, content_type, cookie=None, filename=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; img-src 'self' data: blob:; object-src 'none'; base-uri 'none'; "
                         "frame-ancestors 'none'; form-action 'none'; frame-src 'self' https://pulsoid.net")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(payload)

    def json(self, status, value, cookie=None):
        self.body(status, json.dumps(value, ensure_ascii=False).encode("utf-8"),
                  "application/json; charset=utf-8", cookie)

    def permitted_host(self):
        return self.headers.get("Host") == self.server.authority

    def paired_token(self):
        try:
            cookies = SimpleCookie(self.headers.get("Cookie", ""))
        except CookieError:
            return None
        session = cookies.get(COOKIE_NAME)
        return session.value if session is not None and self.server.state.authorized(session.value) else None

    def authorized(self):
        return self.paired_token() is not None

    def do_GET(self):
        if not self.permitted_host():
            self.json(400, {"error": "QR kodundaki adresi kullan."})
            return
        asset = self.server.assets.get(self.path)
        if asset:
            self.body(200, *asset)
        elif self.path == "/android.apk":
            package, _ = self.server.android_release.snapshot()
            if package:
                self.body(200, package, "application/vnd.android.package-archive", filename="MAI-DECK.apk")
            else:
                self.json(404, {"error": "Android paketi bulunamadı."})
        elif self.path == "/api/android-update":
            with self.server.state.lock:
                allowed = self.authorized()
            if not allowed:
                self.json(401, {"error": "Güncellemeleri görmek için PC’ye bağlan."})
                return
            _, release = self.server.android_release.snapshot()
            self.json(200, {"release": release})
        elif self.path == "/api/session":
            with self.server.state.lock:
                allowed = self.authorized()
            self.json(200 if allowed else 401, {"paired": allowed})
        elif self.path == "/api/deck":
            with self.server.state.lock:
                if self.authorized():
                    self.json(200, self.server.state.snapshot())
                else:
                    self.json(401, {"error": "Telefonu Windows ekranındaki QR ile bağla."})
        elif self.path == "/api/obs":
            self.obs_result("status")
        elif self.path == "/api/audio-mixer":
            self.desktop_result(audio_mixer)
        elif self.path == "/api/windows":
            self.desktop_result(list_windows)
        elif self.path == "/api/shortcut-windows":
            self.desktop_result(self.server.state.shortcut_activity)
        elif self.path == "/api/pulsoid":
            with self.server.state.lock:
                allowed = self.authorized()
            widget = self.server.state.pulsoid_widget
            if not allowed:
                self.json(401, {"error": "Bilgisayara yeniden bağlan."})
            elif not widget:
                self.json(404, {"error": "OBS’de Pulsoid kaynağı bulunamadı."})
            else:
                self.send_response(302)
                self.send_header("Location", widget)
                self.send_header("Cache-Control", "no-store")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header("Content-Length", "0")
                self.end_headers()
        elif self.path.startswith("/api/media-artwork/"):
            with self.server.state.lock:
                allowed = self.authorized()
            if not allowed:
                self.json(401, {"error": "Bilgisayara yeniden bağlan."})
                return
            art = self.server.state.now_playing.artwork(self.path.rsplit("/", 1)[-1])
            if art:
                self.body(200, *art)
            else:
                self.json(404, {"error": "Albüm kapağı bulunamadı."})
        elif self.path == "/api/metrics":
            with self.server.state.lock:
                token = self.paired_token()
            if token:
                state = self.server.state
                track = state.now_playing.snapshot()
                self.json(200, {**state.telemetry.snapshot(), "shortcutWindows": state.shortcut_activity(),
                                "nowPlaying": track, "heartRate": state.heart_rate.snapshot(session_digest(token))})
            else:
                self.json(401, {"error": "Bilgisayara yeniden bağlan."})
        elif self.path == "/api/games":
            with self.server.state.lock:
                allowed = self.authorized()
            if allowed:
                self.json(200, {"games": self.server.state.game_cards()})
            else:
                self.json(401, {"error": "Bağlantı sona erdi. QR ile yeniden bağlan."})
        else:
            self.json(404, {"error": "Sayfa bulunamadı."})

    def do_POST(self):
        if not self.permitted_host() or self.headers.get("Origin") != self.server.url:
            self.json(403, {"error": "Komut yalnızca bağlanan panelden gönderilebilir."})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            limit = 40000 if self.path == "/api/icon" else 4096
            if not 0 < length <= limit or self.headers.get_content_type() != "application/json":
                raise ValueError("Geçersiz istek.")
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError("Geçersiz istek.")
        except (UnicodeError, ValueError, OSError):
            self.json(400, {"error": "Geçersiz istek."})
            return
        state = self.server.state
        if self.path == "/api/discovery":
            answer = state.discovery_proof(self.server.authority, data.get("nonce"), data.get("lookup"))
            self.json(200 if answer else 401, answer or {"paired": False})
            return
        if self.path == "/api/pair":
            manual = "pin" in data
            try:
                session = state.pair(data.get("pin") if manual else data.get("code"), manual=manual)
            except OSError:
                self.json(507, {"error": "Eşleşme Windows’ta kaydedilemedi. Yeniden dene."})
                return
            if session:
                self.json(200, state.snapshot(),
                          f"{COOKIE_NAME}={session}; Path=/; Max-Age={SESSION_SECONDS}; HttpOnly; SameSite=Strict")
            elif manual:
                self.json(403, {"error": "Kod geçersiz, kullanılmış veya süresi dolmuş. Windows’ta Yeni QR’a bas."})
            else:
                self.json(403, {"error": "Bu QR kodu kullanılmış veya süresi dolmuş. Windows’ta yeni kod oluştur."})
            return
        if self.path == "/api/obs":
            self.obs_result(data.get("action"))
            return
        if self.path == "/api/audio-mixer":
            self.desktop_result(audio_mixer, data)
            return
        if self.path == "/api/window-close":
            self.desktop_result(close_window, data.get("window"))
            return
        if self.path == "/api/window-move":
            self.desktop_result(move_window, data.get("window"), data.get("position"))
            return
        if self.path == "/api/workflow":
            self.desktop_result(state.workflow, data.get("action"), data.get("revision"))
            return
        if self.path == "/api/layout-backup":
            self.desktop_result(state.reload_backup, data.get("action"), data.get("revision"))
            return
        if self.path == "/api/heart-rate":
            with state.lock:
                token = self.paired_token()
            if not token:
                self.json(401, {"error": "Bilgisayara yeniden bağlan."})
                return
            try:
                result = state.heart_rate.command(session_digest(token), data.get("action"), data.get("device"))
            except ValueError as exc:
                self.json(400, {"error": str(exc)})
            else:
                self.json(200, result)
            return
        if self.path == "/api/performance-mode":
            with state.lock:
                allowed = self.authorized()
            if not allowed:
                self.json(401, {"error": "Bağlantı sona erdi. QR ile yeniden bağlan."})
                return
            try:
                result = state.telemetry.set_performance_mode(data.get("mode"))
            except ValueError as exc:
                self.json(400, {"error": str(exc)})
            except PerformanceModeError as exc:
                self.json(409, {"error": str(exc)})
            else:
                self.json(200, result)
            return
        try:
            with state.lock:
                if not self.authorized():
                    status, result = 401, {"error": "Bağlantı sona erdi. QR ile yeniden bağlan."}
                elif self.path == "/api/assign":
                    status, result = 200, state.assign(data.get("slot"), data.get("app"), data.get("revision"))
                elif self.path == "/api/icon":
                    status, result = 200, state.set_icon(data.get("slot"), data.get("icon"), data.get("revision"))
                elif self.path == "/api/move":
                    status, result = 200, state.move(data.get("from"), data.get("to"), data.get("revision"))
                elif self.path == "/api/profile":
                    status, result = 200, state.select_profile(data.get("profile"), data.get("revision"))
                elif self.path == "/api/trigger":
                    status, result = 200, {"opened": state.trigger(data.get("slot"), data.get("revision"))}
                elif self.path == "/api/shortcut-window-close":
                    status, result = 200, state.close_shortcut_window(data.get("slot"), data.get("revision"), data.get("window"))
                elif self.path == "/api/open":
                    status, result = 200, {"opened": state.quick_open(data.get("app"))}
                elif self.path == "/api/game":
                    status, result = 200, {"opened": state.open_game(data.get("game"))}
                elif self.path == "/api/tool":
                    state.desktop_tool(data.get("action"))
                    status, result = 200, {"sent": True}
                elif self.path == "/api/media" and isinstance(data.get("action"), str) and data["action"] in MEDIA_KEYS:
                    state.media(data["action"])
                    status, result = 200, {"sent": True}
                else:
                    status, result = 400, {"error": "Bilinmeyen komut."}
        except LayoutChanged as exc:
            status, result = 409, {"error": str(exc), "refresh": True}
        except ValueError as exc:
            status, result = 400, {"error": str(exc)}
        except DesktopControlError as exc:
            status, result = 409, {"error": str(exc)}
        except OSError:
            status, result = 409, {"error": "Windows bu işlemi açamadı. Uygulamanın kurulu olduğunu kontrol et."}
        self.json(status, result)

    def desktop_result(self, operation, *args):
        with self.server.state.lock:
            allowed = self.authorized()
        if not allowed:
            self.json(401, {"error": "Bağlantı sona erdi. QR ile yeniden bağlan."})
            return
        try:
            result = operation(*args)
        except LayoutChanged as exc:
            self.json(409, {"error": str(exc), "refresh": True})
        except ValueError as exc:
            self.json(400, {"error": str(exc)})
        except (DesktopControlError, ObsError) as exc:
            self.json(409, {"error": str(exc)})
        except OSError:
            self.json(409, {"error": "Windows işlemi tamamlayamadı. Dosya ve uygulamaları kontrol et."})
        else:
            self.json(200, result)

    def obs_result(self, action):
        with self.server.state.lock:
            allowed = self.authorized()
        if not allowed:
            self.json(401, {"error": "Bağlantı sona erdi. QR ile yeniden bağlan."})
            return
        try:
            result = self.server.state.obs.run(action)
        except ValueError as exc:
            self.json(400, {"error": str(exc)})
        except ObsError as exc:
            if action == "start":
                self.server.state.telemetry.youtube.observe_obs(action)
            self.json(409, {"error": str(exc)})
        else:
            self.server.state.telemetry.youtube.observe_obs(action, result)
            self.json(200, result)
