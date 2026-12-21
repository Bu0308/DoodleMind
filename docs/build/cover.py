"""Cover art: real Quick, Draw! doodles on paper cards, rendered with Chrome."""
import json, subprocess, random
from diagrams import FIG, CHROME
D = json.load(open(FIG.parent / "data/quickdraw.json"))
BG = "#7C2D12"
PICK = [("cat", "cat"), ("bicycle", "bicycle"), ("house", "house"), ("fish", "fish"),
        ("snail", "snail"), ("airplane", "airplane"), ("star", "star"), ("tree", "tree"), ("The Eiffel Tower", "Eiffel Tower")]

def doodle(cls, k=0, frac=1.0):
    good = [d for d in D[cls] if d.get("recognized")] or D[cls]
    strokes = sorted(good, key=lambda d: abs(len(d["drawing"]) - 6))[k]["drawing"]
    xs = [x for s in strokes for x in s[0]]; ys = [y for s in strokes for y in s[1]]
    sc = 150 / max(max(xs) - min(xs), max(ys) - min(ys), 1)
    ox = (170 - (max(xs) - min(xs)) * sc) / 2 - min(xs) * sc; oy = (170 - (max(ys) - min(ys)) * sc) / 2 - min(ys) * sc
    n = max(1, round(len(strokes) * frac))
    return "".join('<polyline fill="none" stroke="#1f2933" stroke-width="4.5" stroke-linecap="round" stroke-linejoin="round" points="'
                   + " ".join(f"{x*sc+ox:.1f},{y*sc+oy:.1f}" for x, y in zip(*s[:2])) + '"/>' for s in strokes[:n])

random.seed(4)
W, H = 760, 900
o = []
for i, (cls, label) in enumerate(PICK):
    r, c = divmod(i, 3)
    x, y = 40 + c * 235 + (r % 2) * 20, 40 + r * 285
    rot = random.uniform(-6, 6)
    partial = i == 4
    tag = "?" if partial else label
    o.append(f'<g transform="translate({x},{y}) rotate({rot:.1f} 100 125)">'
             f'<rect x="4" y="6" width="200" height="250" rx="10" fill="#00000040"/>'
             f'<rect width="200" height="250" rx="10" fill="#fffdf7"/>'
             f'<g transform="translate(15,12)">{doodle(cls, frac=.45 if partial else 1)}</g>'
             f'<text x="100" y="228" font-size="{40 if partial else 26}" text-anchor="middle" fill="{"#EA580C" if partial else "#7C2D12"}" '
             f'font-family="Marker Felt, Comic Sans MS" font-weight="700">{tag}</text></g>')
svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}">{"".join(o)}</svg>'
f = FIG / "cover.html"; f.write_text(f'<meta charset=utf8><body style="margin:0;background:{BG}">{svg}')
subprocess.run([CHROME, "--headless", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=2", f"--window-size={W},{H}",
                f"--screenshot={FIG}/cover_doodles.png", f"file://{f}"], capture_output=True, check=True, timeout=90)
f.unlink(); print("cover_doodles")
