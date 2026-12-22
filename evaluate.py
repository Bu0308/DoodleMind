"""Experiments on real Quick, Draw! drawings. Each task writes results/<task>.json.

    python evaluate.py models     E1  which model, which prompt (zero-shot)
    python evaluate.py early      E2  how early can the AI guess?
    python evaluate.py fewshot    E3  learning from a few example drawings
    python evaluate.py style      E4  line width and colours
    python evaluate.py blip       E5  BLIP captions, questions and re-ranking
    python evaluate.py speed      E6  time per guess on this laptop
    python evaluate.py calibration  E8  do the AI's percentages match how often it is right?
"""
import json
import sys
import time
from collections import Counter
from pathlib import Path

import torch

import vlm
from doodle import ALPHA, TEMPLATES, Guesser, load_drawings, render, split

RESULTS = Path(__file__).parent / "results"
RESULTS.mkdir(exist_ok=True)
CLIPS = {"CLIP ViT-B/32": "openai/clip-vit-base-patch32", "CLIP ViT-B/16": "openai/clip-vit-base-patch16"}
PROMPTS = {
    "{}": ["{}"],
    "a photo of a {}.": ["a photo of a {}."],
    "a drawing of a {}.": ["a drawing of a {}."],
    "a black and white sketch of a {}.": ["a black and white sketch of a {}."],
    "a doodle of a {}.": ["a doodle of a {}."],
    "ensemble of 5 sketch prompts": TEMPLATES,
}

drawings = load_drawings()
WORDS = list(drawings)
TEACH, TEST = split(drawings)
LABELS = torch.tensor([i for i, w in enumerate(WORDS) for _ in TEST[w]])


def save(name, data):
    (RESULTS / f"{name}.json").write_text(json.dumps(data, indent=2))
    print(json.dumps(data, indent=2)[:3000])


def accuracy(logits, labels, ks=(1, 5)):
    top = logits.topk(max(ks), dim=1).indices
    hit = top == labels[:, None]
    return {f"top{k}": round(100 * hit[:, :k].any(1).float().mean().item(), 1) for k in ks}


def test_images(**kw):
    return [render(d["drawing"], **kw) for w in WORDS for d in TEST[w]]


def clip_embeddings(model, name, images=None, tag="test"):
    path = RESULTS / f"emb_{tag}_{name.split('/')[-1]}.pt"
    if path.exists():
        return torch.load(path)
    g = Guesser(model)
    emb = g.embed(images if images is not None else test_images())
    torch.save(emb, path)
    return emb


def blip_itc_embeddings(images=None):
    path = RESULTS / "emb_test_blip_itc.pt"
    if path.exists():
        return torch.load(path)
    m = vlm.matcher()
    images = images or test_images()
    emb = torch.cat([m.itc_images(m.image_tokens(images[i : i + 32])) for i in range(0, len(images), 32)])
    torch.save(emb, path)
    return emb


def class_text(encode, templates):
    vectors = []
    for w in WORDS:
        v = encode([t.format(w) for t in templates]).mean(0)
        vectors.append(v / v.norm())
    return torch.stack(vectors)


def task_models():
    images = test_images()
    out, per_class = {}, {}
    for label, model in CLIPS.items():
        g = Guesser(model)
        emb = clip_embeddings(model, model, images)
        out[label] = {}
        for prompt, templates in PROMPTS.items():
            logits = 100 * emb @ class_text(g.clip.encode_texts, templates).T
            out[label][prompt] = accuracy(logits, LABELS)
            if label == "CLIP ViT-B/16" and prompt.startswith("ensemble"):
                hit = (logits.argmax(1) == LABELS).float()
                per_class = {w: round(100 * hit[LABELS == i].mean().item(), 1) for i, w in enumerate(WORDS)}
                rec = torch.tensor([d["recognized"] for w in WORDS for d in TEST[w]])
                out["recognized split"] = {
                    "recognized by Google's model": round(100 * hit[rec].mean().item(), 1),
                    "not recognized": round(100 * hit[~rec].mean().item(), 1),
                    "n_not_recognized": int((~rec).sum()),
                }
                pred = logits.argmax(1)
                pairs = Counter((WORDS[t], WORDS[p]) for t, p in zip(LABELS.tolist(), pred.tolist()) if t != p)
                out["top confusions"] = [[a, b, n] for (a, b), n in pairs.most_common(15)]
    m = vlm.matcher()
    emb = blip_itc_embeddings(images)
    out["BLIP ITC (ViT-B/16, 384 px)"] = {}
    for prompt in ["{}", "a photo of a {}.", "a drawing of a {}.", "ensemble of 5 sketch prompts"]:
        logits = emb @ class_text(m.itc_texts, PROMPTS[prompt]).T
        out["BLIP ITC (ViT-B/16, 384 px)"][prompt] = accuracy(logits, LABELS)
    out["n_test"] = len(LABELS)
    out["n_classes"] = len(WORDS)
    save("models", out)
    (RESULTS / "per_class_zero_shot.json").write_text(json.dumps(per_class, indent=1))


