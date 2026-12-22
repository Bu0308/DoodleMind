"""The game without its models: a scripted AI and throw-away player files.

Import this before game.py or rooms.py. Nothing here reads or writes the real data/ players.
"""
import base64
import io
import sys
import tempfile
import threading
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
vlm = sys.modules["vlm"] = types.ModuleType("vlm")  # no CLIP, no BLIP
vlm.captioner = lambda: types.SimpleNamespace(caption=lambda images, **kw: ["a doodle"])

import doodle  # noqa: E402

doodle.load_drawings = dict  # game.py loads the replay drawings when imported; no test needs them

import auth  # noqa: E402
import badges  # noqa: E402
import game  # noqa: E402
import rooms  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402


class FakeAI:
    """Says what the test tells it to. hold() makes every guess wait, like a busy GPU."""

    def __init__(self):
        self.open = threading.Event()
        self.reset()

    def reset(self):
        self.says = {"cloud": 0.6, "tree": 0.2}
        self.calls = 0
        self.open.set()

    def hold(self):
        self.open.clear()

    def release(self):
        self.open.set()

    def guess(self, image, k=5, use_examples=True):
        said = dict(self.says)  # what it "saw" when the drawing came in
        self.calls += 1
        self.open.wait(30)
        return said

    def read(self, image, k=5, use_examples=True):
        said = self.guess(image, k, use_examples)
        return said, said


AI = FakeAI()
game.game_guesser = rooms.game_guesser = lambda: AI


def fresh_players():
    """Send every player file to a new empty folder and forget all runs and rooms."""
    folder = Path(tempfile.mkdtemp(prefix="doodlemind-test-"))
    game.DATA, game.PLAYS = folder, folder / "plays"
    game.BOARD, game.DAILY, game.PROGRESS = folder / "leaderboard.json", folder / "daily.json", folder / "progress.json"
    auth.USERS, auth.SECRET = folder / "users.json", folder / "secret.key"
    badges.STATS = folder / "stats.json"
    game.RUNS.clear()
    rooms.ROOMS.clear()
    auth.TRIES.clear()
    game.SWEPT, game.KEEP_DAYS = None, 30
    AI.reset()
    return folder


def app():
    out = FastAPI()
    for router in (game.api, auth.auth, rooms.rooms):
        out.include_router(router)
    return out


def drawing():
    image = Image.new("RGBA", (600, 600), (0, 0, 0, 0))
    ImageDraw.Draw(image).line([(100, 100), (450, 400), (120, 420)], fill=(31, 41, 55, 255), width=10)
    buf = io.BytesIO()
    image.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


INK = drawing()
