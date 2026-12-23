import ctypes
import time
from contextlib import contextmanager
from ctypes import wintypes


user = ctypes.WinDLL("user32", use_last_error=True)
kernel = ctypes.WinDLL("kernel32", use_last_error=True)
shell = ctypes.WinDLL("shell32", use_last_error=True)
LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
DESKTOP_SHOW = 0x8101
TRAY_EVENT = 0x8102
TRAY_NAME = "MAIDECK.Companion."


def native(dll, name, result, *arguments):
    function = getattr(dll, name)
    function.restype = result
    function.argtypes = arguments
    return function


class WindowClass(ctypes.Structure):
    _fields_ = [
        ("style", wintypes.UINT), ("proc", WNDPROC),
        ("classExtra", ctypes.c_int), ("windowExtra", ctypes.c_int),
        ("instance", wintypes.HINSTANCE), ("icon", wintypes.HICON), ("cursor", wintypes.HANDLE),
        ("background", wintypes.HBRUSH), ("menu", wintypes.LPCWSTR), ("name", wintypes.LPCWSTR),
    ]


class NotifyIcon(ctypes.Structure):
    _fields_ = [
        ("size", wintypes.DWORD), ("window", wintypes.HWND), ("identifier", wintypes.UINT),
        ("flags", wintypes.UINT), ("callback", wintypes.UINT), ("icon", wintypes.HICON),
        ("tip", wintypes.WCHAR * 128), ("state", wintypes.DWORD), ("stateMask", wintypes.DWORD),
        ("info", wintypes.WCHAR * 256), ("version", wintypes.UINT), ("title", wintypes.WCHAR * 64),
        ("infoFlags", wintypes.DWORD), ("guid", ctypes.c_byte * 16), ("balloonIcon", wintypes.HICON),
    ]


