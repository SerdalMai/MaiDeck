"""Run with python tests/layout.py after installing playwright and Chromium."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import os
import sys

WEB = Path(__file__).resolve().parents[1] / "Windows" / "web"
SIZES = [(393, 852), (852, 393), (393, 852), (760, 320), (720, 332),
         (640, 360), (568, 320), (320, 568), (360, 800), (600, 300),
         (780, 360), (915, 412), (1080, 498), (800, 1280), (1280, 800)]
def test_layout():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROME_PATH"))
        page = browser.new_page(is_mobile=True, has_touch=True)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        for profile in ("broadcast","gaming"):
            names = ["Oyun 🎮", "<b>Mola</b>", "S"*70] + [str(i) for i in range(15)]
            actions = []
            def serve(route):
                name = route.request.url.split("/")[-1] or "index.html"
                if name in ("index.html","deck.css","deck.js"):
                    route.fulfill(path=WEB/name)
                elif name == "obs":
                    if route.request.method == "POST":
                        actions.append(route.request.post_data_json["action"])
                    route.fulfill(json=dict(sceneList=names, scene=actions[-1][6:] if actions else names[0]))
                elif name == "deck":
                    route.fulfill(json=dict(profile=profile, revision=1, apps=[], slots=[
                        dict(id="files",name="Dosya Gezgini",icon="files",customIcon="") for _ in range(8)]))
                else:
                    route.fulfill(status=503, json={"error":"Offline"})
            page.route("**/*",serve)
            page.goto("http://localhost/")
            page.wait_for_selector("#controls",timeout=4000)
            page.wait_for_selector(".scene-key", timeout=3000)
            assert page.locator(".scene-key").all_text_contents() == names
            page.locator(".scene-key").nth(1).tap()
            page.wait_for_selector(".scene-key:nth-child(2).selected",timeout=3000)
            assert actions == ["scene:<b>Mola</b>"]
            names[:] = [names[1], "Yeni sahne"]
            if profile == "gaming":
                page.locator("#obs-refresh").tap()
            page.wait_for_selector(".scene-key:text('Yeni sahne')",timeout=7500)
            assert page.locator(".scene-key").all_text_contents() == names
            session = page.context.new_cdp_session(page)
            for w,h in SIZES:
                page.set_viewport_size(dict(width=w,height=h))
                page.evaluate("window.scrollTo(0,0)")
                page.evaluate("() => new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r())))")
                if w in (393, 720, 852):
                    for y in range(260, 60, -20):
                        session.send("Input.dispatchTouchEvent", dict(type="touchStart" if y==260 else "touchMove", touchPoints=[dict(x=w-6,y=y)]))
                    session.send("Input.dispatchTouchEvent",dict(type="touchEnd",touchPoints=[]))
                    page.wait_for_function("scrollY > 0", timeout=2000)
                    page.evaluate("window.scrollTo(0,0)")
                box=page.locator("#controls").bounding_box()
                size=page.locator(".scene-key").first.bounding_box()
                if "--proof" in sys.argv and w in (393,720,852,1280):
                    page.screenshot(path=f"../{profile}-{w}.png")
                assert box["width"] >= w*.88, (profile,w,h,box)
                assert size["height"] >= 40, (profile,w,h,size)
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"),(profile,w,h)
                assert page.evaluate("""() => {
                  const last = document.querySelector('#controls .surface:last-of-type');
                  window.scrollTo(0,document.documentElement.scrollHeight);
                  return getComputedStyle(document.body).overflowY !== 'hidden' &&
                    last.getBoundingClientRect().bottom <= innerHeight+1;
                }"""),(profile,w,h,"scroll")
            page.unroute("**/*",serve)
            print(profile, len(SIZES), "passed")
        assert not errors, errors
        browser.close()
if __name__ == "__main__":
    test_layout()
