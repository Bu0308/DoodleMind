"""Statistics of the rounds played in the app (data/plays.jsonl and data/plays/*.png).

Our own drawings are a second test set, made in the real game conditions.
Writes results/plays.json.
"""
import json
from collections import defaultdict
from pathlib import Path

import torch
from PIL import Image

from doodle import DATA, game_guesser

RESULTS = Path(__file__).parent / "results"


def main():
    path = DATA / "plays.jsonl"
    if not path.exists():
        print("No rounds yet: play a few rounds in the app first.")
        return
    rounds = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    by_level = defaultdict(list)
    for r in rounds:
        by_level[r["level"]].append(r)
    won = [r for r in rounds if r["guessed"]]
    out = {
        "rounds": len(rounds),
        "players": sorted({r["player"] for r in rounds}),
        "won (%)": round(100 * len(won) / len(rounds), 1),
        "median seconds to a right guess": sorted(r["seconds"] for r in won)[len(won) // 2] if won else None,
        "by level": {
            lvl: {"rounds": len(rs), "won (%)": round(100 * sum(r["guessed"] for r in rs) / len(rs), 1)}
            for lvl, rs in by_level.items()
        },
    }
    # Score the saved final drawings again, with and without the example drawings.
    g = game_guesser()
    files = sorted((DATA / "plays").glob("*.png"))
    if files:
        words = [f.stem.split("_", 1)[1].replace("_", " ") for f in files]
        keep = [i for i, w in enumerate(words) if w in g.names]
        images = [Image.open(files[i]).convert("RGB") for i in keep]
        labels = torch.tensor([g.names.index(words[i]) for i in keep])
        emb = g.embed(images)
        for name, use in (("final drawing, text + examples", True), ("final drawing, text only", False)):
            top = g.logits(emb, use_examples=use).topk(5, dim=1).indices
            out[name] = {
                "top1": round(100 * (top[:, 0] == labels).float().mean().item(), 1),
                "top5": round(100 * (top == labels[:, None]).any(1).float().mean().item(), 1),
                "n": len(keep),
            }
    (RESULTS / "plays.json").write_text(json.dumps(out, indent=2, ensure_ascii=False))
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
