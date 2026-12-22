"""The DoodleMind game: rules, scores and the JSON API used by the web page in web/.

Rules of the Challenge (one run):
  * You start with 3 hearts. Words come one after another, easy ones first.
  * The AI must name your word before the clock runs out: its first guess for an easy
    word, one of its first two for a medium word, one of its first three for a hard word.
    The clock starts at 20 s and loses 1 s for every word you have solved, down to 10 s.
  * Points for a word = 10 + 90 x (share of time left), times the streak bonus:
    x1 for the first 3 words in a row, then x1.5, x2, x2.5, up to x3.
  * Time up or skip: you lose a heart and the streak. No hearts left: game over.
  * The leaderboard keeps each player's best run.
The server keeps the clock and the score, so a page cannot change them. It cannot tell who
made a drawing, or how.
Daily (the same 10 words for everyone today, first try counts) and Levels (5 words,
pass with 3) use the same judge, without hearts.
"""
import base64
import io
import json
import random
import threading
import time
import uuid
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

import numpy as np
import torch
from fastapi import APIRouter, Depends, Header, HTTPException
from PIL import Image
from pydantic import BaseModel, Field

import vlm
from auth import GUEST, account_from, clean_name, is_taken, key, read_users
from badges import STAGES, badges_of, read_json, record, write_json
from doodle import DATA, calm, drawing_index, find_drawings, from_canvas, game_guesser, load_drawings, render, split

RESULTS = Path(__file__).parent / "results"
PLAYS = DATA / "plays"
BOARD = DATA / "leaderboard.json"
DAILY = DATA / "daily.json"
PROGRESS = DATA / "progress.json"
VI = json.loads((DATA / "vietnamese_names.json").read_text())
EN = {v.lower(): k for k, v in VI.items()}
NOT_FOR_GAME = {"camouflage", "animal migration", "squiggle", "line"}

LIVES = 3
START_SECONDS = 20
MIN_SECONDS = 10
GRACE = 0.75  # seconds of network delay we forgive at the end of a word
DAILY_WORDS, DAILY_SECONDS = 10, 20
STAGE_WORDS, STAGE_PASS = 5, 3
GAME_MIN = 40  # words the AI gets right under 40 % of the time stay out of the scored modes
# A word counts as guessed when it is among the AI's first k guesses with at least p.
ACCEPT = {"Easy": (1, 0.0), "Medium": (2, 0.15), "Hard": (3, 0.15)}
LAN_URL = None  # set by app.py --lan: the address friends on the same Wi-Fi open
KEEP_DAYS = 30  # drawings are deleted after this many days; 0 saves none (app.py --keep-days)


def levels():
    """Sort words into piles by how often the AI recognised them in the experiments
    (results/per_class.json, top-1 % on 30 test drawings). Only words it gets at least
    40 % of the time are played (173 of 345), so a good drawing is rarely missed."""
    path = RESULTS / "per_class.json"
    scores = json.loads(path.read_text()) if path.exists() else {w: 50 for w in VI}
    deck = {"Easy": [], "Medium": [], "Hard": []}
    for word, acc in scores.items():
        if word in NOT_FOR_GAME or acc < GAME_MIN:
            continue
        deck["Easy" if acc >= 60 else "Medium" if acc >= 50 else "Hard"].append(word)
    return deck


DECK = levels()
TIER = {w: t for t, words in DECK.items() for w in words}


def judge(guesses, word, tier):
    """Where the word sits in the AI's guesses (1 = first, None = not in the top 5) and
    whether that counts: harder words may be the 2nd or 3rd guess if the AI is not just guessing."""
    names = list(guesses)
    if word not in names:
        return None, False
    rank = names.index(word) + 1
    k, p_min = ACCEPT.get(tier, (1, 0.0))
    return rank, rank == 1 or (rank <= k and guesses[word] >= p_min)


def name(word):
    """English first, Vietnamese in brackets, so children learn the English word."""
    return f"{word} ({VI[word]})" if word in VI else word


def word_out(word):
    return {"en": word, "vi": VI.get(word, "")}


