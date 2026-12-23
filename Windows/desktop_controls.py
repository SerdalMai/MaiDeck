import ctypes
from ctypes import wintypes
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import re
import threading

import comtypes
from comtypes.client import CreateObject
import psutil
from pycaw.constants import AudioSessionState, DEVICE_STATE, EDataFlow
from pycaw.pycaw import AudioSession, AudioUtilities, IAudioSessionControl2
from storage import save_json


class DesktopControlError(Exception):
    pass


AUDIO_NAMES = {"spotify.exe": "Spotify", "discord.exe": "Discord", "discordptb.exe": "Discord PTB",
               "discordcanary.exe": "Discord Canary", "chrome.exe": "Google Chrome",
               "msedge.exe": "Microsoft Edge", "firefox.exe": "Firefox", "obs64.exe": "OBS Studio"}
audio_lock = threading.Lock()


def audio_groups():
    groups = {}
    devices = AudioUtilities.GetAllDevices(EDataFlow.eRender.value, DEVICE_STATE.ACTIVE.value)
    for device in devices:
        try:
            sessions = device.AudioSessionManager.GetSessionEnumerator()
        except comtypes.COMError:
            continue
        for index in range(sessions.GetCount()):
            try:
                control = sessions.GetSession(index).QueryInterface(IAudioSessionControl2)
                session = AudioSession(control)
                if session.State == AudioSessionState.Expired or not session.ProcessId:
                    continue
                process = session.Process
                if process is None:
                    continue
                name = process.name()
                try:
                    identity = process.exe()
                except psutil.AccessDenied:
                    identity = name
                key = hashlib.sha256(identity.casefold().encode("utf-8")).hexdigest()[:24]
                group = groups.setdefault(key, {"id": key, "name": AUDIO_NAMES.get(name.casefold(), Path(name).stem),
                                                "controls": [], "sessions": []})
                session_id = (session.InstanceIdentifier, f"{device.id}:{session.Identifier}")
                volume = session.SimpleAudioVolume
                group["sessions"].append(session_id)
                group["controls"].append(volume)
            except (comtypes.COMError, psutil.Error):
                continue
    return groups


def audio_mixer(data=None):
    if data is not None:
        app, volume, muted = data.get("app"), data.get("volume"), data.get("muted")
        if (not isinstance(app, str) or len(app) != 24 or
                not ((type(volume) is int and 0 <= volume <= 100 and muted is None) or
                     (type(muted) is bool and volume is None))):
            raise ValueError("Geçersiz ses ayarı.")
    with audio_lock:
        comtypes.CoInitialize()
        groups = {}
        try:
            groups = audio_groups()
            if data is not None:
                group = groups.get(app)
                if group is None:
                    raise DesktopControlError("Uygulamanın ses oturumu kapandı. Listeyi yenile.")
                for control in group["controls"]:
                    if volume is not None:
                        control.SetMasterVolume(volume / 100, None)
                    else:
                        control.SetMute(muted, None)
            result = []
            for key, group in groups.items():
                try:
                    levels = [round(control.GetMasterVolume() * 100) for control in group["controls"]]
                    muted_states = [bool(control.GetMute()) for control in group["controls"]]
                except comtypes.COMError:
                    continue
                result.append({"id": key, "name": group["name"], "volume": max(levels), "muted": all(muted_states)})
            return {"apps": sorted(result, key=lambda item: (item["name"].casefold(), item["id"]))}
        except comtypes.COMError as exc:
            raise DesktopControlError("Windows ses mikseri yanıt vermedi. Listeyi yenile.") from exc
        finally:
            groups.clear()
            group = control = None
            comtypes.CoUninitialize()


