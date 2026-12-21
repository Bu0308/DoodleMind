"""Build the PDF report: fill numbers from results/*.json, number headings and figures, print with Chrome."""
import json
import re
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
OUT = ROOT / "docs" / "Report_523K0033_523K0049_DoodleMind.pdf"


def R(name):
    path = ROOT / "results" / f"{name}.json"
    return json.loads(path.read_text()) if path.exists() else None


def table(cap, head, rows):
    tr = lambda cells, t: "<tr>" + "".join(f"<{t}{' class=num' if i else ''}>{c}</{t}>" for i, c in enumerate(cells)) + "</tr>"
    return f"<table><caption>{cap}</caption>{tr(head, 'th')}{''.join(tr(r, 'td') for r in rows)}</table>"


pct = lambda v: f"{v:.1f}%"
models, early, few, style, blip, speed = (R(n) for n in ("models", "early", "fewshot", "style", "blip", "speed"))
e2e, plays = R("e2e"), R("plays")
per = R("per_class")
zero = R("per_class_zero_shot")
b16 = models["CLIP ViT-B/16"]["ensemble of 5 sketch prompts"]
shots = few["by_shots"]
levels = {"easy": 0, "medium": 0, "hard": 0}
for v in per.values():
    levels["easy" if v >= 60 else "medium" if v >= 30 else "hard"] += 1

prompts = ["{}", "a photo of a {}.", "a drawing of a {}.", "a black and white sketch of a {}.", "a doodle of a {}.", "ensemble of 5 sketch prompts"]
names = {"{}": "bare label", "ensemble of 5 sketch prompts": "average of the 5 sketch templates"}
e1_rows = []
for p in prompts:
    row = [names.get(p, f"“{p.replace('{}', '…')}”")]
    for m in ("CLIP ViT-B/32", "CLIP ViT-B/16", "BLIP ITC (ViT-B/16, 384 px)"):
        v = models[m].get(p)
        row.append(f"{v['top1']:.1f} / {v['top5']:.1f}" if v else "–")
    e1_rows.append(row)

files = []
for f in ("doodle.py", "vlm.py", "app.py", "evaluate.py", "figures.py", "plays.py", "e2e.py", "download.py"):
    path = ROOT / f
    if path.exists():
        doc = re.search(r'"""(.*?)(?:\n|""")', path.read_text(), re.S).group(1).strip()
        files.append([f"<code>{f}</code>", len(path.read_text().splitlines()), doc])