async def arrived():
    """When the request reached the server. It runs before the request waits for a free worker
    or for the AI, so a busy server never costs a player time."""
    return time.time()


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


SWEPT = None  # the day old drawings were last deleted


def forget_old():
    """Delete drawings and their records once they are older than KEEP_DAYS. Call with FILES held."""
    global SWEPT
    SWEPT = today()
    if not KEEP_DAYS:
        return
    first = (datetime.now() - timedelta(days=KEEP_DAYS)).strftime("%Y%m%d")
    for f in PLAYS.glob("*.png"):
        if f.name[:8].isdigit() and f.name[:8] < first:
            f.unlink(missing_ok=True)
    log = DATA / "plays.jsonl"
    if log.exists():
        lines = log.read_text().splitlines(True)
        # each line starts with {"time": "20261213-…
        keep = [x for x in lines if not (x[10:18].isdigit() and x[10:18] < first)]
        if len(keep) < len(lines):
            tmp = log.with_suffix(".tmp")
            tmp.write_text("".join(keep))
            tmp.replace(log)


def save_round(player, level, word, image, guessed, seconds, points, guesses, mode="challenge", keep=True):
    """Words are saved for KEEP_DAYS, so the players' own drawings become a test set (plays.py).
    keep: False when the player asked not to."""
    if not keep or not KEEP_DAYS:
        return
    with FILES:
        if SWEPT != today():
            forget_old()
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


def today():
    return datetime.now().strftime("%Y-%m-%d")


def row_of(board, player):
    """The name on this board that belongs to the player: "an" and " An " are one person."""
    return next((n for n in board if key(n) == key(player)), None)


def daily_plan(day):
    """Today's ten words, the same for every player: seeded by the date."""
    rnd = random.Random(f"doodlemind-{day}")
    words = []
    for tier in ["Easy"] * 4 + ["Medium"] * 4 + ["Hard"] * 2:
        words.append(rnd.choice(sorted(set(DECK[tier]) - set(words))))
    return words


# Levels come in five worlds of ten. Each world has a name and a mix of word piles that
# moves from its first level to its last: (easy, medium, hard) shares.
WORLDS = [
    ("Warm-up", (1.0, 0.0, 0.0), (0.8, 0.2, 0.0)),
    ("Getting going", (0.6, 0.4, 0.0), (0.3, 0.7, 0.0)),
    ("Steady hand", (0.2, 0.8, 0.0), (0.0, 0.8, 0.2)),
    ("Tricky", (0.0, 0.6, 0.4), (0.0, 0.3, 0.7)),
    ("Master", (0.0, 0.2, 0.8), (0.0, 0.0, 1.0)),
]
PER_WORLD = STAGES // len(WORLDS)


def stage_seconds(stage):
    """22 s at level 1, slowly down to 10 s at the last level."""
    return round(START_SECONDS + 2 - (START_SECONDS + 2 - MIN_SECONDS) * (stage - 1) / (STAGES - 1))


def stage_mix(stage):
    """(easy, medium, hard) shares of the words in this level."""
    w, i = divmod(stage - 1, PER_WORLD)
    _, first, last = WORLDS[w]
    t = i / (PER_WORLD - 1)
    return tuple(a + (b - a) * t for a, b in zip(first, last))


def stage_tier(stage, roll):
    """Which pile a word of this level comes from: easy words first, hard ones at the end."""
    easy, medium, _ = stage_mix(stage)
    return "Easy" if roll < easy else "Medium" if roll < easy + medium else "Hard"


def stage_label(stage):
    easy, medium, hard = stage_mix(stage)
    main = max(("Easy", easy), ("Medium", medium), ("Hard", hard), key=lambda p: p[1])
    if main[1] >= 0.75:
        return f"{main[0]} words"
    order = ["easy", "medium", "hard"]
    two = sorted(sorted(zip(order, (easy, medium, hard)), key=lambda p: -p[1])[:2], key=lambda p: order.index(p[0]))
    return f"{two[0][0].capitalize()} and {two[1][0]}"


