"""Score E7: compare the guesses read from the browser with the same drawings
rendered directly (no canvas, no clean-up). Writes results/e2e.json."""
import json
from pathlib import Path

from doodle import game_guesser, load_drawings, render

ROOT = Path(__file__).parent
raw = json.loads((ROOT / "results" / "e2e_raw.json").read_text())
drawings = load_drawings()
g = game_guesser()
direct = [next(iter(g.guess(render(drawings[r["word"]][15]["drawing"]), k=1))) for r in raw]
n = len(raw)
out = {
    "n": n,
    "through the app (canvas + clean-up), top-1": round(100 * sum(r["guess"] == r["word"] for r in raw) / n, 1),
    "rendered directly, top-1": round(100 * sum(d == r["word"] for d, r in zip(direct, raw)) / n, 1),
    "same first guess both ways": round(100 * sum(d == r["guess"] for d, r in zip(direct, raw)) / n, 1),
    "cases": [{"word": r["word"], "app": r["guess"], "direct": d} for r, d in zip(raw, direct)],
}
(ROOT / "results" / "e2e.json").write_text(json.dumps(out, indent=1))
print({k: v for k, v in out.items() if k != "cases"})
