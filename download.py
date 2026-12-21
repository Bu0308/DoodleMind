"""Download the models and a small, real sample of the Quick, Draw! dataset.

Quick, Draw! (Google, CC BY 4.0) holds 50 million drawings that people made in
20 seconds, stored as pen strokes in the order they were drawn. Each category
file is large, so we only read its first bytes with an HTTP range request.
"""
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

DATA = Path(__file__).parent / "data"
URL = "https://storage.googleapis.com/quickdraw_dataset/full/simplified/{}.ndjson"
PER_CLASS = 40  # 10 can teach the model (few-shot), 30 are kept for testing
MODELS = [
    "openai/clip-vit-base-patch32",
    "openai/clip-vit-base-patch16",
    "Salesforce/blip-itm-base-coco",
    "Salesforce/blip-image-captioning-base",
    "Salesforce/blip-vqa-base",
]


def first_drawings(word, n=PER_CLASS, size=150_000):
    request = Request(URL.format(quote(word)), headers={"Range": f"bytes=0-{size}"})
    lines = urlopen(request, timeout=60).read().decode().split("\n")[:-1]  # last line is cut
    rows = [json.loads(line) for line in lines]
    if len(rows) < n:
        return first_drawings(word, n, size * 2)
    keep = ("key_id", "countrycode", "recognized", "drawing")
    return [{k: r[k] for k in keep} for r in rows[:n]]


def get_data():
    out = DATA / "quickdraw.json"
    if out.exists():
        return
    words = (DATA / "categories.txt").read_text().split("\n")
    words = [w for w in words if w]
    with ThreadPoolExecutor(16) as pool:
        drawings = dict(zip(words, pool.map(first_drawings, words)))
    out.write_text(json.dumps(drawings))
    print(f"{len(words)} categories, {sum(map(len, drawings.values()))} drawings")


def get_models():
    from huggingface_hub import snapshot_download

    for name in MODELS:
        skip = ["*.h5", "*.msgpack", "*.ot"] + (["*.bin"] if "vqa" in name else [])
        snapshot_download(name, ignore_patterns=skip)


if __name__ == "__main__":
    get_data()
    if os.environ.get("HF_HUB_OFFLINE") != "1":
        get_models()