fill = {
    "SPEED_CLIP": f"{speed['CLIP guess (seconds)']:.2f}",
    "SPEED_CLIP2": f"{speed['CLIP guess (seconds)']:.2f}",
    "FILES": "".join(f"<tr><td>{a}</td><td class=num>{b}</td><td>{c}</td></tr>" for a, b, c in files),
    "E1": table("Top-1 / top-5 accuracy (%) on 10,350 test drawings, zero-shot", ["Class name written as", "CLIP ViT-B/32", "CLIP ViT-B/16", "BLIP ITC"], e1_rows),
    "E1_BEST": pct(b16["top1"]),
    "E1_BEST5": pct(b16["top5"]),
    "E1_REC": pct(models["recognized split"]["recognized by Google's model"]),
    "E1_NOTREC": pct(models["recognized split"]["not recognized"]),
    "E2": table(
        f"Top-1 accuracy (%) on {early['n']:,} test drawings (4 per class) when only part of the ink is drawn",
        ["Ink drawn", *[f"{round(100 * float(k))}%" for k in list(early["top1_by_fraction_with_examples"])[1::2]]],
        [["Text + 10 examples (app)", *[f"{v:.1f}" for v in list(early["top1_by_fraction_with_examples"].values())[1::2]]],
         ["Text only (zero-shot)", *[f"{v:.1f}" for v in list(early["top1_by_fraction_zero_shot"].values())[1::2]]]],
    ),
    "E2_EVER": pct(100 * (early["n"] - early["never_right"]) / early["n"]),
    "E2_FINAL": pct(early["top1_by_fraction_with_examples"]["1.0"]),
    "E2_MEDIAN": f"{round(100 * early['median_fraction_needed'])}%",
    "E3": table(
        "Top-1 / top-5 accuracy (%) on 10,350 test drawings with k example drawings per class",
        ["k", "Examples only", "Text + examples"],
        [[k, f"{r['examples only']['top1']:.1f} / {r['examples only']['top5']:.1f}" if "examples only" in r else "–",
          f"{r['text + examples']['top1']:.1f} / {r['text + examples']['top5']:.1f}" if "text + examples" in r else f"{r['text only (zero-shot)']['top1']:.1f} / {r['text only (zero-shot)']['top5']:.1f} (text only)"]
         for k, r in shots.items()],
    ),
    "E3_ALPHA": f"{few['alpha']:g}",
    "E3_ZERO": pct(shots["0"]["text only (zero-shot)"]["top1"]),
    "E3_ZERO5": pct(shots["0"]["text only (zero-shot)"]["top5"]),
    "E3_TEN": pct(shots["10"]["text + examples"]["top1"]),
    "E3_TEN5": pct(shots["10"]["text + examples"]["top5"]),
    "E3_ONE": pct(shots["1"]["text + examples"]["top1"]) + " with text, " + pct(shots["1"]["examples only"]["top1"]) + " without",
    "E3_UP": str(sum(per[w] > zero[w] for w in per)),
    "E3_DOWN": str(sum(per[w] < zero[w] for w in per)),
    "LEVELS": f"{levels['easy']} easy, {levels['medium']} medium and {levels['hard']} hard words",
    "E4": table(
        f"Top-1 / top-5 accuracy (%) on {style['n']:,} test drawings (5 per class), zero-shot",
        ["Rendering", "Top-1", "Top-5"],
        [[k.capitalize(), f"{v['top1']:.1f}", f"{v['top5']:.1f}"] for k, v in style.items() if k != "n"],
    ),
    "E5": table(
        "BLIP on 345 drawings (one per class)",
        ["Test", "Result"],
        [["Caption contains the class name, opening “a picture of”", pct(blip["caption names the object ('a picture of')"])],
         ["Caption contains the class name, opening “a drawing of”", pct(blip["caption names the object ('a drawing of')"])],
         ["VQA answer to “what is this a drawing of?” names the class", pct(blip["VQA answer names the object"])]],
    ),
    "E5_CAP": pct(blip["caption names the object ('a drawing of')"]),
    "E5_VQA": pct(blip["VQA answer names the object"]),
    "E5_WHITE": str(sum("white background" in e["drawing_caption"] for e in blip["examples"])),
    "E5_RERANK": f"CLIP alone gets {pct(blip['rerank']['CLIP top-1'])} right, CLIP followed by BLIP {pct(blip['rerank']['CLIP top-5 then BLIP ITM'])}, although the right word is among the five candidates in {pct(blip['rerank']['right class inside CLIP top-5'])} of the cases",
    "E6": table(
        "Time per request on an Apple M1 (8 GB), average of 20 runs after warm-up",
        ["Request", "Seconds"],
        [[k.replace(" (seconds)", ""), f"{v:.3f}"] for k, v in speed.items() if k != "device"],
    ),
}
fill["E7"] = (
    "<h2>E7: Testing through the real interface</h2>"
    f"<p>The experiments above feed rendered pictures straight into the model. A player instead draws with a mouse on a 600 × 600 canvas, "
    f"and the picture goes through the browser and our clean-up. To test this whole path, <code>e2e.py</code> opens the app in Chrome and "
    f"redraws {e2e['n']} real test drawings (one each from {e2e['n']} random classes) with mouse movements, stroke by stroke, in Mode 2. "
    f"It then reads CLIP's first guess from the page. <code>e2e_score.py</code> compares this with the same drawings rendered directly.</p>"
    + table(f"The same {e2e['n']} drawings through the app and rendered directly (text + 10 examples)", ["Path", "Top-1"],
            [["Drawn on the canvas, through the browser and the clean-up", pct(e2e["through the app (canvas + clean-up), top-1"])],
             ["Rendered directly from the strokes", pct(e2e["rendered directly, top-1"])],
             ["Same first guess on both paths", pct(e2e["same first guess both ways"])]])
    + "<!--E7_TEXT-->"
) if e2e else ""
if e2e:
    c = e2e["cases"]
    lost = [x for x in c if x["direct"] == x["word"] != x["app"]]
    won = [x for x in c if x["app"] == x["word"] != x["direct"]]
    fill["E7_TEXT"] = (
        f"<p>The interface loses some accuracy: {pct(e2e['through the app (canvas + clean-up), top-1'])} against "
        f"{pct(e2e['rendered directly, top-1'])}. In counts, {len(lost)} drawings were right only when rendered directly "
        f"(for example {', '.join(x['word'] + ' → ' + (x['app'] or 'no guess') for x in lost[:3])}) and {len(won)} were right only "
        f"through the app ({', '.join(x['word'] for x in won)}). With {e2e['n']} drawings one drawing is 1.7 points, so the gap is "
        f"a handful of cases and the estimate is rough. More telling is that the two paths agree on the first guess in only "
        f"{pct(e2e['same first guess both ways'])} of the cases, even when both are wrong. Many sketches sit close to two or three "
        f"classes, and a slightly different line width or position is enough to swap the top guess.</p>"
        "<p>We also checked the clean-up alone. A script drew 690 test drawings (two per class) the way the browser does, on a "
        "600-pixel transparent canvas with a round brush, and passed them through <code>from_canvas</code>. This reached 42.3% "
        "against 42.9% for direct rendering, so the clean-up itself costs less than one point; the rest of the gap comes from the "
        "browser (mouse events, the Sketchpad's own drawing) and from chance. Our first run of the test gave only 33.3%, but the "
        "cause was the test, not the app: it read the guess before the last stroke had been processed. The final script waits "
        "until the guess has stayed the same for three seconds. This kind of mistake is exactly what testing the real interface "
        "is meant to catch.</p>"
    )