def world_of(stage):
    return (stage - 1) // PER_WORLD + 1


def stars_for(solved):
    """Levels: 3 of 5 passes with one star, 4 gives two, all 5 give three."""
    return max(0, solved - STAGE_PASS + 1)


def read_progress():
    return read_json(PROGRESS, {})


def progress_of(player):
    return {int(k): v for k, v in read_progress().get(player, {}).items()}


class Run:
    """One game for one player. mode: "challenge" (3 hearts, endless), "daily" (today's
    10 words, no hearts) or "levels" (5 words of one level, no hearts)."""

    def __init__(self, player, mode="challenge", stage=None, keep=True, ticket=""):
        self.id = uuid.uuid4().hex
        self.player = player
        self.mode = mode
        self.stage = stage
        self.keep = keep  # save the drawings?
        self.ticket = ticket  # daily: made up by the page, so it can come back to this run
        self.day = today()
        self.plan = daily_plan(self.day) if mode == "daily" else None
        self.total = {"daily": DAILY_WORDS, "levels": STAGE_WORDS}.get(mode)
        self.lives = LIVES if mode == "challenge" else None
        self.score = 0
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
        self.pending = 0  # drawings sent in time that the AI has not looked at yet
        self.best = None  # (seconds, word, image) of the fastest solved word
        self.summary = None
        self.history = []  # daily only: the words so far, for a page that comes back
        self.created = time.time()
        self.lock = threading.Lock()

    def pick(self):
        n = self.index + 1
        roll = random.random()
        if self.plan:
            word = self.plan[n - 1]
            level = TIER[word]
        else:
            if self.mode == "levels":
                level = stage_tier(self.stage, roll)
            elif n <= 3:
                level = "Easy"
            elif n <= 6:
                level = "Easy" if roll < 0.5 else "Medium"
            elif n <= 10:
                level = "Easy" if roll < 0.2 else "Medium"
            else:
                level = "Medium" if roll < 0.7 else "Hard"
            pool = [w for w in DECK[level] if w not in self.used] or [w for w in TIER if w not in self.used]
            word = random.choice(pool)
        self.used.add(word)
        self.index, self.word, self.level = n, word, level
        self.limit = {"daily": DAILY_SECONDS, "levels": stage_seconds(self.stage or 1)}.get(self.mode) or seconds_for(self.solved)
        self.start = time.time()
        self.phase = "draw"
        self.last_image, self.last_guesses = None, {}
        self.pending = 0

    def elapsed(self):
        return time.time() - self.start

    def answered(self, index, in_time):
        """The AI is done with a drawing of word number `index`."""
        if in_time and self.index == index:
            self.pending -= 1

    def last_word(self):
        return self.total is not None and self.index >= self.total

    def state(self):
        return {
            "id": self.id,
            "player": self.player,
            "mode": self.mode,
            "stage": self.stage,
            "total": self.total,
            "score": self.score,
            "lives": self.lives,
            "max_lives": LIVES if self.lives is not None else None,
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
        """Time up or skip: the streak ends; in the Challenge a heart goes too."""
        save_round(self.player, self.level, self.word, self.last_image, False, min(self.elapsed(), self.limit), 0, self.last_guesses, self.mode, self.keep)
        if self.lives is not None:
            self.lives -= 1
        self.streak = 0
        word = self.word
        done = (self.lives is not None and self.lives <= 0) or self.last_word()
        self.phase = "over" if done else "between"
        self.remember(self.last_image, ok=False, skipped=reason == "skip")
        out = {"event": "fail", "reason": reason, "word": word_out(word), "state": self.state()}
        if done:
            out["summary"] = self.finish()
        return out

    def solve(self, image, guesses, rank, at):
        """at: when the drawing reached the server; the AI's own thinking time is free."""
        elapsed = min(max(0.0, at - self.start), self.limit)
        mult = multiplier(self.streak)
        points = round((10 + 90 * (1 - elapsed / self.limit)) * mult)
        self.score += points
        self.solved += 1
        self.streak += 1
        self.best_streak = max(self.best_streak, self.streak)
        if self.best is None or elapsed < self.best[0]:
            self.best = (elapsed, self.word, image)
        save_round(self.player, self.level, self.word, image, True, elapsed, points, guesses, self.mode, self.keep)
        self.phase = "over" if self.last_word() else "between"
        self.remember(image, ok=True, seconds=round(elapsed, 1), points=points)
        out = {"event": "solved", "points": points, "multiplier": mult, "seconds": round(elapsed, 1),
               "rank": rank, "word": word_out(self.word), "state": self.state()}
        if self.phase == "over":
            out["summary"] = self.finish()
        return out

    def remember(self, image, **result):
        """Daily: note the word that just ended and put the score so far on today's board, so
        neither a reload nor a restart gives a second first try."""
        if self.mode != "daily":
            return
        self.history.append({"word": word_out(self.word), "img": png_url(image) if image is not None else None, **result})
        with FILES:
            self.save_daily()

    def save_daily(self):
        """Call with FILES held. Returns the day's board."""
        boards = read_json(DAILY, {})
        day = boards.setdefault(self.day, {})
        if self.player != GUEST:
            day[self.player] = self.score
            write_json(DAILY, {d: b for d, b in boards.items() if d >= self.day[:4]})  # keep this year
        return day

    def come_back(self):
        """The page was closed or reloaded. The clock ran on, so the word may be over."""
        if self.phase == "draw" and not self.pending and self.elapsed() > self.limit + GRACE:
            self.fail("time")
        if self.phase == "between":
            self.pick()
        return {"state": self.state(), "best": None, "history": self.history, "summary": self.summary}

    def finish(self):
        """Record the game once: leaderboard, daily board or level stars, then badges."""
        if self.summary:
            return self.summary
        self.phase = "over"
        out = {"mode": self.mode, "score": self.score, "solved": self.solved, "words": self.index,
               "best_streak": self.best_streak}
        stars = 0
        with FILES:
            if self.mode == "challenge":
                board = read_board()
                before = board.get(self.player)
                beat = self.score > 0 and (before is None or self.score > before)
                if beat:
                    board[self.player] = self.score
                    write_json(BOARD, board)
                out |= {"previous_best": before, "record": beat, "board": board_out(board, self.player)}
            elif self.mode == "daily":
                day = self.save_daily()
                out |= {"day": self.day, "counted": self.player != GUEST, "board": board_out(day, self.player)}
            else:
                stars = stars_for(self.solved)
                out |= {"stage": self.stage, "stages": STAGES, "stars": stars, "best_stars": self.save_stars(stars),
                        "passed": stars >= 1, "need": STAGE_PASS, "next": self.stage + 1 if stars and self.stage < STAGES else None,
                        "guest": self.player == GUEST}
        out["badges"] = self.record(stars)
        self.summary = out
        return out

    def save_stars(self, stars):
        """Keep the player's best stars on this level; return them. Call with FILES held."""
        everyone = read_progress()
        mine = everyone.setdefault(self.player, {})
        before = mine.get(str(self.stage), 0)
        if stars > before and self.player != GUEST:
            mine[str(self.stage)] = stars
            write_json(PROGRESS, everyone)
        return max(stars, before)

    def record(self, stars):
        return record(self.player, solved=self.solved, best_streak=self.best_streak, score=self.score,
                      fastest=self.best[0] if self.best else None, mode=self.mode,
                      day=self.day if self.mode == "daily" else None, stage=self.stage, stars=stars)

    def claim(self, player):
        """A guest passed a level and now gives a name: the stars and badges become that player's."""
        self.player = player
        stars = self.summary["stars"]
        with FILES:
            best = self.save_stars(stars)
        self.summary = {**self.summary, "guest": False, "best_stars": best, "badges": self.record(stars)}
        return self.summary


RUNS: dict[str, Run] = {}
DAILY_START = threading.Lock()  # one name starts today's words once


def daily_open(run):
    """Today's words, started and not finished."""
    return run.mode == "daily" and run.day == today() and run.phase != "over"


def started_by(player):
    """Every unfinished daily run under this name."""
    return [r for r in list(RUNS.values()) if daily_open(r) and key(r.player) == key(player)]


def daily_run(player, ticket, signed_in):
    """The unfinished run this player may go on with: the page has its ticket, an account needs none."""
    return next((r for r in started_by(player) if signed_in or (ticket and r.ticket == ticket)), None)


def get_run(run_id):
    run = RUNS.get(run_id)
    if run is None:
        raise HTTPException(404, "This run has expired. Press Play again.")
    return run


MAX_RUNS = 2000  # far more than a classroom; stops a script from filling the memory


def clean_runs():
    old = time.time() - 3 * 3600
    gone = [k for k, r in list(RUNS.items()) if r.created < old and not daily_open(r)]  # today's words wait until midnight
    left = [k for k in list(RUNS) if k not in set(gone)]
    for k in gone + left[: max(0, len(left) - MAX_RUNS + 1)]:  # oldest first
        run = RUNS.pop(k, None)
        if run and run.mode == "daily":
            with run.lock:
                run.finish()  # never finished: it still counts for the day and the badges


# ------------------------------------------------------------------- API ----

api = APIRouter(prefix="/api")


IMAGE = Field(max_length=3_000_000)  # a 600 x 600 drawing is 5-60 KB


class NewRun(BaseModel):
    player: str = Field("", max_length=100)
    mode: str = Field("challenge", pattern="^(challenge|daily|levels)$")
    stage: int = Field(1, ge=1, le=STAGES)
    ticket: str = Field("", max_length=64)  # daily: the same one again goes on with the unfinished run
    keep: bool = True  # False: do not save the drawings


class Claim(BaseModel):
    player: str = Field(max_length=100)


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
        "keep_days": KEEP_DAYS,
    }


