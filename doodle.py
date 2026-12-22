"""Turn pen strokes or a canvas into a clean image, and let CLIP guess what it shows."""
import json
import math
from functools import lru_cache
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageDraw

import vlm

DATA = Path(__file__).parent / "data"
SIZE = 256  # Quick, Draw! strokes live in a 256 x 256 box
PAD = 20
WIDTH = 6  # line width in pixels at 256 x 256; chosen by experiment E4

# Wording the label as a sketch, not a photo, is the cheapest gain we found (E2).
TEMPLATES = [
    "a drawing of a {}.",
    "a black and white sketch of a {}.",
    "a doodle of a {}.",
    "a simple line drawing of a {}.",
    "a child's drawing of a {}.",
]
# CLIP's own percentages are far too sure of themselves: "over 80 %" was right 56 % of the
# time. Dividing the scores by these before the softmax makes the percentages honest. The
# order of the guesses stays the same (E8; one value with example drawings, one without).
CALM, CALM_TEXT_ONLY = 3.3, 1.1
ALPHA = 4.0  # weight of the example drawings next to the text, chosen on validation data in E3


def load_drawings():
    return json.loads((DATA / "quickdraw.json").read_text())


def split(drawings, support=10):
    """The first drawings of each class may teach the model; the rest are for testing."""
    teach = {w: d[:support] for w, d in drawings.items()}
    test = {w: d[support:] for w, d in drawings.items()}
    return teach, test


def render(strokes, fraction=1.0, width=WIDTH, invert=False):
    """Draw strokes as black lines on white. fraction < 1 keeps only the first
    part of the ink, in the order the person drew it."""
    total = sum(len(xs) for xs, _ in strokes)
    budget = max(1, math.ceil(total * fraction))
    scale = (SIZE - 2 * PAD) / 255
    xs_all = [x for xs, _ in strokes for x in xs]
    ys_all = [y for _, ys in strokes for y in ys]
    # centre the full drawing, so a half-finished one stays where it will end up
    dx = (255 - max(xs_all) - min(xs_all)) / 2 * scale
    dy = (255 - max(ys_all) - min(ys_all)) / 2 * scale
    image = Image.new("L", (SIZE, SIZE), 255)
    pen = ImageDraw.Draw(image)
    for xs, ys in strokes:
        if budget <= 0:
            break
        points = [(PAD + dx + x * scale, PAD + dy + y * scale) for x, y in zip(xs, ys)][:budget]
        budget -= len(points)
        if len(points) == 1:
            x, y = points[0]
            pen.ellipse([x - width / 2, y - width / 2, x + width / 2, y + width / 2], fill=0)
        else:
            pen.line(points, fill=0, width=width, joint="curve")
    if invert:
        image = Image.eval(image, lambda v: 255 - v)
    return image.convert("RGB")


def from_canvas(value):
    """Gradio's sketchpad gives an RGBA array with a see-through background.
    Crop to the ink, centre it and scale it like the Quick, Draw! data."""
    if value is None:
        return None
    rgba = value["composite"] if isinstance(value, dict) else value
    if rgba is None:
        return None
    rgba = np.asarray(rgba)
    if rgba.ndim == 2:
        ink = rgba < 128
    elif rgba.shape[-1] == 4:
        ink = (rgba[..., 3] > 32) & (rgba[..., :3].mean(-1) < 160)
    else:
        ink = rgba[..., :3].mean(-1) < 128
    if ink.sum() < 20:
        return None
    rows, cols = np.where(ink)
    top, bottom, left, right = rows.min(), rows.max(), cols.min(), cols.max()
    side = max(bottom - top, right - left) + 1
    box = np.zeros((side, side), bool)
    oy, ox = (side - (bottom - top + 1)) // 2, (side - (right - left + 1)) // 2
    box[oy : oy + bottom - top + 1, ox : ox + right - left + 1] = ink[top : bottom + 1, left : right + 1]
    inner = SIZE - 2 * PAD
    small = Image.fromarray(box.astype(np.uint8) * 255).resize((inner, inner), Image.LANCZOS)
    image = Image.new("L", (SIZE, SIZE), 0)
    image.paste(small, (PAD, PAD))
    # a 4-pixel brush on an 800-pixel canvas becomes a hair-thin line after
    # scaling, so thicken lines that came out thinner than the training data
    from PIL import ImageFilter

    for _ in range(6):
        thin = np.asarray(image) > 64
        if thin.sum() / max(1, _length(thin)) >= WIDTH * 0.7:
            break
        image = image.filter(ImageFilter.MaxFilter(3))
    return Image.eval(image, lambda v: 255 - v).point(lambda v: 0 if v < 160 else 255).convert("RGB")


def _length(mask):
    """Rough line length: count pixels that have an empty neighbour."""
    inner = mask[1:-1, 1:-1]
    edge = inner & ~(mask[:-2, 1:-1] & mask[2:, 1:-1] & mask[1:-1, :-2] & mask[1:-1, 2:])
    return edge.sum() / 2


def calm(logits, use_examples=True):
    """Scores to percentages that match how often the AI is right."""
    return (logits / (CALM if use_examples else CALM_TEXT_ONLY)).softmax(-1)


