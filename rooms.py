"""Class rooms: everyone in the room draws the same word at the same time.

The host creates a room and gets a 4-letter code; players join with it. The host
starts each word; it ends when every player is guessed or the clock runs out. Points
use the Challenge formula, without the streak bonus. The pages ask for the room's
state about once a second, so no extra connection type is needed.
"""
import random
import string
import threading
import time
import uuid

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from auth import GUEST, account_from, clean_name, is_taken, key
from badges import record
from game import DECK, IMAGE, MODEL, decode, game_guesser, guesses_out, judge, save_round, word_out

ROOM_SECONDS = 30
MAX_ROOMS = 200
MAX_PLAYERS = 60
CODE_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ"  # no I or O: easy to read off a projector
GRACE = 0.75


class Room:
    def __init__(self, rounds):
        self.code = self.new_code()
        self.rounds = rounds
        self.players = {}  # pid -> {name, score, solved, words, seconds, points}
        self.host = None
        self.phase = "lobby"  # lobby -> draw -> reveal -> draw … -> over
        self.round = 0
        self.word = self.tier = None
        self.used = set()
        self.start = 0.0
        self.touched = time.time()
        self.lock = threading.Lock()

    @staticmethod
    def new_code():
        while True:
            code = "".join(random.choice(CODE_LETTERS) for _ in range(4))
            if code not in ROOMS:
                return code

    def add(self, name):
        if len(self.players) >= MAX_PLAYERS:
            raise HTTPException(403, "This room is full.")
        if any(key(p["name"]) == key(name) for p in self.players.values()):
            raise HTTPException(409, "Someone in this room already uses that name. Pick another one.")
        pid = uuid.uuid4().hex
        self.players[pid] = {"name": name, "score": 0, "solved": False, "words": 0, "seconds": None, "points": 0}
        self.host = self.host or pid
        return pid

    def left(self):
        return max(0.0, ROOM_SECONDS - (time.time() - self.start))

    def tick(self):
        """End the word when the clock runs out (checked whenever someone asks)."""
        if self.phase == "draw" and time.time() - self.start > ROOM_SECONDS + GRACE:
            self.phase = "reveal"
        if self.phase == "draw" and self.players and all(p["solved"] for p in self.players.values()):
            self.phase = "reveal"

    def next(self):
        if self.phase == "reveal" and self.round >= self.rounds:
            return self.finish()
        self.round += 1
        share = (self.round - 1) / max(1, self.rounds - 1)
        tier = "Easy" if share < 0.4 else "Medium" if share < 0.8 else "Hard"
        pool = [w for w in DECK[tier] if w not in self.used] or [w for t in DECK.values() for w in t if w not in self.used]
        self.word, self.tier = random.choice(pool), tier
        self.used.add(self.word)
        for p in self.players.values():
            p.update(solved=False, seconds=None, points=0)
        self.start = time.time()
        self.phase = "draw"

    def finish(self):
        self.phase = "over"
        ranking = sorted(self.players.values(), key=lambda p: -p["score"])
        winner = ranking[0]["name"] if ranking and ranking[0]["score"] > 0 else None
        for p in ranking:
            p["badges"] = record(p["name"], solved=p["words"], mode="room", day=None, room_win=p["name"] == winner) if p["words"] or p["name"] == winner else []

    def state(self, pid):
        self.tick()
        me = self.players.get(pid)
        if me is None:
            raise HTTPException(404, "You are not in this room any more. Join it again.")
        self.touched = time.time()
        players = sorted(self.players.items(), key=lambda kv: (-kv[1]["score"], kv[1]["name"].casefold()))
        out = {
            "code": self.code,
            "phase": self.phase,
            "round": self.round,
            "rounds": self.rounds,
            "seconds": ROOM_SECONDS,
            "left": round(self.left(), 2) if self.phase == "draw" else None,
            "word": word_out(self.word) if self.phase in ("draw", "reveal") and self.word else None,
            "host": self.players[self.host]["name"] if self.host in self.players else None,
            "is_host": pid == self.host,
            "me": {k: me[k] for k in ("name", "score", "solved", "seconds", "points")},
            "players": [{"name": p["name"], "score": p["score"], "solved": p["solved"], "seconds": p["seconds"],
                         "points": p["points"], "host": q == self.host, "me": q == pid} for q, p in players],
        }
        if self.phase == "over":
            out["badges"] = me.get("badges", [])
        return out