@api.get("/board")
def board(me: str = ""):
    return board_out(read_board(), me or None)


@api.post("/run")
def new_run(body: NewRun, authorization: str = Header(default="")):
    clean_runs()
    account = account_from(authorization)
    player = account or clean_name(body.player) or GUEST
    if not account and is_taken(player):
        raise HTTPException(409, "This name belongs to an account. Sign in to play under it, or pick another name.")
    if body.mode == "daily":
        return new_daily(player, body, signed_in=bool(account))
    if body.mode == "levels" and body.stage > 1 and not progress_of(player).get(body.stage - 1):
        raise HTTPException(403, f"Pass level {body.stage - 1} first.")
    run = Run(player, body.mode, body.stage if body.mode == "levels" else None, body.keep)
    RUNS[run.id] = run
    with run.lock:
        run.pick()
        return {"state": run.state(), "best": read_board().get(player) if body.mode == "challenge" else None}


def new_daily(player, body, signed_in):
    with DAILY_START:
        run = daily_run(player, body.ticket, signed_in)
        if run is None and player != GUEST:
            if started_by(player):
                raise HTTPException(403, f"{player} is in the middle of today's words. If that is you, go on in the browser where you started. If not, pick another name.")
            board = read_json(DAILY, {}).get(today(), {})
            played = board.get(row_of(board, player))
            if played is not None:
                raise HTTPException(403, f"You already played today's challenge: {played} points. Come back tomorrow!")
        if run is None:
            run = Run(player, "daily", keep=body.keep, ticket=body.ticket)
            RUNS[run.id] = run
    with run.lock:
        run.keep = body.keep
        return run.come_back()