if plays and plays.get("rounds"):
    fill["E8"] = (
        "<h2>E8: Our own drawings</h2>"
        f"<p>We played {plays['rounds']} rounds of the challenge ourselves. The app saved every final drawing. "
        f"CLIP guessed the word in time in {pct(plays['won (%)'])} of the rounds.</p>"
        + table("Rounds played by our group", ["Level", "Rounds", "Won"],
                [[k, v["rounds"], pct(v["won (%)"])] for k, v in plays["by level"].items()])
    )
    fill["E8_NOTE"] = "; Section 5.9 reports a first, small check with our own drawings"
else:
    fill["E8"] = ""
    fill["E8_NOTE"] = ", which we could not measure on a large scale"

body = "".join((HERE / f).read_text() for f in ("intro.html", "partA.html", "partB.html", "partC_app.html", "partC_exp.html", "conclusion.html"))
for k, v in fill.items():
    body = body.replace(f"<!--{k}-->", str(v))
left = re.findall(r"<!--([A-Z0-9_]+)-->", body)
assert not left, left

c = [0, 0, 0]
toc, figs, tabs = [], [], []
fc = tc = 0
ids = {}


def number(m):
    global fc, tc
    tag = m.group(1)
    if tag in ("h1", "h2", "h3"):
        plain = "plain" in m.group(2)
        text = m.group(3)
        level = int(tag[1]) - 1
        if not plain:
            c[level] += 1
            c[level + 1:] = [0] * (2 - level)
            if level == 0:
                fc = tc = 0
            num = ".".join(map(str, c[: level + 1]))
            label = f"CHAPTER {num}. {text}" if level == 0 else f"{num} {text}"
        else:
            label = text
        if level == 0:
            label = label.upper().replace("VLMS", "VLMs").replace("DOODLEMIND", "DoodleMind")
        if level < 2:
            toc.append((level, label))
        return f"<{tag}>{label}</{tag}>"
    if tag == "caption":
        tc += 1
        t = f"Table {c[0]}.{tc}: {m.group(3)}"
        tabs.append((0, t))
        return f"<caption>{t}</caption>"
    name, w = m.group(2).split()
    fc += 1
    n = f"Figure {c[0]}.{fc}"
    ids[name] = n
    t = f"{n}: {m.group(3)}"
    figs.append((0, t.split(". ")[0]))
    return f'<figure><img src="{ROOT}/figures/{name}.png" style="width:{w}%"><figcaption>{t}</figcaption></figure>'