def game_audio(path, restore=False):
    with audio_lock:
        comtypes.CoInitialize()
        groups = {}
        control = None
        try:
            groups = audio_groups()
            previous = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
            if not isinstance(previous, dict):
                raise ValueError("Invalid saved audio profile")
            controls = {instance: (group["name"], volume, stable)
                        for group in groups.values()
                        if group["name"].startswith("Discord") or group["name"] == "Spotify"
                        for (instance, stable), volume in zip(group["sessions"], group["controls"])}
            if restore:
                restored = 0
                remaining = {}
                for key, saved in previous.items():
                    matches = [key] if key in controls else [
                        instance for instance, (_, _, stable) in controls.items()
                        if stable == saved["session"] and instance not in previous]
                    unambiguous = sum(item["session"] == saved["session"] for item in previous.values()) == 1
                    if len(matches) == 1 and (key in controls or unambiguous):
                        control = controls[matches[0]][1]
                        control.SetMasterVolume(saved["volume"], None)
                        restored += 1
                    else:
                        remaining[key] = saved
                if remaining:
                    save_json(path, remaining)
                else:
                    path.unlink(missing_ok=True)
                return restored, len(remaining)
            changes = {}
            for key, (name, control, stable) in controls.items():
                level = control.GetMasterVolume()
                chosen = min(level, .30) if name == "Spotify" else .75
                if abs(chosen - level) >= .005:
                    previous.setdefault(key, {"session": stable, "volume": level})
                    changes[key] = chosen
            if changes:
                save_json(path, previous)
                for key, level in changes.items():
                    control = controls[key][1]
                    control.SetMasterVolume(level, None)
            return len(changes)
        except (comtypes.COMError, OSError, ValueError, KeyError, TypeError) as exc:
            raise DesktopControlError("Ses profili tamamlanamadı. Ses mikserini kontrol et.") from exc
        finally:
            groups.clear()
            controls = control = None
            comtypes.CoUninitialize()


def desktop_windows():
    user = ctypes.WinDLL("user32", use_last_error=True)
    dwm = ctypes.windll.dwmapi
    handle = wintypes.HWND
    enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, handle, wintypes.LPARAM)
    user.EnumWindows.argtypes = (enum_proc, wintypes.LPARAM)
    user.EnumChildWindows.argtypes = (handle, enum_proc, wintypes.LPARAM)
    user.IsWindowVisible.argtypes = (handle,)
    user.GetWindow.argtypes = (handle, wintypes.UINT)
    user.GetWindow.restype = handle
    user.GetShellWindow.restype = handle
    user.GetWindowLongW.argtypes = (handle, ctypes.c_int)
    user.GetWindowTextW.argtypes = (handle, wintypes.LPWSTR, ctypes.c_int)
    user.GetClassNameW.argtypes = (handle, wintypes.LPWSTR, ctypes.c_int)
    user.GetWindowThreadProcessId.argtypes = (handle, ctypes.POINTER(wintypes.DWORD))
    dwm.DwmGetWindowAttribute.argtypes = (handle, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD)
    windows = {}
    shell = user.GetShellWindow()

    def frame_process(frame, owner):
        app_pid = wintypes.DWORD()

        @enum_proc
        def find(child, _):
            name = ctypes.create_unicode_buffer(80)
            user.GetClassNameW(child, name, len(name))
            if name.value != "Windows.UI.Core.CoreWindow":
                return True
            user.GetWindowThreadProcessId(child, ctypes.byref(app_pid))
            return not app_pid.value

        user.EnumChildWindows(frame, find, 0)
        return app_pid.value or owner

    @enum_proc
    def collect(hwnd, _):
        if (hwnd == shell or not user.IsWindowVisible(hwnd) or user.GetWindow(hwnd, 4)
                or user.GetWindowLongW(hwnd, -20) & 0x80):
            return True
        cloaked = wintypes.DWORD()
        if dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked)) == 0 and cloaked.value:
            return True
        title = ctypes.create_unicode_buffer(241)
        if user.GetWindowTextW(hwnd, title, len(title)) and title.value.strip():
            pid = wintypes.DWORD()
            thread = user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if thread:
                window_class = ctypes.create_unicode_buffer(256)
                user.GetClassNameW(hwnd, window_class, len(window_class))
                key = hashlib.sha256(f"{hwnd}:{pid.value}:{thread}".encode()).hexdigest()[:24]
                owner = pid.value
                if window_class.value == "ApplicationFrameWindow":
                    owner = frame_process(hwnd, owner)
                windows[key] = {"id": key, "title": title.value.strip(), "handle": hwnd,
                                "pid": owner, "class": window_class.value}
        return True

    user.EnumWindows(collect, 0)
    return windows


