import hashlib
import io
import json
import os
import re
import threading
from pathlib import Path
from zipfile import BadZipFile, ZipFile


MAX_SIZE = 32 * 1024 * 1024
ASSET = "assets/maideck-release.json"
PACKAGE = "app.maideck.remote"


class AndroidRelease:
    def __init__(self, path):
        self.path = Path(path) if path else None
        self.lock = threading.Lock()
        self.stamp = None
        self.current = (None, None)

    def snapshot(self):
        if self.path is None:
            return None, None
        with self.lock:
            try:
                with self.path.open("rb") as stream:
                    stat = os.fstat(stream.fileno())
                    stamp = stat.st_ino, stat.st_mtime_ns, stat.st_size
                    if stamp == self.stamp:
                        return self.current
                    package = stream.read(MAX_SIZE + 1) if 0 < stat.st_size <= MAX_SIZE else None
                if not package or len(package) > MAX_SIZE:
                    return None, None
                self.current = package, release_metadata(package)
                self.stamp = stamp
                return self.current
            except OSError:
                return None, None


def release_metadata(package):
    try:
        with ZipFile(io.BytesIO(package)) as archive:
            entry = archive.getinfo(ASSET)
            if entry.file_size > 1024:
                return None
            data = json.loads(archive.read(entry))
    except (BadZipFile, KeyError, OSError, TypeError, ValueError, RuntimeError):
        return None
    if not isinstance(data, dict):
        return None
    code, name = data.get("version_code"), data.get("version_name")
    if (data.get("package") != PACKAGE or type(code) is not int or not 0 < code <= 2_100_000_000
            or not isinstance(name, str) or not re.fullmatch(r"[0-9A-Za-z._-]{1,40}", name)):
        return None
    return {"version_code": code, "version_name": name, "sha256": hashlib.sha256(package).hexdigest(),
            "size": len(package)}
