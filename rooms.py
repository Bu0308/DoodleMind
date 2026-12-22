"""Class rooms: everyone in the room draws the same word at the same time.

The host creates a room and gets a 4-letter code; players join with it. The host
starts each word; it ends when every player is guessed, the clock runs out or the host
ends it. A host may also just run the room without drawing. Points use the Challenge
formula, without the streak bonus. The pages ask for the room's state about once a
second, so no extra connection type is needed; a player not heard from for AWAY seconds
is away: the class does not wait for them, and another player can go on as host.
"""
import random
import string
import threading
import time
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from auth import GUEST, account_from, clean_name, is_taken, key
from badges import record
from game import DECK, GRACE, IMAGE, MODEL, arrived, decode, game_guesser, guesses_out, judge, save_round, word_out

ROOM_SECONDS = 30
MAX_ROOMS = 200
MAX_PLAYERS = 60
CODE_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ"  # no I or O: easy to read off a projector
AWAY = 10  # seconds without a word from a player's page


class Room:
    def __init__(self, rounds):
        self.code = self.new_code()
        self.rounds = rounds
        self.players = {}  # pid -> {name, score, solved, words, seconds, points, plays, keep, avatar, seen}
        self.host = None
        self.owner = None  # who opened the room: host again whenever they are here
        self.phase = "lobby"  # lobby -> draw -> reveal -> draw … -> over
        self.round = 0
        self.word = self.tier = None
        self.used = set()
        self.start = 0.0
        self.deadline = 0.0  # drawings that arrive later do not count
        self.pending = 0  # drawings sent in time that the AI has not looked at yet
        self.touched = time.time()
        self.lock = threading.Lock()

    @staticmethod
    def new_code():
        while True:
            code = "".join(random.choice(CODE_LETTERS) for _ in range(4))
            if code not in ROOMS:
                return code

    def add(self, name, plays=True, keep=True, avatar=""):
        if len(self.players) >= MAX_PLAYERS:
            raise HTTPException(403, "This room is full.")
        if self.named(name):
            raise HTTPException(409, f"Someone in this room already uses that name. Pick another one. If it was you, try again in {AWAY} seconds.")
        pid = uuid.uuid4().hex
        self.players[pid] = {"name": name, "score": 0, "solved": False, "words": 0, "seconds": None, "points": 0,
                             "plays": plays, "keep": keep, "avatar": avatar, "seen": time.time()}
        self.host = self.host or pid
        self.owner = self.owner or pid
        return pid

    def named(self, name):
        return next((pid for pid, p in self.players.items() if key(p["name"]) == key(name)), None)

    def seat(self, name, pid):
        """The seat of a player who comes back: from the same device (it still knows its pid),
        or from any device once the old page is gone. None for someone new."""
        old = self.named(name)
        return old if old and (old == pid or not self.here(old)) else None

    def here(self, pid):
        p = self.players.get(pid)
        return p is not None and time.time() - p["seen"] <= AWAY

    def left(self):
        return max(0.0, ROOM_SECONDS - (time.time() - self.start))

    def tick(self):
        """Find a host who is here, and end the word when it is over (checked whenever someone asks)."""
        if self.here(self.owner):
            self.host = self.owner
        elif not self.here(self.host):
            self.host = next((pid for pid in self.players if self.here(pid)), self.host)
        if self.phase != "draw" or self.pending:
            return
        drawing = [p for pid, p in self.players.items() if p["plays"] and self.here(pid)]
        if time.time() > self.deadline or (drawing and all(p["solved"] for p in drawing)):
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
        self.deadline = self.start + ROOM_SECONDS + GRACE
        self.phase = "draw"

    def finish(self):
        self.phase = "over"
        ranking = sorted(self.players.values(), key=lambda p: -p["score"])
        winner = ranking[0]["name"] if ranking and ranking[0]["score"] > 0 else None
        for p in ranking:
            p["badges"] = record(p["name"], solved=p["words"], mode="room", day=None, room_win=p["name"] == winner) if p["words"] or p["name"] == winner else []

    def state(self, pid):
        me = self.players.get(pid)
        if me is None:
            raise HTTPException(404, "You are not in this room any more. Join it again.")
        self.touched = me["seen"] = time.time()
        self.tick()
        players = sorted(self.players.items(), key=lambda kv: (not kv[1]["plays"], -kv[1]["score"], kv[1]["name"].casefold()))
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
            "me": {k: me[k] for k in ("name", "score", "solved", "seconds", "points", "plays")},
            "players": [{"name": p["name"], "score": p["score"], "solved": p["solved"], "seconds": p["seconds"],
                         "points": p["points"], "host": q == self.host, "me": q == pid,
                         "avatar": p["avatar"], "plays": p["plays"], "here": self.here(q)} for q, p in players],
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