def list_windows():
    return {"windows": [{"id": item["id"], "title": item["title"]} for item in desktop_windows().values()],
            "monitorCount": len(monitor_areas())}


class MonitorInfo(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("bounds", wintypes.RECT), ("work", wintypes.RECT),
                ("flags", wintypes.DWORD)]


def monitor_areas():
    user = ctypes.windll.user32
    handle = wintypes.HMONITOR
    callback = ctypes.WINFUNCTYPE(wintypes.BOOL, handle, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
    user.EnumDisplayMonitors.argtypes = (wintypes.HDC, ctypes.POINTER(wintypes.RECT), callback, wintypes.LPARAM)
    user.GetMonitorInfoW.argtypes = (handle, ctypes.POINTER(MonitorInfo))
    monitors = {}

    @callback
    def collect(monitor, _dc, _rect, _context):
        info = MonitorInfo(size=ctypes.sizeof(MonitorInfo))
        if user.GetMonitorInfoW(monitor, ctypes.byref(info)):
            monitors[monitor] = info.work
        return True

    user.EnumDisplayMonitors(None, None, collect, 0)
    return monitors


def move_window(key, position):
    if not isinstance(key, str) or len(key) != 24 or position not in ("left", "right", "monitor"):
        raise ValueError("Geçersiz pencere konumu.")
    window = desktop_windows().get(key)
    if window is None:
        raise DesktopControlError("Pencere artık açık değil. Listeyi yenile.")
    user = ctypes.WinDLL("user32", use_last_error=True)
    hwnd = window["handle"]
    handle = wintypes.HWND
    user.MonitorFromWindow.argtypes = (handle, wintypes.DWORD)
    user.MonitorFromWindow.restype = wintypes.HMONITOR
    user.GetWindowRect.argtypes = (handle, ctypes.POINTER(wintypes.RECT))
    user.ShowWindowAsync.argtypes = (handle, ctypes.c_int)
    user.IsZoomed.argtypes = user.IsIconic.argtypes = (handle,)
    user.SetWindowPos.argtypes = (handle, handle, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT)
    user.SetThreadDpiAwarenessContext.argtypes = (ctypes.c_void_p,)
    user.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
    previous = user.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
    try:
        monitors = monitor_areas()
        current = user.MonitorFromWindow(hwnd, 2)
        work = monitors.get(current)
        original = wintypes.RECT()
        if not work or not user.GetWindowRect(hwnd, ctypes.byref(original)):
            raise DesktopControlError("Pencerenin ekranı bulunamadı.")
        if position == "monitor":
            if len(monitors) < 2:
                raise DesktopControlError("Windows’ta ikinci bir ekran algılanmadı.")
            order = sorted(monitors, key=lambda key: (monitors[key].left, monitors[key].top))
            work = monitors[order[(order.index(current) + 1) % len(order)]]
            width = min(max(100, original.right - original.left), work.right - work.left)
            height = min(max(80, original.bottom - original.top), work.bottom - work.top)
            x, y = work.left + (work.right - work.left - width) // 2, work.top + (work.bottom - work.top - height) // 2
        else:
            split = work.left + (work.right - work.left) // 2
            x, y = (work.left if position == "left" else split), work.top
            width = (split - work.left) if position == "left" else (work.right - split)
            height = work.bottom - work.top
        if user.IsZoomed(hwnd) or user.IsIconic(hwnd):
            user.ShowWindowAsync(hwnd, 9)
        if not user.SetWindowPos(hwnd, None, x, y, width, height, 0x4014):
            raise DesktopControlError("Windows pencereyi taşıyamadı.")
        return {"sent": True}
    finally:
        if previous:
            user.SetThreadDpiAwarenessContext(previous)


def close_window(key, candidates=None):
    if not isinstance(key, str) or len(key) != 24:
        raise ValueError("Geçersiz pencere.")
    window = (desktop_windows() if candidates is None else candidates).get(key)
    if window is None:
        raise DesktopControlError("Pencere artık açık değil. Listeyi yenile.")
    post = ctypes.WinDLL("user32", use_last_error=True).PostMessageW
    post.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    if not post(window["handle"], 0x0010, 0, 0):
        raise DesktopControlError("Windows kapatma isteğini uygulamaya iletemedi.")
    return {"sent": True}


SHELL_APP = re.compile(r'"?shell:AppsFolder\\([^"\s]+)"?', re.IGNORECASE)
WINDOWS = Path(os.environ.get("WINDIR", r"C:\Windows"))


def path_identity(path):
    return "exe:" + os.path.normcase(os.path.normpath(path))


@lru_cache(maxsize=128)
def link_identity(path, modified):
    shell = link = None
    comtypes.CoInitialize()
    try:
        shell = CreateObject("WScript.Shell", dynamic=True)
        link = shell.CreateShortcut(path)
        target, arguments = link.TargetPath, link.Arguments.strip()
        if os.path.basename(target).casefold() == "explorer.exe":
            packaged = SHELL_APP.fullmatch(arguments)
            if packaged:
                return "app:" + packaged[1].casefold()
        if not arguments and Path(target).is_absolute() and Path(target).suffix.casefold() == ".exe":
            return path_identity(target)
    except (comtypes.COMError, OSError):
        pass
    finally:
        link = shell = None
        comtypes.CoUninitialize()
    return None


def shortcut_identities(target):
    packaged = SHELL_APP.fullmatch(target)
    if packaged:
        return {"app:" + packaged[1].casefold()}
    if target == "ms-settings:":
        return {"app:windows.immersivecontrolpanel_cw5n1h2txyewy!microsoft.windows.immersivecontrolpanel",
                path_identity(str(WINDOWS / "ImmersiveControlPanel" / "SystemSettings.exe"))}
    path = Path(target)
    if not path.is_absolute():
        return set()
    if path.suffix.casefold() == ".lnk":
        try:
            identity = link_identity(target, path.stat().st_mtime_ns)
        except OSError:
            return set()
        return {identity} if identity else set()
    if path.suffix.casefold() == ".exe":
        result = {path_identity(target)}
        if path_identity(target) == path_identity(str(WINDOWS / "System32" / "notepad.exe")):
            result.add("app:microsoft.windowsnotepad_8wekyb3d8bbwe!app")
        return result
    return set()


def process_identities(pid):
    kernel = ctypes.windll.kernel32
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.GetApplicationUserModelId.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.UINT), wintypes.LPWSTR)
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    identities = set()
    handle = kernel.OpenProcess(0x1000, False, pid)
    if handle:
        try:
            length = wintypes.UINT(256)
            name = ctypes.create_unicode_buffer(length.value)
            if kernel.GetApplicationUserModelId(handle, ctypes.byref(length), name) == 0:
                identities.add("app:" + name.value.casefold())
        finally:
            kernel.CloseHandle(handle)
    try:
        identities.add(path_identity(psutil.Process(pid).exe()))
    except psutil.Error:
        pass
    return identities


def shortcut_windows(targets):
    by_target = {index: shortcut_identities(target) for index, target in targets.items()}
    by_target = {index: keys for index, keys in by_target.items() if keys}
    matches = {}
    if by_target:
        processes = {}
        explorer = path_identity(str(WINDOWS / "explorer.exe"))
        for window in desktop_windows().values():
            pid = window["pid"]
            if pid not in processes:
                processes[pid] = process_identities(pid)
            for index, keys in by_target.items():
                matched = processes[pid] & keys
                if matched and (explorer not in matched or window["class"] in ("CabinetWClass", "ExploreWClass")):
                    matches.setdefault(index, {})[window["id"]] = window
    return matches
