import base64
from configparser import ConfigParser, Error as ConfigError
from contextlib import suppress
import hashlib
import json
import os
from pathlib import Path
import re
import threading
from uuid import uuid4

from websocket import WebSocketException, create_connection


SCENES = {
    "starting": ("Yayın Başlıyor", "Yayın Birazdan Başlıyor", "Starting Soon"),
    "live": ("Sahne", "Canlı", "Canlı Yayın", "Live"),
    "break": ("Kısa Mola", "Ara Veriyoruz", "Mola", "BRB", "Be Right Back"),
    "ending": ("Yayın Bitti", "Yayın Sona Erdi", "Stream Ending", "Ending"),
}
CONTROL_ACTIONS = frozenset(("status", "prepare", "start", "stop", "mic", "camera", "record", "replay"))


class ObsError(Exception):
    pass


class ObsRequestError(ObsError):
    pass


def config_path():
    return Path(os.environ.get("APPDATA", "")) / "obs-studio" / "plugin_config" / "obs-websocket" / "config.json"


def pulsoid_widget(root=None):
    if root is None:
        root = Path(os.environ.get("APPDATA", "")) / "obs-studio"
    config = ConfigParser(interpolation=None, strict=False)
    try:
        config.read(root / "user.ini", encoding="utf-8-sig")
        collection = config.get("Basic", "SceneCollectionFile", fallback="")
        if not collection or Path(collection).name != collection:
            return None
        filename = collection if collection.endswith(".json") else collection + ".json"
        scene = json.loads((root / "basic" / "scenes" / filename).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, ConfigError):
        return None
    for source in scene.get("sources", ()):
        if source.get("id") != "browser_source":
            continue
        url = source.get("settings", {}).get("url")
        if isinstance(url, str) and re.fullmatch(
                r"https://pulsoid\.net/widget/view/[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", url):
            return url
    return None


def auth_response(password, auth):
    secret = base64.b64encode(hashlib.sha256((password + auth["salt"]).encode("utf-8")).digest())
    return base64.b64encode(hashlib.sha256(secret + auth["challenge"].encode("utf-8")).digest()).decode("ascii")


class ObsWire:
    def __init__(self, socket, password):
        self.socket = socket
        hello = self.receive(0)
        identify = {"rpcVersion": 1, "eventSubscriptions": 0}
        if "authentication" in hello:
            if not password:
                raise ObsError("OBS WebSocket parolası bulunamadı. OBS’nin WebSocket ayarlarını kontrol et.")
            identify["authentication"] = auth_response(password, hello["authentication"])
        else:
            raise ObsError("OBS WebSocket kimlik doğrulamasını etkinleştir.")
        self.send(1, identify)
        self.receive(2)

    def send(self, opcode, payload):
        self.socket.send(json.dumps({"op": opcode, "d": payload}))

    def receive(self, opcode):
        message = json.loads(self.socket.recv())
        if not isinstance(message, dict) or message.get("op") != opcode or not isinstance(message.get("d"), dict):
            raise ObsError("OBS beklenmeyen bir yanıt gönderdi.")
        return message["d"]

    def request(self, kind, data=None):
        request_id = uuid4().hex
        message = {"requestType": kind, "requestId": request_id}
        if data is not None:
            message["requestData"] = data
        self.send(6, message)
        response = self.receive(7)
        if response.get("requestId") != request_id:
            raise ObsError("OBS komutu doğrulanamadı.")
        status = response.get("requestStatus", {})
        if not status.get("result"):
            if kind == "StartStream":
                raise ObsError("OBS yayını başlatamadı. OBS’de yayın hesabını ve çıkış ayarlarını kontrol et.")
            if kind == "StopStream":
                raise ObsError("OBS yayını durduramadı. OBS’deki yayın durumuna bak.")
            raise ObsRequestError("OBS komutu tamamlayamadı.")
        return response.get("responseData", {})


