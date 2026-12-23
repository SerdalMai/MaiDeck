import argparse
import os
import queue
import shutil
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

import qrcode

from advertise import Advertisement
from deck import DeckServer, DeckState, PAIR_SECONDS, PORT, lan_addresses
from windows_tray import Tray, single_instance


BG = "#141518"
PANEL = "#1c1f24"
LINE = "#33363d"
TEXT = "#f8f5ec"
DIM = "#a6a8af"
ACCENT = "#ffb15c"
GREEN = "#8fe0b0"
BASE = Path(__file__).resolve().parent
APP_NAME = "MAİ DECK"


def default_settings():
    local = Path(os.environ["LOCALAPPDATA"])
    current = local / APP_NAME / "layout.json"
    previous = local / "Pulse Deck" / "layout.json"
    if not current.exists() and previous.is_file():
        current.parent.mkdir(parents=True, exist_ok=True)
        pending = current.with_name("migration.tmp")
        shutil.copy2(previous, pending)
        pending.replace(current)
    return current


def qr_image(url):
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=4, box_size=1)
    qr.add_data(url)
    qr.make(fit=True)
    matrix = qr.get_matrix()
    scale = max(3, 224 // len(matrix))
    image = tk.PhotoImage(width=len(matrix), height=len(matrix))
    rows = ("{" + " ".join("#121316" if dark else "#ffffff" for dark in row) + "}" for row in matrix)
    image.put(" ".join(rows))
    return image.zoom(scale, scale)


class Companion:
    def __init__(self, root, state, bind, port, apk=None):
        self.root, self.state, self.port = root, state, port
        self.bind = bind
        self.apk = apk
        self.server = None
        self.advertisement = None
        self.refresh_handle = None
        self.expiration_handle = None
        self.network_handle = None
        self.addresses = []
        self.qr = None
        self.link = ""
        self.state.alerts = queue.SimpleQueue()

        root.title(APP_NAME)
        root.iconphoto(True, tk.PhotoImage(file=BASE / "web" / "icon-192.png"))
        root.configure(bg=BG)
        root.geometry("740x510")
        root.minsize(690, 480)
        root.protocol("WM_DELETE_WINDOW", self.hide_window)
        main = tk.Frame(root, bg=BG, padx=27, pady=22)
        main.pack(fill="both", expand=True)
        self.label(main, APP_NAME, 23, TEXT, bold=True).pack(anchor="w")
        self.label(main, "Telefonunu Windows kontrol paneline dönüştür.", 10, DIM).pack(anchor="w", pady=(3, 19))
        body = tk.Frame(main, bg=BG)
        body.pack(fill="both", expand=True)

        card = tk.Frame(body, bg=PANEL, padx=15, pady=14, highlightthickness=1, highlightbackground=LINE)
        card.pack(side="left", fill="y")
        self.label(card, "Telefonu bağla", 13, TEXT, True, PANEL).pack(anchor="w", pady=(0, 11))
        qr_frame = tk.Frame(card, width=225, height=225, bg="#ffffff")
        qr_frame.pack()
        qr_frame.pack_propagate(False)
        self.qr_box = tk.Label(qr_frame, fg=BG, bg="#ffffff", relief="flat", bd=0, font=("Segoe UI", 13, "bold"))
        self.qr_box.pack(fill="both", expand=True)
        self.qr_caption = self.label(card, "", 9, DIM, background=PANEL)
        self.qr_caption.pack(anchor="w", pady=(9, 0))
        self.pin_label = self.label(card, "", 10, ACCENT, bold=True, background=PANEL)
        self.pin_label.pack(anchor="w", pady=(3, 0))

        options = tk.Frame(body, bg=BG)
        options.pack(side="left", fill="both", expand=True, padx=(24, 0))
        self.status = self.label(options, "Bağlantı başlatılıyor", 12, ACCENT, True, wrap=310)
        self.status.pack(anchor="w")
        self.label(options, "Telefon ve PC aynı ağda olsun. Telefonun kamerasıyla QR koduna bak ve açılan bağlantıya dokun.", 10, DIM, wrap=309).pack(anchor="w", pady=(7, 14))
        self.address_var = tk.StringVar()
        self.server_label = self.label(options, "", 10, DIM)
        self.address_selector = tk.OptionMenu(options, self.address_var, "")
        self.address_selector.configure(bg=PANEL, fg=TEXT, activebackground=PANEL,
                                        activeforeground=TEXT, relief="flat")
        self.server_label.pack(anchor="w", pady=(0, 12))
        first = tk.Frame(options, bg=BG)
        first.pack(anchor="w")
        self.button(first, "Yeni QR", self.new_qr, True).pack(side="left", padx=(0, 7))
        self.button(first, "Bağlantıyı kopyala", self.copy_link).pack(side="left")
        self.button(options, "Uygulama ekle", self.add_shortcut).pack(anchor="w", pady=(10, 6))
        if apk and apk.is_file():
            self.button(options, "Android APK indir", self.show_download).pack(anchor="w", pady=(0, 6))
        self.button(options, "Telefonların bağlantısını kes", lambda: self.new_qr(revoke=True)).pack(anchor="w")
        self.refresh_network()

    def label(self, parent, text, size, color, bold=False, background=BG, wrap=0):
        return tk.Label(parent, text=text, fg=color, bg=background, wraplength=wrap, justify="left",
                        anchor="w", font=("Segoe UI", size, "bold" if bold else "normal"))

    def button(self, parent, text, callback, primary=False):
        return tk.Button(parent, text=text, command=callback, font=("Segoe UI", 10, "bold"),
                         fg=BG if primary else TEXT, bg=ACCENT if primary else PANEL,
                         activeforeground=BG if primary else TEXT, activebackground="#ffc887" if primary else LINE,
                         relief="flat", bd=0, padx=13, pady=7, cursor="hand2", takefocus=True)

    def select_address(self, address):
        if address == self.address_var.get() and self.server:
            return
        self.address_var.set(address)
        self.start_server()

    def refresh_network(self):
        self.network_handle = None
        addresses = [self.bind] if self.bind else lan_addresses()
        if addresses != self.addresses:
            self.addresses = addresses
            menu = self.address_selector["menu"]
            menu.delete(0, "end")
            for address in addresses:
                menu.add_command(label=address, command=lambda address=address: self.select_address(address))
            if len(addresses) > 1:
                self.address_selector.pack(anchor="w", before=self.server_label)
            else:
                self.address_selector.pack_forget()
        if addresses and (self.address_var.get() not in addresses or not self.server):
            target = self.address_var.get() if self.address_var.get() in addresses else addresses[0]
            self.select_address(target)
        elif not addresses:
            self.stop_server()
            self.status.configure(text="Windows ağı bekleniyor", fg=ACCENT)
            self.qr_box.configure(image="", text="Ağ bağlantısı bekleniyor")
            self.qr_caption.configure(text="Ev ağı bağlanınca otomatik başlayacak.")
        self.network_handle = self.root.after(20000 if self.server else 5000, self.refresh_network)

    def start_server(self):
        address = self.address_var.get()
        if not address:
            return
        self.stop_server()
        try:
            self.server = DeckServer(address, self.port, self.state, BASE / "web", self.apk)
        except OSError:
            self.link = ""
            self.status.configure(text="Bağlantı başlatılamadı", fg=ACCENT)
            self.qr_box.configure(image="", text="Adres kullanılamıyor")
            self.qr_caption.configure(text="Ağ bağlantını veya portu kontrol et.")
            return
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": .3}, daemon=True).start()
        if not self.bind:
            self.advertisement = Advertisement(address, self.server.server_port)
        self.server_label.configure(text=self.server.url)
        self.link = ""
        self.status.configure(text="Bağlantı hazır", fg=GREEN)
        if self.root.state() != "withdrawn":
            self.new_qr()

    def show_window(self):
        was_hidden = self.root.state() == "withdrawn"
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()
        if was_hidden and self.server:
            self.new_qr()

    def hide_window(self):
        self.clear_timers()
        self.link = ""
        self.root.withdraw()

    def clear_timers(self):
        for handle in (self.refresh_handle, self.expiration_handle):
            if handle:
                self.root.after_cancel(handle)
        self.refresh_handle = self.expiration_handle = None

    def new_qr(self, revoke=False):
        if not self.server:
            self.start_server()
            return
        try:
            with self.state.lock:
                code = self.state.issue_pairing(revoke=revoke)
                pin = self.state.pair_pin
                while not self.state.alerts.empty():
                    self.state.alerts.get_nowait()
        except OSError as exc:
            messagebox.showerror(APP_NAME, str(exc), parent=self.root)
            return
        self.clear_timers()
        self.link = f"{self.server.url}/#pair={code}"
        self.qr = qr_image(self.link)
        self.qr_box.configure(image=self.qr, text="")
        self.qr_caption.configure(text="Tek kullanımlık kod · 5 dakika")
        self.pin_label.configure(text=f"Elle bağlan: {pin[:4]}-{pin[4:]}")
        self.status.configure(text="Telefon bekleniyor", fg=ACCENT)
        self.refresh_handle = self.root.after(450, self.check_connected)
        self.expiration_handle = self.root.after(PAIR_SECONDS * 1000, self.expired)

    def check_connected(self):
        self.refresh_handle = None
        try:
            status = self.state.alerts.get_nowait()
        except queue.Empty:
            self.refresh_handle = self.root.after(450, self.check_connected)
            return
        self.clear_timers()
        self.link = ""
        self.status.configure(text=status, fg=GREEN)
        self.qr_box.configure(image="", text="Telefon bağlandı")
        self.qr_caption.configure(text="Başka telefon için Yeni QR’a bas.")
        self.pin_label.configure(text="")

    def expired(self):
        self.expiration_handle = None
        self.clear_timers()
        self.link = ""
        self.status.configure(text="QR’ın süresi doldu", fg=ACCENT)
        self.qr_box.configure(image="", text="Kodun süresi doldu")
        self.qr_caption.configure(text="Bağlanmak için Yeni QR’a bas.")
        self.pin_label.configure(text="")

    def copy_link(self):
        if not self.link:
            self.new_qr()
        if self.link:
            self.root.clipboard_clear()
            self.root.clipboard_append(self.link)

    def show_download(self):
        if not self.server or not self.server.android_release.snapshot()[0]:
            return
        self.clear_timers()
        self.link = self.server.url + "/android.apk"
        self.qr = qr_image(self.link)
        self.qr_box.configure(image=self.qr, text="")
        self.status.configure(text="Android uygulamasını indir", fg=ACCENT)
        self.qr_caption.configure(text="Kurunca eşleştirme için Yeni QR’a bas.")
        self.pin_label.configure(text="")

    def add_shortcut(self):
        path = filedialog.askopenfilename(parent=self.root, title="Windows uygulaması veya kısayolu seç",
                                         filetypes=[("Uygulama ve kısayol", "*.exe *.lnk *.url")])
        if not path:
            return
        try:
            name = self.state.add_shortcut(path)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Kısayol eklenemedi", str(exc), parent=self.root)
            return
        self.status.configure(text=f"{name} eklendi. Telefonda Düzenle’ye dokun.", fg=GREEN)

    def close(self):
        self.clear_timers()
        if self.network_handle:
            self.root.after_cancel(self.network_handle)
            self.network_handle = None
        self.stop_server()
        self.root.destroy()

    def stop_server(self):
        if self.advertisement:
            self.advertisement.close()
            self.advertisement = None
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bind", choices=["127.0.0.1"])
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--settings", type=Path)
    parser.add_argument("--apk", type=Path)
    parser.add_argument("--background", action="store_true")
    args = parser.parse_args()
    with single_instance(args.port, show=not args.background) as name:
        if name is None:
            return
        root = tk.Tk()
        root.withdraw()
        try:
            settings = args.settings or default_settings()
        except OSError as exc:
            if not args.background:
                messagebox.showerror(APP_NAME, f"Önceki tuş atamaları taşınamadı. {exc}")
            root.destroy()
            return
        apk = args.apk
        if apk is None and getattr(sys, "frozen", False):
            apk = Path(sys.executable).with_name(APP_NAME + ".apk")
        app = Companion(root, DeckState(settings), args.bind, args.port, apk)
        try:
            tray = Tray(root, name, BASE / "web" / "desktop.ico", app.show_window, app.close)
        except OSError as exc:
            if not args.background:
                messagebox.showerror(APP_NAME, f"Arka plan simgesi oluşturulamadı. {exc}", parent=root)
            app.close()
            return
        try:
            if not args.background:
                app.show_window()
            root.mainloop()
        finally:
            tray.close()


if __name__ == "__main__":
    main()
