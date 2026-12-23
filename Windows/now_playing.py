import asyncio
import hashlib
import threading
import time
from itertools import chain
from pathlib import PureWindowsPath


def app_name(source):
    app_id = PureWindowsPath(source).name
    if app_id.casefold().endswith(".exe"):
        app_id = app_id[:-4]
    key = app_id.casefold()
    if key.startswith("spotifyab.") or key == "spotify":
        return "Spotify"
    if key.startswith(("youtube music", "youtubemusic")):
        return "YouTube Music"
    if key.startswith("microsoft.zunemusic"):
        return "Medya Oynatıcı"
    if key.startswith("microsoft.zunevideo"):
        return "Filmler ve TV"
    if key.startswith(("microsoftedge", "msedge")):
        return "Microsoft Edge"
    if key.startswith("chrome"):
        return "Google Chrome"
    if key.startswith(("firefox", "mozilla.firefox")):
        return "Firefox"
    if key == "vlc":
        return "VLC"
    return app_id.split("!", 1)[0][:100] or "Windows medya oturumu"


async def read_media_status(manager_type, status):
    manager = await manager_type.request_async()
    current = manager.get_current_session()
    sessions = chain((current,), manager.get_sessions()) if current else manager.get_sessions()
    paused = None
    for session in sessions:
        try:
            playback = session.get_playback_info().playback_status
            if playback != status.PLAYING and not (session is current and playback == status.PAUSED):
                continue
            metadata = await session.try_get_media_properties_async()
            if metadata is None:
                continue
            source = app_name(session.source_app_user_model_id)
            playing = playback == status.PLAYING
            track = {"app": source, "title": metadata.title.strip()[:240],
                     "artist": metadata.artist.strip()[:160], "playing": playing}
            if playing:
                return track, metadata, session.source_app_user_model_id
            if track["title"]:
                paused = track, metadata, session.source_app_user_model_id
        except OSError:
            # An app can close its media session while Windows is reading it.
            continue
    return paused


async def read_cover(metadata):
    from winrt.windows.storage.streams import DataReader

    reference = metadata.thumbnail
    if reference is None:
        return None
    with await reference.open_read_async() as stream:
        size = stream.size
        if not 0 < size <= 1024 * 1024:
            return None
        with DataReader(stream.get_input_stream_at(0)) as reader:
            if await reader.load_async(size) != size:
                return None
            data = bytearray(size)
            reader.read_bytes(data)
    if data.startswith(b"\xff\xd8\xff"):
        content_type = "image/jpeg"
    elif data.startswith(b"\x89PNG\r\n\x1a\n"):
        content_type = "image/png"
    elif data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        content_type = "image/webp"
    else:
        return None
    return hashlib.sha256(data).hexdigest(), bytes(data), content_type


class NowPlaying:
    def __init__(self):
        self._lock = threading.Lock()
        self._checked_at = float("-inf")
        self._track = None
        self._cover_key = None
        self._cover = None
        self._cover_retry = 0

    def artwork(self, key):
        cover = self._cover
        if cover and cover[0] == key:
            return cover[1], cover[2]
        return None

    async def _query(self, manager_type, status):
        result = await asyncio.wait_for(read_media_status(manager_type, status), timeout=1.5)
        if not result:
            self._cover_key = self._cover = None
            return None
        track, metadata, source = result
        key = (source, metadata.title, metadata.artist, metadata.album_title, metadata.track_number)
        if key != self._cover_key or (self._cover is None and time.monotonic() >= self._cover_retry):
            self._cover_key = key
            try:
                self._cover = await asyncio.wait_for(read_cover(metadata), timeout=.6)
            except (ImportError, OSError, RuntimeError, TimeoutError, ValueError, TypeError):
                self._cover = None
            self._cover_retry = time.monotonic() + 15
        if self._cover:
            track["artwork"] = self._cover[0]
        return track

    def snapshot(self):
        if not self._lock.acquire(blocking=False):
            return self._track
        try:
            if time.monotonic() - self._checked_at < 2:
                return self._track
            try:
                from winrt.runtime import ApartmentType, init_apartment, uninit_apartment
                from winrt.windows.media.control import (
                    GlobalSystemMediaTransportControlsSessionManager as Manager,
                    GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status,
                )

                init_apartment(ApartmentType.MULTI_THREADED)
                try:
                    self._track = asyncio.run(self._query(Manager, Status))
                finally:
                    uninit_apartment()
            except (ImportError, OSError, RuntimeError, TimeoutError):
                self._track = None
            self._checked_at = time.monotonic()
            return self._track
        finally:
            self._lock.release()
