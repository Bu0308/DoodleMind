"""The DoodleMind game: rules, scores and the JSON API used by the web page in web/.

Rules of the challenge (one run):
  * You start with 3 hearts. Words come one after another, easy ones first.
  * The AI must name your word (its first guess) before the clock runs out.
    The clock starts at 20 s and loses 1 s for every word you have solved, down to 10 s.
  * Points for a word = 10 + 90 x (share of time left), times the streak bonus:
    x1 for the first 3 words in a row, then x1.5, x2, x2.5, up to x3.
  * Time up or skip: you lose a heart and the streak. No hearts left: game over.
  * The leaderboard keeps each player's best run.
The server keeps the clock and the score, so the page cannot cheat.
"""
import base64
import io
import json
import random
import threading
import time
import uuid
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import numpy as np
import torch
from fastapi import APIRouter, Header, HTTPException
from PIL import Image
from pydantic import BaseModel, Field

import vlm
from auth import GUEST, account_from, clean_name, is_taken, read_users
from doodle import DATA, drawing_index, find_drawings, from_canvas, game_guesser, load_drawings, render, split

RESULTS = Path(__file__).parent / "results"
PLAYS = DATA / "plays"
BOARD = DATA / "leaderboard.json"
VI = json.loads((DATA / "vietnamese_names.json").read_text())
EN = {v.lower(): k for k, v in VI.items()}
NOT_FOR_GAME = {"camouflage", "animal migration", "squiggle", "line"}

LIVES = 3
START_SECONDS = 20
MIN_SECONDS = 10
GRACE = 0.75  # seconds of network delay we forgive at the end of a word
LAN_URL = None  # set by app.py --lan: the address friends on the same Wi-Fi open


def levels():
    """Sort words into levels by how often the AI recognised them in the
    experiments (results/per_class.json), so the game is never unwinnable by design."""
    path = RESULTS / "per_class.json"
    scores = json.loads(path.read_text()) if path.exists() else {w: 50 for w in VI}
    deck = {"Easy": [], "Medium": [], "Hard": []}
    for word, acc in scores.items():
        if word in NOT_FOR_GAME:
            continue
        deck["Easy" if acc >= 60 else "Medium" if acc >= 30 else "Hard"].append(word)
    return deck


DECK = levels()


def name(word):
    """English first, Vietnamese in brackets, so children learn the English word."""
    return f"{word} ({VI[word]})" if word in VI else word


def word_out(word):
    return {"en": word, "vi": VI.get(word, "")}


# One model call at a time: the models share one GPU.
MODEL = threading.Lock()
FILES = threading.Lock()


def guesses_out(guesses):
    return [{"en": k, "vi": VI.get(k, ""), "p": round(v, 4)} for k, v in guesses.items()]


MAX_SIDE = 2000  # the page sends 600 x 600; anything far bigger is not a drawing


def decode(data_url):
    """The page sends its canvas as a PNG data URL: dark ink on a see-through background."""
    try:
        raw = base64.b64decode(data_url.split(",", 1)[-1])
        im = Image.open(io.BytesIO(raw))
        if max(im.size) > MAX_SIDE:  # checked before decoding the pixels: no decompression bombs
            raise ValueError("image too large")
        rgba = np.asarray(im.convert("RGBA"))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, "Could not read the drawing.") from e
    return from_canvas(rgba)


def png_url(image):
    buf = io.BytesIO()
    image.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def write_json(path, data):
    """Write to a temporary file, then swap it in: a crash never leaves half a file."""
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1))
    tmp.replace(path)


