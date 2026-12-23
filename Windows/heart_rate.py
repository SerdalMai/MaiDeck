import asyncio
import threading
import time


SERVICE = "0000180d-0000-1000-8000-00805f9b34fb"
MEASUREMENT = "00002a37-0000-1000-8000-00805f9b34fb"


def decode_bpm(data):
    if not data or data[0] & 6 == 4:  # The sensor supports contact detection and has lost contact.
        return None
    size = 2 if data[0] & 1 else 1
    if len(data) < 1 + size:
        return None
    return int.from_bytes(data[1:1 + size], "little") or None


class HeartRate:
    def __init__(self):
        self._lock = threading.RLock()
        self._owner = None
        self._worker = None
        self._cancel = None
        self._phase = "idle"
        self._devices = []
        self._found_at = 0
        self._name = ""
        self._bpm = None
        self._sample_at = 0

    def snapshot(self, owner):
        with self._lock:
            if self._owner != owner:
                return {"state": "busy" if self._worker else "idle"}
            if self._phase == "choose" and time.monotonic() - self._found_at >= 90:
                self._devices.clear()
                self._phase = "idle"
            return {"state": self._phase, "name": self._name,
                    "bpm": self._bpm if time.monotonic() - self._sample_at < 20 else None,
                    "devices": [{"id": i, "name": name} for i, (_, name) in enumerate(self._devices)]}

    def command(self, owner, action, selection):
        with self._lock:
            if self._worker and self._owner != owner:
                raise ValueError("Nabız bağlantısı başka bir MAİ DECK cihazında kullanılıyor.")
            if action == "stop":
                if self._owner == owner:
                    self._phase = "idle"
                    self._devices.clear()
                    self._bpm = None
                    self._name = ""
                    if self._cancel:
                        self._cancel()
            elif action == "scan" and not self._worker:
                self._owner = owner
                self._phase = "scanning"
                self._devices = []
                self._name = ""
                self._bpm = None
                self._start(self._scan)
            elif action == "connect" and not self._worker and self._owner == owner:
                if (self._phase != "choose" or time.monotonic() - self._found_at >= 90
                        or type(selection) is not int or not 0 <= selection < len(self._devices)):
                    raise ValueError("Bluetooth cihazını yeniden ara.")
                device, self._name = self._devices[selection]
                self._devices.clear()
                self._phase = "connecting"
                self._start(self._connect, device)
            elif action not in ("scan", "connect") or not self._worker:
                raise ValueError("Geçersiz nabız komutu.")
            return self.snapshot(owner)

    def _start(self, operation, *args):
        self._worker = threading.Thread(target=self._run, args=(operation, args), daemon=True)
        self._worker.start()

    def _run(self, operation, args):
        async def run():
            loop, task = asyncio.get_running_loop(), asyncio.current_task()
            with self._lock:
                if self._phase == "idle":
                    return
                self._cancel = lambda: loop.call_soon_threadsafe(task.cancel)
            try:
                await operation(*args)
            finally:
                with self._lock:
                    self._cancel = None

        try:
            from winrt.runtime import ApartmentType, init_apartment, uninit_apartment

            init_apartment(ApartmentType.MULTI_THREADED)
            try:
                asyncio.run(run())
            finally:
                uninit_apartment()
        except asyncio.CancelledError:
            pass
        except Exception:
            with self._lock:
                if self._phase != "idle":
                    self._phase = "error"
                    self._bpm = None
        finally:
            with self._lock:
                self._worker = None

    async def _scan(self):
        from bleak import BleakScanner

        found = await BleakScanner.discover(timeout=7, return_adv=True, service_uuids=[SERVICE])
        devices = [(device, adv.local_name or device.name or "Bluetooth nabız sensörü")
                   for device, adv in found.values() if SERVICE in adv.service_uuids]
        devices.sort(key=lambda item: ("heartcast" not in item[1].casefold(), item[1].casefold()))
        with self._lock:
            if self._phase == "scanning":
                self._devices = devices[:12]
                self._found_at = time.monotonic()
                self._phase = "choose" if self._devices else "empty"

    async def _connect(self, device):
        from bleak import BleakClient

        disconnected = asyncio.Event()

        def receive(_, packet):
            with self._lock:
                if self._phase == "connected":
                    self._bpm = decode_bpm(packet)
                    self._sample_at = time.monotonic()

        async with BleakClient(device, disconnected_callback=lambda _: disconnected.set(),
                               services=[SERVICE], timeout=12) as client:
            with self._lock:
                if self._phase != "connecting":
                    return
                self._phase = "connected"
            await client.start_notify(MEASUREMENT, receive)
            await disconnected.wait()
        with self._lock:
            if self._phase == "connected":
                self._phase = "disconnected"
                self._bpm = None