@api.post("/run/{run_id}/guess")
def run_guess(run_id: str, body: Canvas, at: float = Depends(arrived)):
    run = get_run(run_id)
    with run.lock:
        index = run.index
        in_time = run.phase == "draw" and at <= run.start + run.limit + GRACE
        run.pending += in_time  # the clock now waits for the AI's answer to this drawing
    guesses = None
    try:
        image = decode(body.image)
        if image is not None:
            with MODEL:
                guesses, shown = game_guesser().read(image, k=5)
    except Exception:
        with run.lock:
            run.answered(index, in_time)
        raise
    with run.lock:
        run.answered(index, in_time)
        out = {"guesses": guesses_out(shown) if guesses else [], "event": None}
        if run.phase != "draw" or run.index != index:  # the word ended while the AI was looking
            return {**out, "state": run.state()}
        rank = None
        if guesses:
            run.last_image, run.last_guesses = image, guesses
            rank, ok = judge(guesses, run.word, run.level)
            if ok and in_time:
                return {**out, **run.solve(image, guesses, rank, at)}
        if not run.pending and run.elapsed() > run.limit + GRACE:
            return {**out, **run.fail("time")}
        return {**out, "near": rank, "state": run.state()}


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
        return {"ok": True, "summary": run.finish()}


@api.post("/run/{run_id}/timeout")
def run_timeout(run_id: str):
    run = get_run(run_id)
    with run.lock:
        if run.phase != "draw":
            return {"event": None, "state": run.state()}
        if run.elapsed() < run.limit - 1.0:
            return {"event": None, "state": run.state()}  # the page's clock ran ahead; keep playing
        if run.pending:  # a drawing sent in time is still with the AI: ask again in a moment
            return {"event": None, "wait": True, "state": run.state()}
        return run.fail("time")