def read_board():
    try:
        return json.loads(BOARD.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def board_out(board, me=None):
    rows = sorted(board.items(), key=lambda kv: -kv[1])
    owners = {u["name"] for u in read_users().values()}
    top = [{"name": n, "points": p, "me": n == me, "account": n in owners} for n, p in rows[:10]]
    rank = next((i + 1 for i, (n, _) in enumerate(rows) if n == me), None)
    return {"rows": top, "rank": rank, "players": len(rows), "me_points": board.get(me) if me else None}


def save_round(player, level, word, image, guessed, seconds, points, guesses, mode="run"):
    """Every word is saved, so the players' own drawings become a test set (plays.py)."""
    with FILES:
        PLAYS.mkdir(exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")[:-3]
        if image is not None:
            image.save(PLAYS / f"{stamp}_{word.replace(' ', '_')}.png")
        row = {
            "time": stamp,
            "player": player,
            "level": level,
            "word": word,
            "guessed": guessed,
            "seconds": round(seconds, 1),
            "points": points,
            "top5": guesses or {},
            "mode": mode,
        }
        with open(DATA / "plays.jsonl", "a") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


# ------------------------------------------------------------------ runs ----


def multiplier(streak):
    """Streak bonus for the next word: x1, x1.5 after 3 in a row, x2 after 6, … up to x3."""
    return min(3.0, 1 + 0.5 * (streak // 3))


def seconds_for(solved):
    return max(MIN_SECONDS, START_SECONDS - solved)


class Run:
    def __init__(self, player):
        self.id = uuid.uuid4().hex
        self.player = player
        self.score = 0
        self.lives = LIVES
        self.streak = 0
        self.best_streak = 0
        self.solved = 0
        self.index = 0
        self.used = set()
        self.phase = "between"
        self.word = self.level = None
        self.limit = START_SECONDS
        self.start = 0.0
        self.last_image = None
        self.last_guesses = {}
        self.best = None  # (seconds, word, image) of the fastest solved word
        self.created = time.time()
        self.lock = threading.Lock()

    def pick(self):
        n = self.index + 1
        roll = random.random()
        if n <= 3:
            level = "Easy"
        elif n <= 6:
            level = "Easy" if roll < 0.5 else "Medium"
        elif n <= 10:
            level = "Easy" if roll < 0.2 else "Medium"
        else:
            level = "Medium" if roll < 0.7 else "Hard"
        pool = [w for w in DECK[level] if w not in self.used] or [w for w in VI if w not in self.used and w not in NOT_FOR_GAME]
        word = random.choice(pool)
        self.used.add(word)
        self.index, self.word, self.level = n, word, level
        self.limit = seconds_for(self.solved)
        self.start = time.time()
        self.phase = "draw"
        self.last_image, self.last_guesses = None, {}

    def elapsed(self):
        return time.time() - self.start

    def state(self):
        return {
            "id": self.id,
            "player": self.player,
            "score": self.score,
            "lives": self.lives,
            "max_lives": LIVES,
            "streak": self.streak,
            "multiplier": multiplier(self.streak),
            "solved": self.solved,
            "index": self.index,
            "word": word_out(self.word) if self.word else None,
            "seconds": self.limit,
            "left": round(max(0.0, self.limit - self.elapsed()), 2) if self.phase == "draw" else None,
            "phase": self.phase,
        }

    def fail(self, reason):
        """Time up or skip: lose a heart and the streak."""
        save_round(self.player, self.level, self.word, self.last_image, False, min(self.elapsed(), self.limit), 0, self.last_guesses)
        self.lives -= 1
        self.streak = 0
        word = self.word
        self.phase = "over" if self.lives <= 0 else "between"
        out = {"event": "fail", "reason": reason, "word": word_out(word), "state": self.state()}
        if self.phase == "over":
            out["summary"] = self.finish()
        return out

    def finish(self):
        with FILES:
            board = read_board()
            before = board.get(self.player)
            if self.score > 0 and (before is None or self.score > before):
                board[self.player] = self.score
                write_json(BOARD, board)
        return {
            "score": self.score,
            "solved": self.solved,
            "words": self.index,
            "best_streak": self.best_streak,
            "previous_best": before,
            "record": self.score > 0 and (before is None or self.score > before),
            "board": board_out(board, self.player),
        }


RUNS: dict[str, Run] = {}


def get_run(run_id):
    run = RUNS.get(run_id)
    if run is None:
        raise HTTPException(404, "This run has expired. Press Play again.")
    return run


MAX_RUNS = 2000  # far more than a classroom; stops a script from filling the memory


def clean_runs():
    old = time.time() - 3 * 3600
    for k in [k for k, r in RUNS.items() if r.created < old]:
        RUNS.pop(k, None)
    for k in list(RUNS)[: max(0, len(RUNS) - MAX_RUNS + 1)]:  # oldest first
        RUNS.pop(k, None)


# ------------------------------------------------------------------- API ----

api = APIRouter(prefix="/api")


IMAGE = Field(max_length=3_000_000)  # a 600 x 600 drawing is 5-60 KB


class NewRun(BaseModel):
    player: str = Field("", max_length=100)


class Canvas(BaseModel):
    image: str = IMAGE


class FreeGuess(BaseModel):
    image: str = IMAGE
    use_examples: bool = True
    labels: str = Field("", max_length=600)


class Ask(BaseModel):
    image: str = IMAGE
    question: str = Field(max_length=200)


class DrawAsk(BaseModel):
    text: str = Field(max_length=80)
    rank: int = Field(0, ge=0, le=10_000)


class ReplayAsk(BaseModel):
    word: str = Field("", max_length=80)


@api.get("/meta")
def meta():
    return {
        "lives": LIVES,
        "start_seconds": START_SECONDS,
        "min_seconds": MIN_SECONDS,
        "board": board_out(read_board()),
        "words": sorted((word_out(w) for w in VI), key=lambda w: w["en"].lower()),
        "pool": len(drawing_index()[0]),
        "lan_url": LAN_URL,
    }


@api.get("/board")
def board(me: str = ""):
    return board_out(read_board(), me or None)


@api.post("/run")
def new_run(body: NewRun, authorization: str = Header(default="")):
    clean_runs()
    player = account_from(authorization)
    if not player:
        player = clean_name(body.player) or GUEST
        if is_taken(player):
            raise HTTPException(409, "This name belongs to an account. Sign in to play under it, or pick another name.")
    run = Run(player)
    RUNS[run.id] = run
    with run.lock:
        run.pick()
        return {"state": run.state(), "best": read_board().get(player)}


@api.post("/run/{run_id}/guess")
def run_guess(run_id: str, body: Canvas):
    run = get_run(run_id)
    image = decode(body.image)
    if image is None:
        return {"guesses": [], "event": None, "state": run.state()}
    with MODEL:
        guesses = game_guesser().guess(image, k=5)
    with run.lock:
        if run.phase != "draw":
            return {"guesses": guesses_out(guesses), "event": None, "state": run.state()}
        run.last_image, run.last_guesses = image, guesses
        elapsed = run.elapsed()
        if elapsed > run.limit + GRACE:
            return {"guesses": guesses_out(guesses), **run.fail("time")}
        if next(iter(guesses)) == run.word:
            elapsed = min(elapsed, run.limit)
            mult = multiplier(run.streak)
            points = round((10 + 90 * (1 - elapsed / run.limit)) * mult)
            run.score += points
            run.solved += 1
            run.streak += 1
            run.best_streak = max(run.best_streak, run.streak)
            if run.best is None or elapsed < run.best[0]:
                run.best = (elapsed, run.word, image)
            save_round(run.player, run.level, run.word, image, True, elapsed, points, guesses)
            run.phase = "between"
            return {
                "guesses": guesses_out(guesses),
                "event": "solved",
                "points": points,
                "multiplier": mult,
                "seconds": round(elapsed, 1),
                "word": word_out(run.word),
                "state": run.state(),
            }
        return {"guesses": guesses_out(guesses), "event": None, "state": run.state()}


@api.post("/run/{run_id}/next")
def run_next(run_id: str):
    run = get_run(run_id)
    with run.lock:
        if run.phase == "between":
            run.pick()
        return {"state": run.state()}


@api.post("/run/{run_id}/skip")
def run_skip(run_id: str):
    run = get_run(run_id)
    with run.lock:
        if run.phase != "draw":
            return {"event": None, "state": run.state()}
        return run.fail("skip")


@api.post("/run/{run_id}/quit")
def run_quit(run_id: str):
    """The player left mid-run: the run ends and its score still counts."""
    run = RUNS.get(run_id)
    if not run:
        return {"ok": False}
    with run.lock:
        if run.phase == "over":
            return {"ok": False}
        run.phase = "over"
        return {"ok": True, "summary": run.finish()}


@api.post("/run/{run_id}/timeout")
def run_timeout(run_id: str):
    run = get_run(run_id)
    with run.lock:
        if run.phase != "draw":
            return {"event": None, "state": run.state()}
        if run.elapsed() < run.limit - 1.0:
            return {"event": None, "state": run.state()}  # the page's clock ran ahead; keep playing
        return run.fail("time")


@api.get("/run/{run_id}/caption")
def run_caption(run_id: str):
    """BLIP describes the player's fastest drawing of the run (or the last one)."""
    run = get_run(run_id)
    if run.best:
        _, word, image = run.best
    elif run.last_image is not None:
        word, image = run.word, run.last_image
    else:
        return {"word": None, "caption": None}
    with MODEL:
        caption = vlm.captioner().caption([image], prompt="a drawing of")[0]
    return {"word": word_out(word), "caption": f"a drawing of {caption}"}


# -------------------------------------------------------------- free mode ----


@lru_cache(2048)
def label_vector(word):
    """CLIP text vector of a player's own label; cached, since the page asks again after every stroke."""
    return game_guesser().text_vector(word)


def parse_labels(text):
    labels = []
    for part in (text or "").split(","):
        part = part.strip()
        if part:
            labels.append(EN.get(part.lower(), part))
    return list(dict.fromkeys(labels))[:30]


@api.post("/free/guess")
def free_guess(body: FreeGuess):
    image = decode(body.image)
    if image is None:
        return {"guesses": []}
    labels = parse_labels(body.labels)
    g = game_guesser()
    if not labels:
        with MODEL:
            return {"guesses": guesses_out(g.guess(image, k=5, use_examples=body.use_examples))}
    with MODEL:  # open vocabulary: any words the player types become the classes
        text = torch.stack([label_vector(w) for w in labels])
        p = (100 * g.embed([image]) @ text.T).softmax(-1)[0]
        guesses = {labels[i]: float(p[i]) for i in p.argsort(descending=True)[:5]}
    return {"guesses": guesses_out(guesses)}


@api.post("/free/caption")
def free_caption(body: Canvas):
    image = decode(body.image)
    if image is None:
        raise HTTPException(400, "Draw something first.")
    with MODEL:
        cap = vlm.captioner()
        a, b = cap.caption([image], prompt="a drawing of")[0], cap.caption([image])[0]
    return {"caption": f"a drawing of {a}", "plain": f"a picture of {b}"}


@api.post("/free/ask")
def free_ask(body: Ask):
    image = decode(body.image)
    question = body.question.strip()[:200]
    if image is None or not question:
        raise HTTPException(400, "Draw something and type a question.")
    with MODEL:
        answer = vlm.vqa().answer(image, question)
    return {"question": question, "answer": answer}


@api.post("/free/explain")
def free_explain(body: Canvas):
    image = decode(body.image)
    if image is None:
        raise HTTPException(400, "Draw something first.")
    with MODEL:
        word = next(iter(game_guesser().guess(image, k=1)))
        words, maps = vlm.matcher().heatmap(image, f"a drawing of a {word}")
    keep = [m for w, m in zip(words, maps) if w in word.lower().split()] or maps[-1:]
    heat = vlm.overlay(image, sum(keep)).resize((512, 512), Image.BICUBIC)
    return {"word": word_out(word), "image": png_url(heat)}


# --------------------------------------------------------------- AI draws ----


@api.post("/draw")
def ai_draw(body: DrawAsk):
    """CLIP searches the real drawings for the one that best matches the word
    (text-to-image retrieval); the page redraws it stroke by stroke."""
    text = body.text.strip()[:60]
    if not text:
        raise HTTPException(400, "Type the name of an animal or a thing.")
    word = EN.get(text.lower(), text)
    with MODEL:
        found = find_drawings(word, k=5)
    rank = body.rank % len(found)
    hit, drawing, score = found[rank]
    return {
        "text": text,
        "hit": word_out(hit),
        "known": word in VI,
        "strokes": drawing["drawing"],
        "country": drawing.get("countrycode", "?"),
        "score": round(score, 3),
        "rank": rank,
        "pool": len(drawing_index()[0]),
    }


@api.post("/draw/caption")
def ai_draw_caption(body: DrawAsk):
    word = EN.get(body.text.strip().lower(), body.text.strip())
    with MODEL:
        found = find_drawings(word, k=5)
        _, drawing, _ = found[body.rank % len(found)]
        caption = vlm.captioner().caption([render(drawing["drawing"])], prompt="a drawing of")[0]
    return {"caption": f"a drawing of {caption}"}


# ----------------------------------------------------------------- replay ----

TEST = split(load_drawings())[1]


@api.post("/replay")
def replay(body: ReplayAsk):
    """Replay a real test drawing and let CLIP guess after every 5 % of the ink."""
    text = body.word.strip()
    word = text if text in TEST else EN.get(text.lower()) or random.choice(list(TEST))
    drawing = random.choice(TEST[word])["drawing"]
    steps = 20
    images = [render(drawing, fraction=i / steps) for i in range(1, steps + 1)]
    g = game_guesser()
    with MODEL:
        p = g.logits(g.embed(images)).softmax(-1)
    frames, first = [], None
    for i in range(steps):
        top = p[i].topk(5)
        guesses = {g.names[j]: float(v) for v, j in zip(top.values, top.indices)}
        if first is None and g.names[int(top.indices[0])] == word:
            first = (i + 1) / steps
        frames.append({"fraction": (i + 1) / steps, "guesses": guesses_out(guesses)})
    return {"word": word_out(word), "strokes": drawing, "frames": frames, "first_right": first}