AVATAR = Field("", max_length=20, pattern="^[a-z]*$")  # one of the doodles in web/robots.js; the page draws it


class NewRoom(BaseModel):
    player: str = Field("", max_length=100)
    rounds: int = Field(5, ge=1, le=15)
    plays: bool = True  # False: the host only runs the room
    keep: bool = True  # False: do not save the drawings
    avatar: str = AVATAR


class Join(BaseModel):
    player: str = Field("", max_length=100)
    pid: str = Field("", max_length=64)  # the seat this device had in the room, if any
    keep: bool = True
    avatar: str = AVATAR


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
        pid = room.add(name, body.plays, body.keep, body.avatar)
        return {"pid": pid, "state": room.state(pid)}


@rooms.post("/{code}/join")
def join(code: str, body: Join, authorization: str = Header(default="")):
    room = get_room(code)
    name = player_name(body.player, authorization)
    with room.lock:
        pid = room.seat(name, body.pid)
        if pid is None:
            if room.phase == "over":
                raise HTTPException(403, "This game has finished. Ask your host for a new room.")
            pid = room.add(name)
        room.players[pid].update(keep=body.keep, avatar=body.avatar)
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
        state = room.state(body.pid)  # also settles who the host is now
        if body.pid != room.host:
            raise HTTPException(403, "Only the host can start the next word.")
        if room.phase not in ("lobby", "reveal"):
            return state
        room.next()
        return room.state(body.pid)


@rooms.post("/{code}/end")
def end_word(code: str, body: Pid):
    """The host ends the word before the clock runs out. Drawings already sent still count."""
    room = get_room(code)
    with room.lock:
        room.state(body.pid)
        if body.pid != room.host:
            raise HTTPException(403, "Only the host can end the word.")
        if room.phase == "draw":
            room.deadline = min(room.deadline, time.time())
        return room.state(body.pid)


@rooms.post("/{code}/guess")
def guess(code: str, body: RoomGuess, at: float = Depends(arrived)):
    room = get_room(code)
    image = decode(body.image)
    with room.lock:
        me = room.players.get(body.pid)
        if me is None:
            raise HTTPException(404, "You are not in this room any more. Join it again.")
        if image is None or room.phase != "draw" or at > room.deadline or me["solved"] or not me["plays"]:
            return {"guesses": [], "event": None, "state": room.state(body.pid)}
        word, tier = room.word, room.tier
        room.pending += 1  # the word stays open until the AI has looked at this drawing
    try:
        with MODEL:
            guesses, shown = game_guesser().read(image, k=5)
    except Exception:
        with room.lock:
            room.pending -= 1
        raise
    with room.lock:
        room.pending -= 1
        rank, ok = judge(guesses, word, tier)
        event = None
        if ok and room.word == word and not me["solved"]:
            elapsed = min(max(0.0, at - room.start), ROOM_SECONDS)
            points = round(10 + 90 * (1 - elapsed / ROOM_SECONDS))
            me.update(solved=True, seconds=round(elapsed, 1), points=points, score=me["score"] + points, words=me["words"] + 1)
            save_round(me["name"], tier, word, image, True, elapsed, points, guesses, "room", me["keep"])
            event = "solved"
        return {"guesses": guesses_out(shown), "event": event, "rank": rank, "near": None if ok else rank,
                "points": me["points"], "seconds": me["seconds"], "state": room.state(body.pid)}


@rooms.post("/{code}/leave")
def leave(code: str, body: Pid):
    room = ROOMS.get(code.strip().upper())
    if not room:
        return {"ok": False}
    with room.lock:
        room.players.pop(body.pid, None)
        if room.owner == body.pid:
            room.owner = next((pid for pid in room.players if room.here(pid)), next(iter(room.players), None))
        if room.host == body.pid:
            room.host = room.owner
        if not room.players:
            ROOMS.pop(room.code, None)
    return {"ok": True}