class ObsController:
    def __init__(self, settings=None, connector=create_connection):
        self.settings = Path(settings) if settings else config_path()
        self.connector = connector
        self.lock = threading.Lock()

    def _settings(self):
        try:
            data = json.loads(self.settings.read_text(encoding="utf-8-sig"))
        except FileNotFoundError:
            raise ObsError("OBS’yi aç. Araçlar → WebSocket Sunucu Ayarları bölümünü kontrol et.") from None
        except (OSError, ValueError):
            raise ObsError("OBS WebSocket ayarları okunamadı.") from None
        if not isinstance(data, dict) or not data.get("server_enabled"):
            raise ObsError("OBS’de Araçlar → WebSocket Sunucu Ayarları bölümünden sunucuyu etkinleştir.")
        port = data.get("server_port", 4455)
        if type(port) is not int or not 1 <= port <= 65535:
            raise ObsError("OBS’nin WebSocket portu geçersiz.")
        return port, data.get("server_password", "")

    @staticmethod
    def _scene_names(data):
        found = {item["sceneName"].strip().casefold(): item["sceneName"]
                 for item in data.get("scenes", []) if isinstance(item.get("sceneName"), str)}
        return {action: next((found[name.casefold()] for name in names if name.casefold() in found), "")
                for action, names in SCENES.items()}

    @staticmethod
    def _controls(obs, live_scene):
        microphone = obs.request("GetSpecialInputs").get("mic1") or ""
        inputs = obs.request("GetInputList").get("inputs", [])
        if not microphone:
            microphone = next((item["inputName"] for item in inputs
                               if item.get("inputName", "").casefold() in ("mic/aux", "mikrofon")), "")
        camera = None
        if live_scene:
            camera_kinds = ("dshow_input", "av_capture_input", "v4l2_input", "pipewire_video_capture")
            names = {item["inputName"] for item in inputs if item.get("inputKind") in camera_kinds}
            if names:
                items = obs.request("GetSceneItemList", {"sceneName": live_scene}).get("sceneItems", [])
                candidates = [item for item in items if item.get("sourceName") in names]
                camera = next((item for item in candidates if item.get("sourceName") == "Video Yakalama Aygıtı"),
                              candidates[0] if len(candidates) == 1 else None)
        return microphone, camera

    def run(self, action="status"):
        select = isinstance(action, str) and action.startswith("scene:")
        if not select and (not isinstance(action, str) or (action not in SCENES and action not in CONTROL_ACTIONS)):
            raise ValueError("Geçersiz OBS komutu.")
        with self.lock:
            connection = None
            try:
                port, password = self._settings()
                connection = self.connector(f"ws://127.0.0.1:{port}", timeout=2.5, suppress_origin=True,
                                            http_no_proxy=["127.0.0.1"])
                obs = ObsWire(connection, password)
                scenes = obs.request("GetSceneList")
                scene_names = self._scene_names(scenes)
                items = sorted(scenes.get("scenes", []), key=lambda item: item.get("sceneIndex", 0), reverse=True)
                scene_list = [item["sceneName"] for item in items if item.get("sceneName")]
                if select and action[6:] not in scene_list:
                    raise ObsError("Sahne artık yok. OBS listesini yenile.")
                active_scene = scenes.get("currentProgramSceneName") or ""
                stream = obs.request("GetStreamStatus")
                record = obs.request("GetRecordStatus")
                replay = False
                with suppress(ObsRequestError):
                    replay = bool(obs.request("GetReplayBufferStatus").get("outputActive"))
                microphone, camera = self._controls(obs, scene_names["live"])
                mic_muted = None
                if microphone:
                    with suppress(ObsRequestError):
                        mic_muted = bool(obs.request("GetInputMute", {"inputName": microphone}).get("inputMuted"))
                camera_on = bool(camera["sceneItemEnabled"]) if camera is not None else None
                message = ""
                if select or action in SCENES:
                    active_scene = action[6:] if select else scene_names[action]
                    if not active_scene:
                        raise ObsError(f"OBS’de “{SCENES[action][0]}” sahnesi bulunamadı. Sahne koleksiyonunu kontrol et.")
                    obs.request("SetCurrentProgramScene", {"sceneName": active_scene})
                    message = active_scene + " sahnesi seçildi."
                elif action == "prepare":
                    if stream.get("outputActive") or stream.get("outputReconnecting"):
                        message = "OBS yayında. Etkin sahne korundu."
                    elif not scene_names["starting"]:
                        raise ObsError("OBS’de Yayın Başlıyor sahnesi bulunamadı.")
                    else:
                        active_scene = scene_names["starting"]
                        obs.request("SetCurrentProgramScene", {"sceneName": active_scene})
                        message = "Yayın Başlıyor sahnesi hazır."
                elif action == "start":
                    if stream.get("outputActive") or stream.get("outputReconnecting"):
                        message = "Yayın zaten açık."
                    else:
                        obs.request("StartStream")
                        message = "Yayını başlatma komutu gönderildi."
                        stream = obs.request("GetStreamStatus")
                elif action == "stop":
                    if stream.get("outputActive") or stream.get("outputReconnecting"):
                        obs.request("StopStream")
                        message = "Yayını durdurma komutu gönderildi."
                        stream = obs.request("GetStreamStatus")
                    else:
                        message = "Yayın zaten kapalı."
                elif action == "mic":
                    if mic_muted is None:
                        raise ObsError("OBS’de mikrofon kaynağı bulunamadı.")
                    mic_muted = not mic_muted
                    obs.request("SetInputMute", {"inputName": microphone, "inputMuted": mic_muted})
                    message = "OBS mikrofonu kapatıldı." if mic_muted else "OBS mikrofonu açıldı."
                elif action == "camera":
                    if camera_on is None:
                        raise ObsError("Canlı sahnede tek bir kamera kaynağı bulunamadı.")
                    camera_on = not camera_on
                    obs.request("SetSceneItemEnabled", {"sceneName": scene_names["live"],
                                                       "sceneItemId": camera["sceneItemId"],
                                                       "sceneItemEnabled": camera_on})
                    message = "OBS kamera görüntüsü açıldı." if camera_on else "OBS kamera görüntüsü gizlendi."
                elif action == "record":
                    recording = bool(record.get("outputActive"))
                    obs.request("StopRecord" if recording else "StartRecord")
                    message = "Kaydı durdurma komutu gönderildi." if recording else "Kaydı başlatma komutu gönderildi."
                    record = obs.request("GetRecordStatus")
                elif action == "replay":
                    if not replay:
                        raise ObsError("Kesit kaydetmek için OBS’de Tekrar Arabelleği’ni başlat.")
                    obs.request("SaveReplayBuffer")
                    message = "Kesiti kaydetme komutu gönderildi."
                return {"scene": active_scene, "scenes": scene_names, "sceneList": scene_list, "live": bool(stream.get("outputActive")),
                        "reconnecting": bool(stream.get("outputReconnecting")), "micMuted": mic_muted,
                        "cameraOn": camera_on, "recording": bool(record.get("outputActive")),
                        "replayReady": replay, "message": message}
            except (OSError, WebSocketException, json.JSONDecodeError, KeyError, TypeError) as exc:
                if connection is None:
                    raise ObsError("OBS’ye ulaşılamadı. OBS’nin açık ve WebSocket sunucusunun etkin olduğunu kontrol et.") from exc
                raise ObsError("OBS bağlantıyı kapattı. OBS’deki WebSocket ayarlarını kontrol et.") from exc
            finally:
                if connection is not None:
                    with suppress(OSError, WebSocketException):
                        connection.close(timeout=.2)