ROOMS: dict[str, Room] = {}
LOCK = threading.Lock()


def clean_rooms():
    old = time.time() - 3 * 3600
    for code in [c for c, r in ROOMS.items() if r.touched < old]:
        ROOMS.pop(code, None)
    if len(ROOMS) >= MAX_ROOMS:
        raise HTTPException(503, "Too many rooms are open right now. Try again later.")


def get_room(code):
    room = ROOMS.get(code.strip().upper())
    if room is None:
        raise HTTPException(404, "No room with that code. Check the letters with your host.")
    return room


def player_name(body_name, authorization):
    name = account_from(authorization)
    if name:
        return name
    name = clean_name(body_name) or GUEST
    if name == GUEST:
        raise HTTPException(400, "Type your name first, so the class knows who drew what.")
    if is_taken(name):
        raise HTTPException(409, "This name belongs to an account. Sign in to play under it, or pick another name.")
    return name


rooms = APIRouter(prefix="/api/room")


class NewRoom(BaseModel):
    player: str = Field("", max_length=100)
    rounds: int = Field(5, ge=1, le=15)


class Join(BaseModel):
    player: str = Field("", max_length=100)


class Pid(BaseModel):
    pid: str = Field(max_length=64)


class RoomGuess(BaseModel):
    pid: str = Field(max_length=64)
    image: str = IMAGE


@rooms.post("")
def create(body: NewRoom, authorization: str = Header(default="")):
    name = player_name(body.player, authorization)
    with LOCK:
        clean_rooms()
        room = Room(body.rounds)
        ROOMS[room.code] = room
    with room.lock:
        pid = room.add(name)
        return {"pid": pid, "state": room.state(pid)}


@rooms.post("/{code}/join")
def join(code: str, body: Join, authorization: str = Header(default="")):
    room = get_room(code)
    name = player_name(body.player, authorization)
    with room.lock:
        if room.phase == "over":
            raise HTTPException(403, "This game has finished. Ask your host for a new room.")
        pid = room.add(name)
        return {"pid": pid, "state": room.state(pid)}


@rooms.get("/{code}")
def look(code: str, pid: str = ""):
    room = get_room(code)
    with room.lock:
        return room.state(pid)


@rooms.post("/{code}/next")
def next_word(code: str, body: Pid):
    """The host starts the first word, the next word, or (after the last) the results."""
    room = get_room(code)
    with room.lock:
        if body.pid != room.host:
            raise HTTPException(403, "Only the host can start the next word.")
        room.tick()
        if room.phase in ("lobby", "reveal"):
            room.next()
        return room.state(body.pid)


@rooms.post("/{code}/guess")
def guess(code: str, body: RoomGuess):
    room = get_room(code)
    image = decode(body.image)
    with room.lock:
        room.tick()
        me = room.players.get(body.pid)
        if me is None:
            raise HTTPException(404, "You are not in this room any more. Join it again.")
        if image is None or room.phase != "draw" or me["solved"]:
            return {"guesses": [], "event": None, "state": room.state(body.pid)}
        word, tier = room.word, room.tier
    with MODEL:
        guesses = game_guesser().guess(image, k=5)
    with room.lock:
        rank, ok = judge(guesses, word, tier)
        event = None
        if ok and room.phase == "draw" and room.word == word and not me["solved"]:
            elapsed = min(time.time() - room.start, ROOM_SECONDS)
            points = round(10 + 90 * (1 - elapsed / ROOM_SECONDS))
            me.update(solved=True, seconds=round(elapsed, 1), points=points, score=me["score"] + points, words=me["words"] + 1)
            save_round(me["name"], tier, word, image, True, elapsed, points, guesses, "room")
            event = "solved"
        return {"guesses": guesses_out(guesses), "event": event, "rank": rank, "near": None if ok else rank,
                "points": me["points"], "seconds": me["seconds"], "state": room.state(body.pid)}


@rooms.post("/{code}/leave")
def leave(code: str, body: Pid):
    room = ROOMS.get(code.strip().upper())
    if not room:
        return {"ok": False}
    with room.lock:
        room.players.pop(body.pid, None)
        if room.host == body.pid:
            room.host = next(iter(room.players), None)
        if not room.players:
            ROOMS.pop(room.code, None)
    return {"ok": True}