body = re.sub(r"<(h1|h2|h3|caption|fig)((?: [^>]*)?)>(.*?)</\1>", number, body, flags=re.S)
body = re.sub(r"<ref (\w+)>", lambda m: ids[m.group(1)], body)
body = re.sub(r"(Section|Chapter) (\d)", r"\1&nbsp;\2", body)
strip = lambda t: re.sub("<[^>]+>", "", t)
CSS = """
@page{size:A4;margin:2.5cm 2cm 2.2cm 3cm;@bottom-center{content:counter(page);font:12pt 'Times New Roman'}}
@page cover{margin:2.5cm;@bottom-center{content:''}}
body{font:13pt/1.45 'Times New Roman';color:#111;margin:0}
.cover{page:cover;text-align:center;break-after:page;font-size:14pt;height:24cm;position:relative}
.cover img{width:4cm;margin:1.2cm 0 1cm}.cover .t{font-size:23pt;font-weight:700;line-height:1.3;margin:1.6cm 0 .6cm}
h1{font-size:15pt;text-align:center;break-before:page;margin:0 0 14pt}h2{font-size:14pt;margin:16pt 0 6pt}h3{font-size:13pt;font-style:italic;margin:12pt 0 4pt}
h1,h2,h3{break-after:avoid}p{margin:0 0 8pt;text-align:justify}ul,ol{margin:0 0 8pt;padding-left:20pt}li{margin-bottom:3pt;text-align:justify}
table{border-collapse:collapse;width:99.6%;margin:8pt 0 12pt;font-size:11.5pt;line-height:1.3;break-inside:avoid}caption{font-style:italic;font-size:12pt;margin-bottom:5pt}
th,td{border:1px solid #999;padding:4pt 6pt;text-align:left;vertical-align:top}th{background:#eef2f2}.num{text-align:center}
figure{margin:10pt 0 12pt;text-align:center;break-inside:avoid}figcaption{font-style:italic;font-size:12pt;margin-top:4pt}figure img{display:block;margin:auto}
.eq{text-align:center;margin:6pt 0 10pt}code,pre{font:10.5pt Menlo}pre{background:#f4f6f6;padding:8pt;line-height:1.5}.refs p{font-size:12pt;margin-bottom:6pt;padding-left:24pt;text-indent:-24pt;text-align:left}
.toc div{display:flex;align-items:flex-end;line-height:1.3;margin-bottom:3.5pt}.toc .l1{padding-left:16pt}.toc i{flex:1;border-bottom:1.3px dotted #777;margin:0 5pt 5pt;min-width:20pt}.toc span:first-child{max-width:88%}.toc .l0{font-weight:700}.lists .l0{font-weight:400}
"""
cover = f"""<div class=cover>VIETNAM GENERAL CONFEDERATION OF LABOUR<br><b>TON DUC THANG UNIVERSITY<br>FACULTY OF INFORMATION TECHNOLOGY</b><br><img src="{HERE / 'logo.png'}"><br>
<b>Tran Quoc Bao – 523K0033<br>Le Minh Quan – 523K0049</b><div class=t>Vision-Language Models at Play:<br>DoodleMind, a Drawing Game<br>with CLIP and BLIP</div><b>COMPUTER VISION PROJECT</b><br><br>Instructor: <b>Dr. Pham Van Huy</b>
<div style="position:absolute;bottom:0;width:100%"><b>HO CHI MINH CITY, 2026</b></div></div>"""
abstract = (HERE / "abstract.html").read_text()
for k, v in fill.items():
    abstract = abstract.replace(f"<!--{k}-->", str(v))


def listing(title, items, pages, cls=""):
    return f"<h1>{title}</h1><div class='toc {cls}'>" + "".join(
        f"<div class=l{l}><span>{t}</span><i></i><span>{pages.get(strip(t), '')}</span></div>" for l, t in items) + "</div>"


def build(pages):
    h = (f"<!doctype html><html lang=en><meta charset=utf8><title>DoodleMind</title><style>{CSS}</style>{cover}{abstract}"
         + listing("TABLE OF CONTENTS", toc, pages) + listing("LIST OF FIGURES", figs, pages, "lists")
         + listing("LIST OF TABLES", tabs, pages, "lists").replace("<h1>", "<h1 style='break-before:auto;margin-top:28pt'>") + body)
    f = HERE / "report.html"
    f.write_text(h)
    subprocess.run([CHROME, "--headless", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={OUT}", f"file://{f}"],
                   check=True, capture_output=True, timeout=180)


def find():
    txt = subprocess.run(["pdftotext", "-layout", str(OUT), "-"], capture_output=True, text=True).stdout.split("\f")
    norm = lambda s: re.sub(r"\W+", "", s)
    P = [norm(t) for t in txt]
    start = next(i for i, p in enumerate(P) if norm("CHAPTER 1. INTRODUCTION") in p and "Achildcanrecognise" in p)
    pages = {}
    for items in (toc, figs, tabs):
        at = start
        for _, t in items:
            key = norm(strip(t))
            for i in range(at, len(P)):
                if key in P[i]:
                    pages[strip(t)] = i + 1
                    at = i
                    break
            else:
                print("NOT FOUND", t)
    return pages


build({})
pages = find()
build(pages)
assert find() == pages
print(OUT, max(pages.values()), "pages")
