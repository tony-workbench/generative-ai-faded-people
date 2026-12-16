"""Opens the wall in a headless browser and checks what a visitor would see.

    python3 tests/check_wall.py --out shots                      the recorded run
    python3 tests/check_wall.py --out shots --camera person.y4m  live, with a video file standing in for the camera

Needs Playwright (pip install playwright) and Chrome. The live check uses a stand-in for the model unless FAL_KEY is
set, in which case it makes a few real model calls.
"""

import argparse
import os
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("--out", required=True)
parser.add_argument("--camera", help="a .y4m or .mjpeg file of a person facing the camera")
parser.add_argument("--chrome", help="path to the Chrome program, if Playwright has no browser of its own")
parser.add_argument("--size", default="1920x548", help="window size; the default has the shape of a long wall")
args = parser.parse_args()
out = Path(args.out)
out.mkdir(parents=True, exist_ok=True)
width, height = map(int, args.size.split("x"))

live = bool(args.camera)
key = os.environ.get("FAL_KEY", "").strip()
real = live and bool(key)
made = server.make_server(0, (key or "stand-in") if live else "", None if real or not live else (lambda picture, key: picture))
threading.Thread(target=made.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{made.server_address[1]}/"

flags = ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"]
if live:
    flags.append(f"--use-file-for-fake-video-capture={Path(args.camera).resolve()}")
problems = []
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=flags, **({"executable_path": args.chrome} if args.chrome else {}))
    page = browser.new_context(viewport={"width": width, "height": height}).new_page()
    # The face detector prints its start-up notes as errors; they begin with "INFO:".
    page.on("console", lambda m: problems.append(m.text) if m.type == "error" and not m.text.startswith("INFO:") else None)
    page.on("pageerror", lambda e: problems.append(str(e)))

    def wait(expression, timeout=30000):
        """Polls from outside the page: its own security policy forbids the eval that wait_for_function needs."""
        for _ in range(0, timeout, 100):
            if page.evaluate(expression):
                return
            page.wait_for_timeout(100)
        raise TimeoutError(expression)

    text = lambda: page.inner_text("#band")
    labels = lambda: [e.inner_text() for e in page.query_selector_all(".slot span") if e.inner_text()]
    if not live:
        page.goto(url + "?pace=120")
        wait("document.querySelectorAll('.slot img[src]').length >= 6")
        assert "Recorded run." in text(), text()
        assert labels()[0] == "0", labels()
        wait("document.querySelector('#right').textContent.startsWith('generation 16 ')")
        page.screenshot(path=out / "recorded-alone.png")
        wait("document.querySelector('#left').textContent.includes('Someone is here')")
        wait("[...document.querySelectorAll('.slot span')].filter(e => e.textContent === 'here').length >= 2")
        page.screenshot(path=out / "recorded-stepping-in.png")
        wait("document.querySelector('#left').textContent.includes('The last person stood here')")
        assert labels()[0] == "0", labels()
        # Slots the new row has not reached yet show nothing at all, not the words that describe a picture.
        empty = page.eval_on_selector_all(".slot img:not([src])", "all => all.map(e => [getComputedStyle(e).display, e.alt])")
        assert empty and all(shown == "none" and not words for shown, words in empty), empty
        page.keyboard.press("s")
        assert "recorded run" in page.inner_text("#s-model")
        assert not page.evaluate("document.documentElement.scrollWidth > innerWidth || document.documentElement.scrollHeight > innerHeight")
    else:
        page.goto(url + "?pause=200")
        wait("document.querySelectorAll('.slot img[src]').length >= 1")
        box = page.eval_on_selector(".slot", "e => e.getBoundingClientRect().width / e.getBoundingClientRect().height")
        assert box < 0.8, box   # one picture alone keeps the shape of a slot and is not stretched across the wall
        page.keyboard.press("s")
        wait("document.querySelector('#s-camera').textContent === 'on'", timeout=60000)
        wait("document.querySelector('#s-person').textContent.startsWith('on the mark')", timeout=30000)
        page.screenshot(path=out / "live-setup.png")
        page.keyboard.press("s")
        wait("document.querySelector('#left').textContent.includes('Someone is here')", timeout=30000)
        wait("[...document.querySelectorAll('.slot span')].filter(e => e.textContent === 'here').length >= (%d)" % (4 if real else 3), timeout=120000)
        page.screenshot(path=out / "live-person-here.png")
    browser.close()
made.shutdown()
made.server_close()
assert not problems, problems
print("wall check passed:", "live with the real model" if real else "live with a stand-in model" if live else "recorded run")
