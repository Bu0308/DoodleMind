"""Draw the diagrams used in the report and slides (SVG rendered to PNG with Chrome)."""
import subprocess, html
from pathlib import Path
FIG = Path(__file__).resolve().parents[2] / "figures"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
V, L, X, N = ("#d7ecea", "#0f766e"), ("#fde8d0", "#b45309"), ("#e4def7", "#5b3fb5"), ("#f1f3f5", "#6b7280")
W_ = ("#ffffff", "#6b7280")
INK = "#1f2933"

class S:
    def __init__(s, w, h): s.w, s.h, s.o = w, h, []
    def box(s, x, y, w, h, text, c=N, size=15, bold=False, sub=None, dash=False):
        s.o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{c[0]}" stroke="{c[1]}" stroke-width="1.5" {"stroke-dasharray=\'5 4\'" if dash else ""}/>')
        if text or sub:
            lines = text.split("\n"); subs = sub.split("\n") if sub else []
            total = len(lines) * size * 1.25 + len(subs) * 12.5 * 1.25
            cy = y + h / 2 - total / 2
            for l in lines:
                cy += size * 1.25; s.text(x + w / 2, cy - size * .3, l, size, "middle", bold)
            for l in subs:
                cy += 12.5 * 1.25; s.text(x + w / 2, cy - 4, l, 12.5, "middle", color="#4b5563")
        return s
    def text(s, x, y, t, size=14, anchor="start", bold=False, color=INK, italic=False):
        s.o.append(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" fill="{color}" font-weight="{700 if bold else 400}" font-style="{"italic" if italic else "normal"}">{html.escape(t)}</text>'); return s
    def arrow(s, *pts, color="#374151", dash=False, head=True):
        p = " ".join(f"{a},{b}" for a, b in pts)
        s.o.append(f'<polyline points="{p}" fill="none" stroke="{color}" stroke-width="1.8" {"marker-end=\'url(#a)\'" if head else ""} {"stroke-dasharray=\'5 4\'" if dash else ""}/>'); return s
    def save(s, name):
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="{s.w}" height="{s.h}" font-family="Arial"><defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0L10,5L0,10z" fill="#374151"/></marker></defs>{"".join(s.o)}</svg>'
        f = FIG / f"{name}.html"; f.write_text(f'<meta charset=utf8><body style="margin:0;background:#fff">{svg}')
        subprocess.run([CHROME, "--headless", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=2.5", f"--window-size={s.w},{s.h}", f"--screenshot={FIG/name}.png", f"file://{f}"], capture_output=True, check=True, timeout=90)
        f.unlink(); print(name)

G = ("#dcfce7", "#15803d")

def pipeline():
    s = S(1000, 360)
    s.box(10, 40, 120, 70, "Canvas", N, 16, True, "player draws")
    s.box(160, 40, 150, 70, "Clean-up", N, 15, True, "crop, centre,\nthicken lines")
    s.box(340, 40, 140, 70, "CLIP image\nencoder", V, 15, True)
    s.box(510, 40, 120, 70, "Compare", X, 15, True, "cosine × 100")
    s.box(660, 40, 130, 70, "Top 5 guesses", X, 15, True, "softmax")
    s.box(820, 40, 170, 70, "Game logic", G, 15, True, "right word on top?\npoints = time left")
    for a, b in ((130, 158), (310, 338), (480, 508), (630, 658), (790, 818)): s.arrow((a, 75), (b, 75))
    s.box(340, 160, 140, 60, "345 text vectors", L, 14, True, "5 sketch prompts each")
    s.box(510, 160, 120, 60, "345 prototypes", V, 14, True, "10 drawings each")
    s.box(660, 160, 130, 60, "13,800 drawings", G, 14, True, "search by text")
    s.arrow((410, 160), (410, 140), (560, 140), (560, 112)).arrow((570, 160), (570, 112))
    s.text(10, 200, "computed once at start:", 13, color="#4b5563", italic=True)
    s.box(160, 275, 150, 62, "Finished drawing", N, 15, True)
    for x, t, sub in ((340, "BLIP captioning", "describes it"), (520, "BLIP VQA", "answers questions"), (700, "BLIP ITM + Grad-CAM", "shows where it looks")):
        s.box(x, 275, 160 if x < 700 else 200, 62, t, X, 15, True, sub)
    s.arrow((235, 112), (235, 273)).arrow((310, 306), (338, 306))
    s.arrow((420, 275), (420, 262), (600, 262), (600, 273)).arrow((600, 262), (800, 262), (800, 273))
    s.save("doodle_pipeline")

def zero_shot():
    s = S(1000, 300)
    s.box(10, 30, 150, 70, "345 class names", L, 15, True, '"cat", "bicycle", …')
    s.box(190, 30, 170, 70, "× 5 templates", L, 15, True, '"a doodle of a {}."')
    s.box(390, 30, 150, 70, "CLIP text\nencoder", L, 15, True)
    s.box(570, 30, 170, 70, "Average, normalise", L, 15, True, "W: 345 × 512")
    for a, b in ((160, 188), (360, 388), (540, 568)): s.arrow((a, 65), (b, 65))
    s.box(10, 190, 150, 70, "Drawing", N, 15, True, "224 × 224")
    s.box(390, 190, 150, 70, "CLIP image\nencoder", V, 15, True)
    s.box(570, 190, 170, 70, "Normalise", V, 15, True, "x: 512")
    s.arrow((160, 225), (388, 225)).arrow((540, 225), (568, 225))
    s.box(780, 110, 200, 80, "p = softmax(100 · W x)", X, 16, True, "one score per class")
    s.arrow((740, 65), (880, 65), (880, 108)).arrow((740, 225), (880, 225), (880, 192))
    s.text(500, 288, "No training: the text side builds the classifier, the image side fills it in.", 13.5, "middle", color="#4b5563")
    s.save("zero_shot")

if __name__ == "__main__":
    for f in (pipeline, zero_shot): f()
