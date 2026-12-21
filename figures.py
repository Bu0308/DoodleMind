"""Draw the result figures from results/*.json. Run after evaluate.py."""
import json
import random
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

import vlm
from doodle import game_guesser, load_drawings, render, split

ROOT = Path(__file__).parent
FIG = ROOT / "figures"
CLIP, CLIP_DARK, BLIP, INK, MUTED, GRID = "#0d9488", "#115e59", "#7c5cd6", "#1f2933", "#6b7280", "#e5e7eb"
RIGHT, WRONG = "#15803d", "#b91c1c"
plt.rcParams.update({"font.family": "Arial", "font.size": 11, "text.color": INK, "axes.labelcolor": MUTED,
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.edgecolor": "#9ca3af"})
VI = json.loads((ROOT / "data" / "vietnamese_names.json").read_text())
TEST = split(load_drawings())[1]


def read(name):
    return json.loads((ROOT / "results" / f"{name}.json").read_text())


def finish(fig, name):
    fig.savefig(FIG / f"{name}.png", dpi=220, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(name)


def clean(ax, grid="y"):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.grid(axis=grid, color=GRID, lw=0.8)
    ax.set_axisbelow(True)


def drawing(ax, image, title="", color=INK, size=10):
    ax.imshow(image)
    ax.set_xticks([]), ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_color("#d1d5db")
    ax.set_title(title, fontsize=size, color=color, pad=4)


def models_chart():
    data = read("models")
    prompts = ["{}", "a photo of a {}.", "a drawing of a {}.", "a black and white sketch of a {}.", "a doodle of a {}.", "ensemble of 5 sketch prompts"]
    labels = ["bare label", "a photo of a …", "a drawing of a …", "a black and white\nsketch of a …", "a doodle of a …", "average of\n5 sketch prompts"]
    series = [("CLIP ViT-B/32", "#5eead4"), ("CLIP ViT-B/16", CLIP), ("BLIP ITC (ViT-B/16, 384 px)", BLIP)]
    fig, ax = plt.subplots(figsize=(10, 3.8))
    w = 0.26
    for j, (name, color) in enumerate(series):
        for i, p in enumerate(prompts):
            v = data[name].get(p, {}).get("top1")
            if v is None:
                continue
            x = i + (j - 1) * w
            ax.bar(x, v, w * 0.92, color=color, label=name.split(" (")[0] if i == 0 else None)
            ax.text(x, v + 0.8, f"{v:.0f}", ha="center", fontsize=8.5, color=INK)
    ax.set_xticks(range(len(prompts)), labels, fontsize=9.5)
    ax.set_ylabel("Top-1 accuracy (%)")
    ax.legend(frameon=False, loc="upper left", ncol=3, fontsize=9.5)
    ax.set_ylim(0, max(data["CLIP ViT-B/16"][p]["top1"] for p in prompts) + 14)
    clean(ax)
    finish(fig, "models_chart")


def early_chart():
    data = read("early")
    f = [float(k) for k in data["top1_by_fraction_with_examples"]]
    a = list(data["top1_by_fraction_with_examples"].values())
    b = list(data["top1_by_fraction_zero_shot"].values())
    fig, (ax, bx) = plt.subplots(1, 2, figsize=(10, 3.6), gridspec_kw={"width_ratios": [1.3, 1]})
    pct = [100 * x for x in f]
    ax.plot(pct, a, "-o", color=CLIP, lw=2.2, ms=5, label="text + 10 examples (app)")
    ax.plot(pct, b, "-o", color="#94a3b8", lw=2, ms=4, label="text only (zero-shot)")
    for x, y in zip(pct, a):
        if x in (20, 50, 100):
            ax.annotate(f"{y:.0f}%", (x, y), textcoords="offset points", xytext=(0, 8), ha="center", fontsize=9, color=CLIP_DARK)
    ax.set_xlabel("Share of the ink drawn so far (%)")
    ax.set_ylabel("Top-1 accuracy (%)")
    ax.set_xticks(range(10, 101, 10))
    ax.legend(frameon=False, loc="lower right", fontsize=9.5)
    clean(ax, "both")
    hist = data["first_right_guess_histogram"]
    xs = [100 * float(k) for k in hist]
    bx.bar(xs, list(hist.values()), 7, color=CLIP)
    bx.bar([112], [data["never_right"]], 7, color="#cbd5e1")
    bx.set_xticks([*range(10, 101, 10), 112], [*map(str, range(10, 101, 10)), "never"], fontsize=8.5)
    bx.set_xlabel("Ink needed for the first right guess (%)")
    bx.set_ylabel("Drawings")
    clean(bx)
    finish(fig, "early_chart")


def fewshot_chart():
    data = read("fewshot")["by_shots"]
    shots = [int(k) for k in data if k != "0"]
    zero = data["0"]["text only (zero-shot)"]["top1"]
    both = [data[str(k)]["text + examples"]["top1"] for k in shots]
    only = [data[str(k)]["examples only"]["top1"] for k in shots]
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    ax.axhline(zero, color="#94a3b8", ls="--", lw=1.6)
    ax.text(shots[-1], zero + 0.6, f"text only (zero-shot): {zero:.1f}%", ha="right", color=MUTED, fontsize=9.5)
    ax.plot(shots, both, "-o", color=CLIP, lw=2.2, label="text + examples")
    ax.plot(shots, only, "-o", color="#f59e0b", lw=2, label="examples only")
    for x, y in zip(shots, both):
        ax.annotate(f"{y:.1f}", (x, y), textcoords="offset points", xytext=(-14, 4) if x == 1 else (0, 8), ha="center", fontsize=9, color=CLIP_DARK)
    ax.set_xticks(shots)
    ax.set_xlabel("Example drawings per class")
    ax.set_ylabel("Top-1 accuracy (%)")
    ax.legend(frameon=False, loc="lower right", bbox_to_anchor=(1, 0.08))
    clean(ax, "both")
    finish(fig, "fewshot_chart")


def filmstrip(words=("bicycle", "cat", "The Eiffel Tower", "snowman"), steps=(0.2, 0.4, 0.6, 0.8, 1.0)):
    g = game_guesser()
    fig, axes = plt.subplots(len(words), len(steps), figsize=(2.1 * len(steps), 2.35 * len(words)))
    for r, word in enumerate(words):
        d = TEST[word][3]["drawing"]
        for c, f in enumerate(steps):
            image = render(d, fraction=f)
            guess, p = next(iter(g.guess(image, k=1).items()))
            ok = guess == word
            drawing(axes[r, c], image, f"{guess} ({100 * p:.0f}%)", RIGHT if ok else WRONG, 9.5)
            if r == 0:
                axes[r, c].set_xlabel(f"{100 * f:.0f}% of the ink", fontsize=10)
                axes[r, c].xaxis.set_label_position("top")
                axes[r, c].xaxis.labelpad = 18
        axes[r, 0].set_ylabel(word, fontsize=11, color=INK)
    fig.tight_layout(h_pad=1.2)
    finish(fig, "filmstrip")


def easy_hard():
    per = json.loads((ROOT / "results" / "per_class.json").read_text())
    ranked = sorted(per.items(), key=lambda kv: -kv[1])
    easy, hard = ranked[:6], ranked[-6:]
    fig, axes = plt.subplots(2, 6, figsize=(12, 4.6))
    for r, group in enumerate((easy, hard)):
        for c, (word, acc) in enumerate(group):
            drawing(axes[r, c], render(TEST[word][0]["drawing"]), f"{word}\n{acc:.0f}% correct", RIGHT if r == 0 else WRONG, 9.5)
    axes[0, 0].set_ylabel("easiest", fontsize=11)
    axes[1, 0].set_ylabel("hardest", fontsize=11)
    fig.tight_layout()
    finish(fig, "easy_hard")


def confusions(n=6):
    data = read("models")["top confusions"]
    g = game_guesser()
    fig, axes = plt.subplots(2, n, figsize=(2 * n, 4.6))
    for c, (true, pred, count) in enumerate(data[:n]):
        drawing(axes[0, c], render(TEST[true][0]["drawing"]), f"drawn: {true}", INK, 9.5)
        drawing(axes[1, c], render(TEST[pred][0]["drawing"]), f"guessed: {pred}\n({count} of 30)", WRONG, 9.5)
    fig.tight_layout()
    finish(fig, "confusions")


def style_strip():
    d = TEST["cat"][2]["drawing"]
    kws = [{"width": 1}, {"width": 3}, {"width": 6}, {"width": 10}, {"width": 16}, {"width": 6, "invert": True}]
    names = ["1 px", "3 px", "6 px", "10 px", "16 px", "inverted"]
    data = read("style")
    keys = ["width 1 px", "width 3 px", "width 6 px", "width 10 px", "width 16 px", "white lines on black, 6 px"]
    fig, axes = plt.subplots(1, 6, figsize=(12, 2.6))
    for ax, kw, n, k in zip(axes, kws, names, keys):
        drawing(ax, render(d, **kw), f"{n}: {data[k]['top1']:.1f}%", INK, 10)
    fig.tight_layout()
    finish(fig, "style_strip")


def blip_examples(words=("cat", "bicycle", "house", "guitar", "airplane", "snail", "pizza", "The Mona Lisa")):
    rows = {e["word"]: e for e in read("blip")["examples"]}
    fig, axes = plt.subplots(2, 4, figsize=(12, 7.2))
    for ax, w in zip(axes.flat, words):
        e = rows[w]
        drawing(ax, render(TEST[w][0]["drawing"]), w, INK, 11)
        ax.set_xlabel(f"“a drawing of {e['drawing_caption']}”\nQ: what is this a drawing of?\nA: {e['vqa']}", fontsize=9, color=INK, wrap=True)
    fig.tight_layout()
    finish(fig, "blip_examples")


def heatmaps(words=("cat", "bicycle", "house", "snail")):
    m = vlm.matcher()
    fig, axes = plt.subplots(1, len(words), figsize=(3 * len(words), 3.3))
    for ax, w in zip(axes, words):
        image = render(TEST[w][1]["drawing"])
        ws, maps = m.heatmap(image, f"a drawing of a {w}")
        heat = sum(mm for x, mm in zip(ws, maps) if x in w.lower().split())
        drawing(ax, vlm.overlay(image, heat), f"word: “{w}”", INK, 11)
    fig.tight_layout()
    finish(fig, "heatmaps_sketch")


if __name__ == "__main__":
    import sys

    random.seed(0)
    for name in sys.argv[1:] or ["models_chart", "early_chart", "fewshot_chart", "filmstrip", "easy_hard", "confusions", "style_strip", "blip_examples", "heatmaps"]:
        globals()[name]()
