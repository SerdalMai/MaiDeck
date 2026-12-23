import csv
import ctypes
import datetime
import json
import math
import os
from pathlib import Path
import subprocess
import threading
import time

from youtube import YouTubeMonitor


GAME_GARAJ_MODES = {"office": "Ofis", "balanced": "Dengeli", "turbo": "Turbo", "custom": "Özel"}
GAME_GARAJ_PROFILES = {"office": 0, "balanced": 1, "turbo": 2}
GAME_GARAJ_PROFILE_PATH = (
    Path(os.environ.get("ProgramW6432") or os.environ.get("ProgramFiles", r"C:\Program Files"))
    / "OEM" / "Game Garaj Kontrol Merkezi" / "AiStoneService" / "MyControlCenter"
    / "UserPofiles" / "MainOption.json"
)


class PerformanceModeError(Exception):
    pass


def applied_game_garaj_profile():
    try:
        data = json.loads(GAME_GARAJ_PROFILE_PATH.read_text(encoding="utf-8-sig"))
        mode = data.get("OperatingMode") if isinstance(data, dict) else None
        return mode if type(mode) is int else None
    except (OSError, ValueError):
        return None


class FileTime(ctypes.Structure):
    _fields_ = [("value", ctypes.c_uint64)]


class MemoryStatus(ctypes.Structure):
    _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32),
                ("total", ctypes.c_uint64), ("available", ctypes.c_uint64),
                ("other", ctypes.c_uint64 * 5)]


def numeric(value, low, high):
    try:
        number = float(value)
    except (ValueError, TypeError):
        return None
    return round(number, 1) if math.isfinite(number) and low <= number <= high else None


def command(arguments, timeout=1.5):
    try:
        return subprocess.run(arguments, capture_output=True, check=True, timeout=timeout, text=True,
                              encoding="utf-8", errors="replace",
                              creationflags=subprocess.CREATE_NO_WINDOW).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def gpu_reading():
    smi = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "nvidia-smi.exe"
    if not smi.is_file():
        return {}
    output = command([str(smi), "--query-gpu=name,temperature.gpu,utilization.gpu,power.draw,fan.speed",
                      "--format=csv,noheader,nounits"])
    for row in csv.reader(output.splitlines(), skipinitialspace=True):
        if len(row) == 5:
            name, temperature, load, power, fan = row
            return {"name": name[:90], "temperature": numeric(temperature, 1, 130),
                    "load": numeric(load, 0, 100), "watts": numeric(power, 0, 1500),
                    "fanPercent": numeric(fan, 0, 100)}
    return {}


def hardware_sensors(probe):
    readings = command([str(probe)], timeout=2.5) if probe.is_file() else ""
    cpu = {}
    fans = []
    game_garaj = {}
    for line in readings.splitlines():
        fields = line.split("\t")
        if len(fields) == 3 and fields[0] == "GameGaraj":
            _, key, value = fields
            game_garaj[key] = value
            continue
        if len(fields) != 4:
            continue
        identifier, name, kind, value = fields
        if kind == "Temperature" and identifier.startswith(("/amdcpu/", "/intelcpu/")):
            temperature = numeric(value, 1, 130)
            if temperature is not None:
                cpu[name.casefold()] = temperature
        elif kind == "Fan":
            rpm = numeric(value, 0, 25000)
            if rpm is not None:
                fans.append({"name": name[:40], "rpm": round(rpm)})
    cpu_temp = numeric(game_garaj.get("cpuTemperature"), 1, 130)
    if cpu_temp is None:
        cpu_temp = next((value for name, value in cpu.items() if "tctl" in name or "package" in name), None)
    game_fans = []
    for key, name in (("cpuFan", "İşlemci"), ("gpuFan", "Ekran kartı")):
        rpm = numeric(game_garaj.get(key), 0, 25000)
        if rpm is not None:
            game_fans.append({"name": name, "rpm": round(rpm)})
    return {"cpuTemperature": cpu_temp, "fans": game_fans or fans[:8],
            "gpuTemperature": numeric(game_garaj.get("gpuTemperature"), 1, 130),
            "performanceMode": GAME_GARAJ_MODES.get(game_garaj.get("mode"))}