@api.post("/run/{run_id}/claim")
def run_claim(run_id: str, body: Claim):
    """A guest who passed a level types a name, so the stars are saved and the next level opens."""
    run = get_run(run_id)
    player = clean_name(body.player)
    if not player or player == GUEST:
        raise HTTPException(400, "Type a name first.")
    if is_taken(player):
        raise HTTPException(409, "This name belongs to an account. Sign in to play under it, or pick another name.")
    with run.lock:
        if run.player != GUEST or run.mode != "levels" or not run.summary or not run.summary["passed"]:
            raise HTTPException(400, "There is nothing to save for this game.")
        return {"player": player, "summary": run.claim(player)}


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


# ------------------------------------------------------- daily, levels, badges ----


@api.get("/daily")
def daily(me: str = "", ticket: str = "", authorization: str = Header(default="")):
    account = account_from(authorization)
    me = account or clean_name(me) or GUEST
    board = read_json(DAILY, {}).get(today(), {})
    row = row_of(board, me) if me != GUEST else None
    mine = daily_run(me, ticket, bool(account))
    return {"day": today(), "words": DAILY_WORDS, "seconds": DAILY_SECONDS,
            "played": board.get(row) if not mine else None, "board": board_out(board, row or me),
            "unfinished": {"word": min(len(mine.history) + 1, DAILY_WORDS), "score": mine.score} if mine else None}


@api.get("/levels")
def levels_map(me: str = "", authorization: str = Header(default="")):
    me = account_from(authorization) or clean_name(me) or GUEST
    stars = progress_of(me)
    return {"words": STAGE_WORDS, "pass": STAGE_PASS,
            "worlds": [{"n": i + 1, "name": w[0], "first": i * PER_WORLD + 1, "last": (i + 1) * PER_WORLD} for i, w in enumerate(WORLDS)],
            "stages": [
        {"n": n, "world": world_of(n), "seconds": stage_seconds(n), "label": stage_label(n), "stars": stars.get(n, 0),
         "open": n == 1 or bool(stars.get(n - 1))} for n in range(1, STAGES + 1)]}


@api.get("/badges")
def badges(me: str = "", authorization: str = Header(default="")):
    return badges_of(account_from(authorization) or clean_name(me) or GUEST)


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
            return {"guesses": guesses_out(g.read(image, k=5, use_examples=body.use_examples)[1])}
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
        p = calm(g.logits(g.embed(images)))
    frames, first = [], None
    for i in range(steps):
        top = p[i].topk(5)
        guesses = {g.names[j]: float(v) for v, j in zip(top.values, top.indices)}
        if first is None and g.names[int(top.indices[0])] == word:
            first = (i + 1) / steps
        frames.append({"fraction": (i + 1) / steps, "guesses": guesses_out(guesses)})
    return {"word": word_out(word), "strokes": drawing, "frames": frames, "first_right": first}