class Guesser:
    """CLIP as a classifier without training.

    Each class gets a text vector: the average CLIP embedding of the class
    name written in several sketch templates. A drawing is assigned to the
    class whose vector is closest. Optionally, a few example drawings per class
    add a second vector (the "prototype") that lives on the image side.
    """

    def __init__(self, model="openai/clip-vit-base-patch16", templates=TEMPLATES):
        self.clip = vlm.clip(model)
        self.templates = templates
        self.names = []
        self.text = torch.empty(0, 512)
        self.proto = torch.empty(0, 512)
        self.has_proto = torch.empty(0, dtype=torch.bool)

    def text_vector(self, name):
        v = self.clip.encode_texts([t.format(name) for t in self.templates]).mean(0)
        return v / v.norm()

    def add(self, name, examples=None):
        """Add a class, or replace it. examples: CLIP embeddings of drawings."""
        t = self.text_vector(name)
        p = torch.zeros_like(t) if examples is None or len(examples) == 0 else examples.mean(0)
        p = p / p.norm().clamp(min=1e-8)
        if name in self.names:
            i = self.names.index(name)
            self.text[i], self.proto[i], self.has_proto[i] = t, p, bool(p.any())
            return
        self.names.append(name)
        self.text = torch.cat([self.text, t[None]])
        self.proto = torch.cat([self.proto, p[None]])
        self.has_proto = torch.cat([self.has_proto, torch.tensor([bool(p.any())])])

    def add_many(self, names):
        vectors = []
        for start in range(0, len(names), 64):
            chunk = names[start : start + 64]
            texts = [t.format(n) for n in chunk for t in self.templates]
            v = self.clip.encode_texts(texts).view(len(chunk), len(self.templates), -1).mean(1)
            vectors.append(v / v.norm(dim=-1, keepdim=True))
        self.names += list(names)
        self.text = torch.cat([self.text, *vectors])
        self.proto = torch.cat([self.proto, torch.zeros(len(names), self.text.shape[1])])
        self.has_proto = torch.cat([self.has_proto, torch.zeros(len(names), dtype=torch.bool)])

    def set_examples(self, embeddings_by_name):
        for name, e in embeddings_by_name.items():
            i = self.names.index(name)
            p = e.mean(0)
            self.proto[i] = p / p.norm()
            self.has_proto[i] = True

    def embed(self, images, batch=64):
        return torch.cat([self.clip.encode_images(images[i : i + batch]) for i in range(0, len(images), batch)])

    def logits(self, emb, alpha=ALPHA, use_examples=True):
        out = 100 * emb @ self.text.T
        if use_examples and self.has_proto.any():
            out = out + alpha * 100 * (emb @ self.proto.T) * self.has_proto
            # classes without examples get the average example score instead of
            # zero, so classes with examples do not win just for having them
            if not self.has_proto.all():
                fill = (emb @ self.proto[self.has_proto].T).mean(1, keepdim=True)
                out = out + alpha * 100 * fill * ~self.has_proto
        return out

    def guess(self, image, k=5, use_examples=True):
        return self.read(image, k, use_examples)[0]

    def read(self, image, k=5, use_examples=True):
        """The top guesses twice, in the same order: with CLIP's raw percentages, which the
        game's rules use, and with honest ones to show to players."""
        logits = self.logits(self.embed([image]), use_examples=use_examples)[0]
        raw = logits.softmax(-1)
        honest = calm(logits, use_examples)
        top = raw.topk(min(k, len(self.names))).indices.tolist()
        return {self.names[i]: float(raw[i]) for i in top}, {self.names[i]: float(honest[i]) for i in top}


@lru_cache(None)
def game_guesser():
    """The guesser used in the app: 345 Quick, Draw! classes, each with ten
    example drawings."""
    g = Guesser()
    words = [w for w in (DATA / "categories.txt").read_text().split("\n") if w]
    g.add_many(words)
    cache = DATA / "examples.pt"
    if cache.exists():
        examples = torch.load(cache)
    else:
        teach, _ = split(load_drawings())
        emb = g.embed([render(d["drawing"]) for w in words for d in teach[w]])
        emb = emb.view(len(words), -1, emb.shape[-1])
        examples = {w: emb[i] for i, w in enumerate(words)}
        torch.save(examples, cache)
    g.set_examples(examples)
    return g


@lru_cache(None)
def drawing_index():
    """All 13,800 Quick, Draw! drawings in the app (teaching and test part),
    each with its CLIP image embedding, for searching drawings by text."""
    drawings = load_drawings()
    teach, test = split(drawings)
    words = list(drawings)
    g = game_guesser()
    examples = torch.load(DATA / "examples.pt")
    cache = Path(__file__).parent / "results" / "emb_test_clip-vit-base-patch16.pt"
    if cache.exists():
        test_emb = torch.load(cache)
    else:
        test_emb = g.embed([render(d["drawing"]) for w in words for d in test[w]])
        cache.parent.mkdir(exist_ok=True)
        torch.save(test_emb, cache)
    names, items, emb, row = [], [], [], 0
    for w in words:
        names += [w] * (len(teach[w]) + len(test[w]))
        items += teach[w] + test[w]
        emb += [examples[w], test_emb[row : row + len(test[w])]]
        row += len(test[w])
    return names, items, torch.cat(emb)


def find_drawings(word, k=5):
    """Text-to-image retrieval: rank real drawings by CLIP similarity to the word.
    A word that is one of the 345 classes is searched inside its class, so the
    result is the most typical drawing of it; any other word is searched in all."""
    names, items, emb = drawing_index()
    score = emb @ game_guesser().text_vector(word)
    if word in names:
        score = torch.where(torch.tensor([n == word for n in names]), score, torch.tensor(-1.0))
    top = score.topk(k)
    return [(names[i], items[i], float(v)) for v, i in zip(top.values, top.indices)]