def stream_snapshot(path):
    try:
        with path.open(encoding="utf-8-sig") as file:
            data = json.loads(file.read(65536))
    except (OSError, ValueError):
        return {"connected": False, "youtube": {}, "kick": {}}
    if not isinstance(data, dict) or not isinstance(data.get("platforms"), dict):
        return {"connected": False, "youtube": {}, "kick": {}}
    result = {"connected": True}
    now = datetime.datetime.now(datetime.timezone.utc)
    for name in ("youtube", "kick"):
        item = data["platforms"].get(name)
        if not isinstance(item, dict):
            result[name] = {}
            continue
        viewers = item.get("viewers")
        live = item.get("isLive")
        age = None
        try:
            reported = datetime.datetime.fromisoformat(item.get("updatedAt", ""))
            if reported.tzinfo is not None:
                age = max(0, int((now - reported).total_seconds()))
        except (TypeError, ValueError, OverflowError):
            pass
        result[name] = {"viewers": viewers if type(viewers) is int and 0 <= viewers <= 10**9 else None,
                        "live": live if type(live) is bool else None, "ageSeconds": age}
    return result


class Telemetry:
    def __init__(self, stats, sensor_exe):
        self.stats = stats
        self.youtube = YouTubeMonitor(stats.with_name("youtube-channel.txt"))
        self.sensor_exe = sensor_exe
        self.lock = threading.Lock()
        self.sampled = self.sensor_sampled = float("-inf")
        self.cpu_previous = None
        self.cached = {}
        self.sensors = {}
        self.cpu_load()

    def cpu_load(self):
        idle, kernel, user = FileTime(), FileTime(), FileTime()
        if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
            return None
        old = self.cpu_previous
        total = kernel.value + user.value
        self.cpu_previous = idle.value, total
        if old and total > old[1]:
            return round(max(0, min(100, 100 * (1 - (idle.value - old[0]) / (total - old[1])))))
        return None

    def set_performance_mode(self, mode):
        if not isinstance(mode, str) or mode not in GAME_GARAJ_PROFILES:
            raise ValueError("Ofis, Dengeli veya Turbo modunu seç.")
        profile = GAME_GARAJ_PROFILES[mode]
        with self.lock:
            if not self.sensor_exe.is_file() or applied_game_garaj_profile() is None:
                raise PerformanceModeError("Game Garaj Kontrol Merkezi’ne ulaşılamıyor.")
            output = command([str(self.sensor_exe), "--set-mode", mode], timeout=3)
            if f"GameGaraj\tmode\t{mode}" not in output.splitlines():
                self.sampled = self.sensor_sampled = float("-inf")
                raise PerformanceModeError("Mod seçilemedi. Game Garaj’da Ana Sayfa’nın açık ve modun seçilebilir olduğunu kontrol et.")
            # The WinUI selection can change before the Game Garaj service applies the profile.
            deadline = time.monotonic() + 2.4
            while applied_game_garaj_profile() != profile:
                if time.monotonic() >= deadline:
                    self.sampled = self.sensor_sampled = float("-inf")
                    raise PerformanceModeError("Game Garaj mod değişikliğini doğrulamadı. Biraz sonra yeniden dene.")
                time.sleep(.15)
            name = GAME_GARAJ_MODES[mode]
            self.sensors["performanceMode"] = self.cached["performanceMode"] = name
            return {"performanceMode": name}

    def snapshot(self):
        with self.lock:
            now = time.monotonic()
            if now - self.sampled >= 5:
                if now - self.sensor_sampled >= 16:
                    self.sensors = hardware_sensors(self.sensor_exe)
                    self.sensor_sampled = now
                memory = MemoryStatus(length=ctypes.sizeof(MemoryStatus))
                ram = None
                if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
                    ram = round((memory.total - memory.available) / (1024**3), 1), round(memory.total / (1024**3), 1)
                gpu = gpu_reading()
                if self.sensors["gpuTemperature"] is not None:
                    gpu["temperature"] = self.sensors["gpuTemperature"]
                self.cached = {"cpuLoad": self.cpu_load(), "cpuTemperature": self.sensors["cpuTemperature"],
                               "gpu": gpu, "fans": self.sensors["fans"], "ram": ram,
                               "performanceMode": self.sensors["performanceMode"]}
                self.sampled = now
        streams = stream_snapshot(self.stats)
        streams["youtube"] = self.youtube.snapshot(streams["youtube"])
        return {**self.cached, "streams": streams}
