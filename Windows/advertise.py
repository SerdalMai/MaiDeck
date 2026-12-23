import socket
import threading
from secrets import token_hex

from zeroconf import IPVersion, ServiceInfo, Zeroconf


SERVICE = "_maideck._tcp.local."


class Advertisement:
    def __init__(self, address, port):
        self.stopped = threading.Event()
        self.thread = threading.Thread(target=self.run, args=(address, port), daemon=True)
        self.thread.start()

    def run(self, address, port):
        label = "mai-deck-" + token_hex(5)
        service = ServiceInfo(SERVICE, f"{label}.{SERVICE}", port=port,
                              addresses=[socket.inet_aton(address)], server=f"{label}.local.")
        zc = None
        try:
            zc = Zeroconf(interfaces=[address], ip_version=IPVersion.V4Only)
            if not self.stopped.is_set():
                zc.register_service(service)
                self.stopped.wait()
                zc.unregister_service(service)
        except (OSError, RuntimeError):
            # The HTTP server stays usable if multicast is unavailable.
            pass
        finally:
            if zc is not None:
                zc.close()

    def close(self):
        self.stopped.set()