def teach_embeddings():
    """CLIP ViT-B/16 embeddings of the ten teaching drawings per class: [classes, 10, 512]."""
    images = [render(d["drawing"]) for w in WORDS for d in TEACH[w]]
    emb = clip_embeddings(CLIPS["CLIP ViT-B/16"], "b16", images, tag="teach")
    return emb.view(len(WORDS), -1, emb.shape[-1])


def task_early(per_class=4, fractions=(0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0)):
    g = Guesser()
    g.add_many(WORDS)
    teach = teach_embeddings()
    g.set_examples({w: teach[i] for i, w in enumerate(WORDS)})
    subset = [(i, d) for i, w in enumerate(WORDS) for d in TEST[w][:per_class]]
    labels = torch.tensor([i for i, _ in subset])
    curve, zero_shot = {}, {}
    first_right = torch.full((len(subset),), -1.0)
    for f in fractions:
        emb = g.embed([render(d["drawing"], fraction=f) for _, d in subset])
        right = g.logits(emb).argmax(1) == labels
        curve[f] = round(100 * right.float().mean().item(), 1)
        zero_shot[f] = round(100 * (g.logits(emb, use_examples=False).argmax(1) == labels).float().mean().item(), 1)
        first_right[right & (first_right < 0)] = f
    got = first_right[first_right > 0]
    hist = Counter(round(x, 1) for x in got.tolist())
    save(
        "early",
        {
            "n": len(subset),
            "top1_by_fraction_with_examples": curve,
            "top1_by_fraction_zero_shot": zero_shot,
            "first_right_guess_histogram": dict(sorted(hist.items())),
            "never_right": int((first_right < 0).sum()),
            "median_fraction_needed": round(got.median().item(), 2),
        },
    )


def task_fewshot(shots=(0, 1, 2, 5, 10), alphas=(0.25, 0.5, 1.0, 2.0, 4.0)):
    model = CLIPS["CLIP ViT-B/16"]
    g = Guesser(model)
    g.add_many(WORDS)
    test = clip_embeddings(model, model)
    teach = teach_embeddings()
    # choose alpha without touching the test set: 5 teaching drawings build the
    # prototypes, the other 5 act as a validation set
    val_labels = torch.arange(len(WORDS)).repeat_interleave(5)
    g.set_examples({w: teach[i, :5] for i, w in enumerate(WORDS)})
    val = teach[:, 5:].reshape(-1, 512)
    val_scores = {a: accuracy(g.logits(val, alpha=a), val_labels)["top1"] for a in alphas}
    best = max(val_scores, key=val_scores.get)
    out = {"alpha_validation_top1": val_scores, "alpha": best, "by_shots": {}}
    for k in shots:
        row = {}
        if k == 0:
            row["text only (zero-shot)"] = accuracy(g.logits(test, use_examples=False), LABELS)
        else:
            g.set_examples({w: teach[i, :k] for i, w in enumerate(WORDS)})
            row["examples only"] = accuracy(100 * test @ g.proto.T, LABELS)
            logits = g.logits(test, alpha=best)
            row["text + examples"] = accuracy(logits, LABELS)
            if k == max(shots):  # the app's setting: per-class accuracy sets the game levels
                hit = (logits.argmax(1) == LABELS).float()
                per_class = {w: round(100 * hit[LABELS == i].mean().item(), 1) for i, w in enumerate(WORDS)}
                (RESULTS / "per_class.json").write_text(json.dumps(per_class, indent=1))
        out["by_shots"][k] = row
    save("fewshot", out)


def task_style(per_class=5):
    g = Guesser()
    g.add_many(WORDS)
    subset = [(i, d) for i, w in enumerate(WORDS) for d in TEST[w][:per_class]]
    labels = torch.tensor([i for i, _ in subset])
    out = {"n": len(subset)}
    for name, kw in {
        "width 1 px": {"width": 1},
        "width 3 px": {"width": 3},
        "width 6 px": {"width": 6},
        "width 10 px": {"width": 10},
        "width 16 px": {"width": 16},
        "white lines on black, 6 px": {"width": 6, "invert": True},
    }.items():
        emb = g.embed([render(d["drawing"], **kw) for _, d in subset])
        out[name] = accuracy(g.logits(emb, use_examples=False), labels)
    save("style", out)


