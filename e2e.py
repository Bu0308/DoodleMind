"""E7: test the whole app through the browser, like a player would.

Real Quick, Draw! test drawings are drawn on the canvas with mouse movements,
stroke by stroke. We then read CLIP's first guess from the page. This tests the
canvas, the clean-up and the model together.

    uv run --with playwright python e2e.py     (the app must be running)
Writes results/e2e_raw.json; e2e_score.py compares it with the same drawings scored directly.
"""
import json
import random
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).parent
URL = "http://127.0.0.1:7860/lab/"
N = int(sys.argv[1]) if len(sys.argv) > 1 else 60
SHOTS = ROOT / "figures"

drawings = json.loads((ROOT / "data" / "quickdraw.json").read_text())
random.seed(7)
words = random.sample(sorted(drawings), N)
cases = [(w, drawings[w][10 + 5]["drawing"]) for w in words]  # a test drawing, not a teaching one


def draw(page, canvas, strokes):
    box = canvas.bounding_box()
    size = min(box["width"], box["height"]) * 0.7
    x0 = box["x"] + (box["width"] - size) / 2
    y0 = box["y"] + (box["height"] - size) / 2
    for xs, ys in strokes:
        pts = [(x0 + x / 255 * size, y0 + y / 255 * size) for x, y in zip(xs, ys)]
        page.mouse.move(*pts[0])
        page.mouse.down()
        for p in pts[1:]:
            page.mouse.move(*p, steps=2)
        page.mouse.up()
        page.wait_for_timeout(60)


def first_guess(text):
    """The label shows its title, then the top class, then each class with its score."""
    lines = text.strip().split("\n")
    return lines[1] if len(lines) > 1 else ""


def top_guess(page, previous):
    """Wait until the label has changed and then stayed the same for 3 seconds,
    so we read the guess for the finished drawing, not for an earlier stroke."""
    label = page.locator("#free_label")
    last, stable = None, 0
    for _ in range(120):
        page.wait_for_timeout(500)
        text = label.inner_text()
        if text == last and text != previous and first_guess(text):
            stable += 1
            if stable >= 6:
                break
        else:
            stable = 0
        last = text
    return label.inner_text()


def clear(page):
    page.locator("#free_pad button[aria-label='Clear canvas']").first.click()
    page.wait_for_timeout(400)


def main():
    out = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")  # the installed Google Chrome
        page = browser.new_page(viewport={"width": 1400, "height": 1000})
        page.goto(URL)
        page.get_by_role("tab", name=re.compile("Free drawing")).click()
        canvas = page.locator("#free_pad canvas").last
        canvas.wait_for()
        page.wait_for_timeout(1500)
        page.locator("#free_pad button[aria-label='Brush']").click()
        previous = ""
        for i, (word, strokes) in enumerate(cases):
            if i:
                clear(page)
            draw(page, canvas, strokes)
            page.wait_for_timeout(1200)
            text = top_guess(page, previous)
            previous = text
            m = re.search(r"\(([^()]+)\)\s*$", first_guess(text))
            guess = m.group(1) if m else first_guess(text)
            out.append({"word": word, "guess": guess, "label_text": text})
            print(i, word, "->", guess, flush=True)
            if i == 0:
                page.screenshot(path=str(SHOTS / "e2e_first.png"))
        browser.close()
    (ROOT / "results" / "e2e_raw.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
