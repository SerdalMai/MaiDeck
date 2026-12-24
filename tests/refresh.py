"""A command tapped during the background OBS refresh must still be sent."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import os
import time

WEB = Path(__file__).resolve().parents[1] / "Windows" / "web"


def test_refresh():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROME_PATH"))
        page = browser.new_page(is_mobile=True, has_touch=True)
        errors, actions, held = [], [], []
        hold = [False]
        page.on("pageerror", lambda error: errors.append(str(error)))

        def state(scene):
            return dict(sceneList=["A", "B"], scene=scene, live=False, recording=False,
                        micMuted=False, cameraOn=True)

        def serve(route):
            name = route.request.url.split("/")[-1] or "index.html"
            if name in ("index.html", "deck.css", "deck.js"):
                route.fulfill(path=WEB / name)
            elif name == "obs" and route.request.method == "POST":
                actions.append(route.request.post_data_json["action"])
                route.fulfill(json=state("B" if actions[-1] == "scene:B" else "A"))
            elif name == "obs" and hold[0]:
                held.append(route)
            elif name == "obs":
                route.fulfill(json=state("A"))
            elif name == "session":
                route.fulfill(json=dict(paired=True))
            elif name == "deck":
                route.fulfill(json=dict(profile="broadcast", revision=1, apps=[], slots=[
                    dict(id="files", name="Dosya Gezgini", icon="files", customIcon="") for _ in range(8)]))
            else:
                route.fulfill(status=503, json={"error": "Offline"})

        def wait_for_poll():
            hold[0] = True
            end = time.time() + 8
            while not held and time.time() < end:
                page.wait_for_timeout(50)
            assert held, "Background refresh did not run"

        page.route("**/*", serve)
        page.goto("http://localhost/")
        page.wait_for_selector(".scene-key.selected", timeout=4000)
        scene = page.locator(".scene-key").nth(1)

        # Late successful refresh: buttons stay open, stale state is dropped.
        wait_for_poll()
        assert scene.is_enabled() and page.locator("[data-obs=mic]").first.is_enabled(), "Refresh locked the buttons"
        scene.tap(timeout=1000)
        page.wait_for_selector(".scene-key:nth-child(2).selected", timeout=2000)
        assert actions == ["scene:B"], actions
        hold[0] = False
        held.pop().fulfill(json=state("A"))
        page.wait_for_timeout(300)
        assert "selected" in scene.get_attribute("class"), "Stale refresh overwrote the command"

        # Late failed refresh: the command's result survives.
        wait_for_poll()
        page.locator(".scene-key").nth(1).tap(timeout=1000)
        page.wait_for_timeout(300)
        hold[0] = False
        held.pop().fulfill(status=409, json={"error": "OBS kapalı"})
        page.wait_for_timeout(300)
        assert scene.is_enabled() and page.locator("#obs-notice").is_hidden()
        assert actions == ["scene:B"] * 2, actions

        # The timer keeps working after a superseded refresh.
        wait_for_poll()
        held.pop().fulfill(json=state("A"))
        page.wait_for_selector(".scene-key:nth-child(1).selected", timeout=2000)
        assert not errors, errors
        browser.close()


if __name__ == "__main__":
    test_refresh()
    print("OBS refresh tests passed")
