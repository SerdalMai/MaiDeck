import base64
import json
import os
from pathlib import Path

from desktop_controls import DesktopControlError
from storage import save_json


LIMIT = 4 * 1024 * 1024


class LayoutBackup:
    def __init__(self, deck, filename=None, pins=None):
        self.deck = deck
        self.filename = Path(filename or Path.home() / "Documents" / "MAİ DECK Yedek.json")
        self.pins = Path(pins or Path(os.environ["LOCALAPPDATA"]) / "YASB" / "taskbar_pinned.json")

    def read_pins(self):
        if not self.pins.is_file():
            return None
        return json.loads(self.pins.read_text(encoding="utf-8-sig"))

    def payload(self):
        folder = self.deck.settings.parent / "shortcuts"
        links = {}
        for key, item in self.deck.custom.items():
            path = Path(item["target"])
            if path.parent == folder and path.suffix.casefold() in (".lnk", ".url") and path.is_file():
                with path.open("rb") as file:
                    data = file.read(65537)
                if len(data) <= 65536:
                    links[key] = {"name": path.name, "bytes": base64.b64encode(data).decode("ascii")}
        return {"version": 1, "layouts": self.deck.layouts, "profile": self.deck.profile,
                "custom": self.deck.custom, "links": links, "dock": self.read_pins()}

    def save(self):
        save_json(self.filename, self.payload())

    def restore(self):
        if not self.filename.is_file():
            raise DesktopControlError("Belgeler’de MAİ DECK yedeği bulunamadı.")
        with self.filename.open(encoding="utf-8-sig") as file:
            payload = json.loads(file.read(LIMIT))
        if not isinstance(payload, dict) or payload.get("version") != 1:
            raise ValueError("Geçersiz MAİ DECK yedeği.")
        saved_layouts = payload.get("layouts")
        profile = payload.get("profile")
        custom = payload.get("custom")
        links = payload.get("links")
        pins = payload.get("dock")
        if (profile not in ("broadcast", "gaming") or not isinstance(saved_layouts, dict)
                or not isinstance(custom, dict) or not isinstance(links, dict)):
            raise ValueError("Yedekteki Deck düzeni okunamadı.")

        layouts = {}
        for name in ("broadcast", "gaming"):
            items = saved_layouts.get(name)
            if not isinstance(items, list) or len(items) != len(self.deck.slots):
                raise ValueError("Yedekteki tuş sayısı geçersiz.")
            layouts[name] = [self.deck._load_slot(item) for item in items]

        if pins is not None:
            if not isinstance(pins, dict):
                raise ValueError("Yedekteki dock düzeni geçersiz.")
            apps, order = pins.get("pinned_apps"), pins.get("pinned_order")
            if (not isinstance(apps, dict) or not isinstance(order, list)
                    or any(not isinstance(key, str) or key not in apps for key in order)
                    or any(not isinstance(app, dict) or not isinstance(app.get("title"), str) for app in apps.values())):
                raise ValueError("Yedekteki dock sırası geçersiz.")

        folder = self.deck.settings.parent / "shortcuts"
        restored_apps, restored_links = {}, []
        for key, item in custom.items():
            if not key.startswith("custom-") or not isinstance(item, dict):
                raise ValueError("Yedekteki uygulama kısayolu geçersiz.")
            name, target = item.get("name"), item.get("target")
            if not isinstance(name, str) or not isinstance(target, str):
                raise ValueError("Yedekteki uygulama kısayolu geçersiz.")
            path = Path(target)
            if not path.is_absolute() or path.suffix.casefold() not in (".exe", ".lnk", ".url"):
                raise ValueError("Yedekteki uygulama yolu geçersiz.")
            if key in links:
                link = links[key]
                if not isinstance(link, dict) or link.get("name") != path.name or path.suffix.casefold() not in (".lnk", ".url"):
                    raise ValueError("Yedekteki bağlantı geçersiz.")
                image = base64.b64decode(link.get("bytes", ""), validate=True)
                if not 0 < len(image) <= 65536:
                    raise ValueError("Yedekteki bağlantı boyutu geçersiz.")
                path = folder / path.name
                restored_links.append((path, image))
            restored_apps[key] = {"name": name, "target": str(path), "icon": "app"}

        safeguard = self.payload()
        save_json(self.filename.with_name(self.filename.stem + " - geri dönüş.json"), safeguard)
        for path, image in restored_links:
            path.parent.mkdir(parents=True, exist_ok=True)
            try:
                with path.open("xb") as file:
                    file.write(image)
            except FileExistsError:
                pass

        revision = self.deck.revision + 1
        if pins is not None:
            save_json(self.pins, pins)
        try:
            self.deck._save(layouts, restored_apps, revision, profile)
        except OSError:
            if pins is not None:
                if safeguard["dock"] is None:
                    self.pins.unlink(missing_ok=True)
                else:
                    save_json(self.pins, safeguard["dock"])
            raise

        catalog = {key: item for key, item in self.deck.catalog.items() if key not in self.deck.custom}
        self.deck.catalog = {**catalog, **restored_apps}
        self.deck.custom, self.deck.layouts = restored_apps, layouts
        self.deck.profile, self.deck.revision = profile, revision