def task_blip(per_class=1, rerank_classes=2):
    """BLIP on sketches. Captions and questions use one drawing per class."""
    sample = [(w, TEST[w][0]) for w in WORDS[::per_class]]
    images = [render(d["drawing"]) for _, d in sample]
    cap = vlm.captioner()
    caps = {}
    for prompt in ["a picture of", "a drawing of"]:
        caps[prompt] = []
        for i in range(0, len(images), 16):
            caps[prompt] += cap.caption(images[i : i + 16], prompt=prompt)
    q = vlm.vqa()
    answers = [q.answer(im, "what is this a drawing of?") for im in images]

    def mentions(text, word):
        text = f" {text.lower()} "
        word = word.lower()
        forms = {word, word + "s", word + "es", word.split()[-1]}
        return any(f" {f} " in text or f" {f}s " in text for f in forms)

    out = {"n": len(sample)}
    for prompt, texts in caps.items():
        out[f"caption names the object ('{prompt}')"] = round(
            100 * sum(mentions(t, w) for t, (w, _) in zip(texts, sample)) / len(sample), 1
        )
    out["VQA answer names the object"] = round(
        100 * sum(mentions(a, w) for a, (w, _) in zip(answers, sample)) / len(sample), 1
    )
    out["examples"] = [
        {"word": w, "caption": c, "drawing_caption": c2, "vqa": a}
        for (w, _), c, c2, a in zip(sample, caps["a picture of"], caps["a drawing of"], answers)
    ]
    # Two-stage: CLIP proposes 5 classes, BLIP ITM reads the sketch and each
    # class name with cross-attention and picks one.
    g = Guesser()
    g.add_many(WORDS)
    m = vlm.matcher()
    subset = [(i, d) for i, w in enumerate(WORDS) for d in TEST[w][:rerank_classes]]
    labels = torch.tensor([i for i, _ in subset])
    clip_right = blip_right = upper = 0
    for start in range(0, len(subset), 8):
        chunk = subset[start : start + 8]
        ims = [render(d["drawing"]) for _, d in chunk]
        top5 = g.logits(g.embed(ims), use_examples=False).topk(5, dim=1).indices
        tokens = m.image_tokens([render(d["drawing"]) for _, d in chunk])
        for j, (label, _) in enumerate(chunk):
            names = [f"a drawing of a {WORDS[c]}" for c in top5[j]]
            p = m.match_prob(tokens[j : j + 1].expand(5, -1, -1), names)
            clip_right += int(top5[j, 0] == label)
            blip_right += int(top5[j, p.argmax()] == label)
            upper += int(label in top5[j])
    n = len(subset)
    out["rerank"] = {
        "n": n,
        "CLIP top-1": round(100 * clip_right / n, 1),
        "CLIP top-5 then BLIP ITM": round(100 * blip_right / n, 1),
        "right class inside CLIP top-5": round(100 * upper / n, 1),
    }
    save("blip", out)


def task_calibration():
    """Pick the number that makes the percentages honest on one half of the test drawings and
    check it on the other half. (E7 is e2e.py.)"""
    text = class_text(Guesser(CLIPS["CLIP ViT-B/16"]).clip.encode_texts, TEMPLATES)
    emb = clip_embeddings(CLIPS["CLIP ViT-B/16"], CLIPS["CLIP ViT-B/16"])
    proto = torch.nn.functional.normalize(teach_embeddings().mean(1), dim=-1)
    half = torch.arange(len(LABELS)) % 30 < 15
    out = {}
    for name, logits in (("text + examples", 100 * emb @ text.T + ALPHA * 100 * emb @ proto.T), ("text only", 100 * emb @ text.T)):
        loss = {t / 10: torch.nn.functional.cross_entropy(logits[half] / (t / 10), LABELS[half]).item() for t in range(5, 61)}
        best = min(loss, key=loss.get)
        out[name] = {"best divisor": best}
        for label, t in (("raw", 1.0), ("honest", best)):
            p, guess = (logits[~half] / t).softmax(-1).max(1)
            right = guess == LABELS[~half]
            out[name][label] = {
                f"{lo}-{hi} %": {"share": round(100 * s.float().mean().item(), 1), "says": round(100 * p[s].mean().item(), 1), "right": round(100 * right[s].float().mean().item(), 1)}
                for lo, hi in ((0, 25), (25, 50), (50, 80), (80, 101))
                if (s := (p >= lo / 100) & (p < hi / 100)).any()
            }
    save("calibration", out)


def task_speed(repeats=20):
    from doodle import game_guesser

    g = game_guesser()
    image = render(TEST["cat"][0]["drawing"])
    m, cap, q = vlm.matcher(), vlm.captioner(), vlm.vqa()

    def timed(fn):
        fn()
        if vlm.DEVICE == "mps":
            torch.mps.synchronize()
        t = time.perf_counter()
        for _ in range(repeats):
            fn()
        if vlm.DEVICE == "mps":
            torch.mps.synchronize()
        return round((time.perf_counter() - t) / repeats, 3)

    save(
        "speed",
        {
            "device": vlm.DEVICE,
            "CLIP guess (seconds)": timed(lambda: g.guess(image)),
            "BLIP caption": timed(lambda: cap.caption([image])),
            "BLIP answer": timed(lambda: q.answer(image, "does it have legs?")),
            "BLIP heatmap": timed(lambda: m.heatmap(image, "a drawing of a cat")),
        },
    )


if __name__ == "__main__":
    for task in sys.argv[1:]:
        globals()[f"task_{task}"]()
