"""Screenshots of the running app for the report and slides (uv run --with playwright python shots.py)."""
import json
import re
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
FIG = ROOT / "figures"
drawings = json.loads((ROOT / "data" / "quickdraw.json").read_text())
VI = json.loads((ROOT / "data" / "vietnamese_names.json").read_text())
EN = {v: k for k, v in VI.items()}


def draw(page, pad, strokes, frac=0.72):
    canvas = page.locator(f"#{pad} canvas").last
    box = canvas.bounding_box()
    size = min(box["width"], box["height"]) * frac
    x0 = box["x"] + (box["width"] - size) / 2
    y0 = box["y"] + (box["height"] - size) / 2
    for xs, ys in strokes:
        pts = [(x0 + x / 255 * size, y0 + y / 255 * size) for x, y in zip(xs, ys)]
        page.mouse.move(*pts[0])
        page.mouse.down()
        for p in pts[1:]:
            page.mouse.move(*p, steps=2)
        page.mouse.up()
        page.wait_for_timeout(80)


def wait_idle(page, ms=2500):
    page.wait_for_timeout(ms)
    page.wait_for_function("!document.querySelector('.progress-text, .eta-bar')", timeout=60000)


with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome")
    page = browser.new_page(viewport={"width": 1360, "height": 900}, device_scale_factor=2, color_scheme="light")
    page.goto("http://127.0.0.1:7860/?__theme=light")
    page.wait_for_timeout(3000)

    import sys
    parts = sys.argv[1:] or ["game", "free", "draw", "replay"]
    # Mode 1: the challenge. Draw a real test drawing of the word the game asks for.
    for attempt in range(8 if "game" in parts else 0):
        page.get_by_role("button", name=re.compile("New round")).click()
        page.wait_for_timeout(1500)
        card = page.locator("#card").inner_text()
        word = re.search(r"Draw:\s*(.+)", card).group(1).strip()
        if word in drawings:
            break
    if "game" in parts:
      page.wait_for_timeout(800)
      draw(page, "game_pad", drawings[word][14]["drawing"])
      wait_idle(page, 4000)
      page.screenshot(path=str(FIG / "app_game.png"), clip={"x": 0, "y": 0, "width": 1360, "height": 880})
      print("game", word)

    # Mode 2: free drawing with a caption and a question.
    if "free" not in parts:
        parts.append("skip")
    page.get_by_role("tab", name=re.compile("Free drawing")).click()
    page.wait_for_timeout(1500)
    draw(page, "free_pad", drawings["cat"][12]["drawing"])
    wait_idle(page)
    page.get_by_role("button", name="Ask BLIP to describe it").click()
    wait_idle(page, 3000)
    page.get_by_role("tab", name="Ask BLIP").click()
    box = page.get_by_label(re.compile("Your question"))
    for q in ("does it have ears?", "what animal is this?"):
        box.fill(q)
        box.press("Enter")
        wait_idle(page, 2500)
    page.screenshot(path=str(FIG / "app_free.png"), full_page=True)
    page.get_by_role("tab", name="Why this guess?").click()
    page.get_by_role("button", name="Show where BLIP looks").click()
    wait_idle(page, 3000)
    page.screenshot(path=str(FIG / "app_explain.png"), full_page=True)
    print("free")

    # Mode 3: the AI draws a word the player types.
    if "draw" in parts:
        page.get_by_role("tab", name=re.compile("draws for you")).click()
        page.wait_for_timeout(1000)
        ask = page.get_by_label("What should the AI draw?")
        ask.fill("a motorcycle")
        ask.press("Enter")
        page.wait_for_timeout(4000)
        wait_idle(page, 4000)
        page.screenshot(path=str(FIG / "app_draw.png"), clip={"x": 0, "y": 0, "width": 1360, "height": 760})
        print("draw")

    # Mode 4: replay.
    page.get_by_role("tab", name=re.compile("Watch the AI")).click()
    page.wait_for_timeout(1000)
    page.get_by_label(re.compile("Pick a class")).fill("cat")
    page.keyboard.press("Enter")
    page.get_by_role("button", name="▶ Play").click()
    page.wait_for_timeout(9000)
    page.screenshot(path=str(FIG / "app_replay.png"), clip={"x": 0, "y": 0, "width": 1360, "height": 640})
    print("replay")
    browser.close()