find_window = native(user, "FindWindowW", wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR)
post_message = native(user, "PostMessageW", wintypes.BOOL, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
close_handle = native(kernel, "CloseHandle", wintypes.BOOL, wintypes.HANDLE)
notify_icon = native(shell, "Shell_NotifyIconW", wintypes.BOOL, wintypes.DWORD, ctypes.POINTER(NotifyIcon))


@contextmanager
def single_instance(port, show):
    name = TRAY_NAME + str(port)
    create = native(kernel, "CreateMutexW", wintypes.HANDLE, ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)
    ctypes.set_last_error(0)
    handle = create(None, False, "Local\\" + name)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    already_running = ctypes.get_last_error() == 183
    try:
        if already_running and show:
            for _ in range(22):
                other = find_window(name, None)
                if other:
                    post_message(other, DESKTOP_SHOW, 0, 0)
                    break
                time.sleep(.09)
        yield None if already_running else name
    finally:
        close_handle(handle)


class Tray:
    def __init__(self, root, name, icon, on_show, on_exit):
        self.root, self.name = root, name
        self.on_show, self.on_exit = on_show, on_exit
        self.window = None
        self.data = None
        self.icon = None
        self.registered = False
        self.show_requested = False
        self.exit_requested = False
        self.proc = WNDPROC(self.dispatch)
        self.instance = native(kernel, "GetModuleHandleW", wintypes.HMODULE, wintypes.LPCWSTR)(None)
        self.taskbar_created = native(user, "RegisterWindowMessageW", wintypes.UINT, wintypes.LPCWSTR)("TaskbarCreated")
        load_image = native(user, "LoadImageW", wintypes.HANDLE, wintypes.HINSTANCE, wintypes.LPCWSTR,
                            wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT)
        register = native(user, "RegisterClassW", wintypes.ATOM, ctypes.POINTER(WindowClass))
        create = native(user, "CreateWindowExW", wintypes.HWND, wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR,
                        wintypes.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                        wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p)
        try:
            self.icon = load_image(None, str(icon), 1, 0, 0, 0x0010 | 0x0040)
            if not self.icon:
                raise ctypes.WinError(ctypes.get_last_error())
            if not register(ctypes.byref(WindowClass(proc=self.proc, instance=self.instance, name=name))):
                raise ctypes.WinError(ctypes.get_last_error())
            self.registered = True
            self.window = create(0x80, name, "MAİ DECK arka plan", 0, 0, 0, 0, 0, None, None, self.instance, None)
            if not self.window:
                raise ctypes.WinError(ctypes.get_last_error())
            self.data = NotifyIcon(size=ctypes.sizeof(NotifyIcon), window=self.window, identifier=1,
                                   flags=0x87, callback=TRAY_EVENT, icon=self.icon, tip="MAİ DECK")
            self.show_icon()
            self.root.after(200, self.handle_requests)
        except OSError:
            self.close()
            raise

    def show_icon(self):
        if self.data and notify_icon(0, ctypes.byref(self.data)):
            self.data.version = 4
            notify_icon(4, ctypes.byref(self.data))

    def handle_requests(self):
        # A native window message can arrive while Tcl is dispatching events.
        # Run Tk calls through a Tcl timer so that they cannot re-enter Tcl.
        if self.exit_requested:
            self.on_exit()
            return
        self.root.after(200, self.handle_requests)
        if self.show_requested:
            self.show_requested = False
            self.on_show()

    def dispatch(self, window, message, wparam, lparam):
        if message == DESKTOP_SHOW:
            self.show_requested = True
            return 0
        if message == self.taskbar_created:
            self.show_icon()
            return 0
        if message == 0x0011:  # WM_QUERYENDSESSION
            return 1
        if message == 0x0010 or (message == 0x0016 and wparam):
            self.exit_requested = True
            return 0
        if message == TRAY_EVENT:
            action = lparam & 0xFFFF
            if action in (0x0202, 0x0203, 0x0400, 0x0401):
                self.show_requested = True
            elif action in (0x007B, 0x0205):
                self.menu(window)
            return 0
        default = native(user, "DefWindowProcW", LRESULT, wintypes.HWND, wintypes.UINT,
                         wintypes.WPARAM, wintypes.LPARAM)
        return default(window, message, wparam, lparam)

    def menu(self, window):
        create = native(user, "CreatePopupMenu", wintypes.HMENU)
        add = native(user, "AppendMenuW", wintypes.BOOL, wintypes.HMENU, wintypes.UINT,
                     ctypes.c_size_t, wintypes.LPCWSTR)
        position = native(user, "GetCursorPos", wintypes.BOOL, ctypes.POINTER(wintypes.POINT))
        foreground = native(user, "SetForegroundWindow", wintypes.BOOL, wintypes.HWND)
        track = native(user, "TrackPopupMenu", wintypes.BOOL, wintypes.HMENU, wintypes.UINT,
                       ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND, ctypes.c_void_p)
        destroy = native(user, "DestroyMenu", wintypes.BOOL, wintypes.HMENU)
        popup = create()
        if not popup:
            return
        try:
            add(popup, 0, 1, "MAİ DECK’i aç")
            add(popup, 0, 2, "MAİ DECK’ten çık")
            point = wintypes.POINT()
            position(ctypes.byref(point))
            foreground(window)
            selected = track(popup, 0x0102, point.x, point.y, 0, window, None)
            post_message(window, 0, 0, 0)
            if selected == 1:
                self.show_requested = True
            elif selected == 2:
                self.exit_requested = True
        finally:
            destroy(popup)

    def close(self):
        if self.data:
            notify_icon(2, ctypes.byref(self.data))
            self.data = None
        if self.window:
            native(user, "DestroyWindow", wintypes.BOOL, wintypes.HWND)(self.window)
            self.window = None
        if self.registered:
            native(user, "UnregisterClassW", wintypes.BOOL, wintypes.LPCWSTR, wintypes.HINSTANCE)(self.name, self.instance)
            self.registered = False
        if self.icon:
            native(user, "DestroyIcon", wintypes.BOOL, wintypes.HICON)(self.icon)
            self.icon = None
