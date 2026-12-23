import gzip
import json
import re
import threading
import time
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


CHANNEL = re.compile(r"UC[A-Za-z0-9_-]{22}")
PLAYER = re.compile(r"(?:var )?ytInitialPlayerResponse\s*=\s*(\{)")
VIEW_COUNT = re.compile(r'"videoViewCountRenderer"\s*:\s*(\{)')
DECODER = json.JSONDecoder()
MAX_PAGE = 2500000
POLL_SECONDS = 18
LIVE_TIMEOUT = 90


def public_live_status(html, channel):
    player = PLAYER.search(html)
    if not player:
        return False, None
    data = DECODER.raw_decode(html, player.start(1))[0]
    video = data.get("videoDetails") or {}
    if video.get("channelId") != channel:
        return False, None
    broadcast = (data.get("microformat") or {}).get("playerMicroformatRenderer", {}).get("liveBroadcastDetails", {})
    if video.get("isLive") is not True and broadcast.get("isLiveNow") is not True:
        return False, None
    for match in VIEW_COUNT.finditer(html):
        renderer = DECODER.raw_decode(html, match.start(1))[0]
        count = renderer.get("originalViewCount")
        if renderer.get("isLive") is True and isinstance(count, str) and re.fullmatch(r"[0-9]{1,10}", count):
            return True, int(count)
    return True, None


def read_public_live(channel):
    request = Request(f"https://www.youtube.com/channel/{channel}/live",
                      headers={"Accept-Language": "en-US,en;q=0.9", "Accept-Encoding": "gzip",
                               "User-Agent": "Mozilla/5.0"})
    with urlopen(request, timeout=3.5) as response:
        if response.headers.get("Content-Encoding") == "gzip":
            with gzip.GzipFile(fileobj=response) as page:
                body = page.read(MAX_PAGE + 1)
        else:
            body = response.read(MAX_PAGE + 1)
        if len(body) > MAX_PAGE or urlsplit(response.geturl()).hostname not in ("www.youtube.com", "youtube.com"):
            raise ValueError("Unexpected YouTube response")
    html = body.decode("utf-8", errors="replace")
    if "ytInitialData" not in html:
        raise ValueError("YouTube page unavailable")
    return public_live_status(html, channel)


class YouTubeMonitor:
    def __init__(self, channel_path, reader=read_public_live):
        try:
            channel = channel_path.read_text(encoding="utf-8-sig").strip()
        except (OSError, ValueError):
            channel = ""
        self.channel = channel if CHANNEL.fullmatch(channel) else None
        self.reader = reader
        self.lock = threading.Lock()
        self.started = None
        self.observed_active = False
        self.generation = 0
        self.pending = False
        self.last_check = float("-inf")
        self.live = False
        self.viewers = None
        self.failure = None

    def observe_obs(self, action, result=None):
        if not self.channel:
            return
        with self.lock:
            now = time.monotonic()
            active = bool(result and (result.get("live") or result.get("reconnecting")))
            if (action == "stop" and not active) or (action == "start" and result is None):
                self.reset()
                if action == "start":
                    self.failure = "OBS yayını başlatamadı"
            elif action == "start" or active:
                if self.started is None:
                    self.reset()
                    self.started = now
                self.observed_active |= active
            elif self.started is not None and self.observed_active and now - self.started >= 15:
                self.reset()

    def reset(self):
        self.generation += 1
        self.started = None
        self.observed_active = False
        self.last_check = float("-inf")
        self.live = False
        self.viewers = None
        self.failure = None

    def fetch(self, generation):
        live, viewers, failure = False, None, None
        try:
            live, viewers = self.reader(self.channel)
        except (OSError, ValueError, EOFError, AttributeError, TypeError):
            failure = "YouTube durumuna ulaşılamadı"
        finally:
            with self.lock:
                if self.generation == generation:
                    self.live, self.viewers, self.failure = live, viewers, failure
                self.pending = False

    def snapshot(self, fallback):
        if not self.channel:
            return fallback
        with self.lock:
            if self.started is None:
                return {"status": "error" if self.failure else "offline", "detail": self.failure, "viewers": None}
            now = time.monotonic()
            if not self.pending and now - self.last_check >= POLL_SECONDS:
                self.pending = True
                self.last_check = now
                threading.Thread(target=self.fetch, args=(self.generation,), daemon=True).start()
            if self.live:
                return {"status": "live", "viewers": self.viewers}
            detail = self.failure
            if not detail and now - self.started >= LIVE_TIMEOUT:
                detail = "YouTube canlıyı doğrulamadı" if self.observed_active else "OBS görüntü göndermiyor"
            return {"status": "error" if detail else "waiting", "detail": detail, "viewers": None}
