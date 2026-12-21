"""Player stats and badges.

Every finished game (Challenge, Daily, Levels or a class room) adds to the player's
stats in data/stats.json; a badge is earned once its test on the stats is true.
Guests without a name ("Anonymous") get no stats, since anyone could be them.
"""
import json
import threading
from pathlib import Path

from auth import GUEST, key

STATS = Path(__file__).parent / "data" / "stats.json"
LOCK = threading.Lock()
STAGES = 50  # number of levels in the Levels mode (game.py uses it too)


def write_json(path, data):
    """Write to a temporary file, then swap it in: a crash never leaves half a file."""
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1))
    tmp.replace(path)


def read_json(path, default):
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return default


# id, title, what to do, icon, test on the stats
BADGES = [
    ("first-game", "First doodle", "Finish your first game.", "pencil", lambda s: s["games"] >= 1),
    ("ten-words", "Ten in the bag", "The AI guesses 10 of your drawings.", "check", lambda s: s["solved"] >= 10),
    ("fifty-words", "Doodle machine", "The AI guesses 50 of your drawings.", "sparkles", lambda s: s["solved"] >= 50),
    ("streak-3", "On fire", "Get 3 words in a row.", "flame", lambda s: s["best_streak"] >= 3),
    ("streak-6", "Unstoppable", "Get 6 words in a row.", "flame", lambda s: s["best_streak"] >= 6),
    ("score-500", "High scorer", "Score 500 points in one Challenge run.", "trophy", lambda s: s["best_score"] >= 500),
    ("lightning", "Lightning hand", "The AI gets your drawing in under 3 seconds.", "zap", lambda s: s["fastest"] is not None and s["fastest"] < 3),
    ("daily-1", "Daily doodler", "Play a daily challenge.", "calendar", lambda s: len(s["days"]) >= 1),
    ("daily-3", "Three-day habit", "Play the daily challenge on 3 different days.", "calendar-check", lambda s: len(s["days"]) >= 3),
    ("level-10", "Warmed up", "Pass level 10.", "flag", lambda s: s["top_level"] >= 10),
    ("level-25", "Halfway there", "Pass level 25.", "flag", lambda s: s["top_level"] >= STAGES // 2),
    ("level-all", "Level master", f"Pass all {STAGES} levels.", "crown", lambda s: s["top_level"] >= STAGES),
    ("perfect", "Perfect level", "Get 3 stars on a level.", "star", lambda s: s["perfect"] >= 1),
    ("room-win", "Class champion", "Win a game in a class room.", "medal", lambda s: s["room_wins"] >= 1),
]


def fresh():
    return {"games": 0, "solved": 0, "best_streak": 0, "best_score": 0, "fastest": None,
            "days": [], "top_level": 0, "perfect": 0, "room_wins": 0, "badges": []}


def badge_out(b, earned=False):
    return {"id": b[0], "title": b[1], "text": b[2], "icon": b[3], "earned": earned}


def record(player, *, solved=0, best_streak=0, score=0, fastest=None, mode="challenge",
           day=None, stage=None, stars=0, room_win=False):
    """Add one finished game to the player's stats; return the badges it just earned."""
    if not player or player == GUEST:
        return []
    with LOCK:
        everyone = read_json(STATS, {})
        s = {**fresh(), **everyone.get(key(player), {})}
        s["name"] = player
        s["games"] += 1
        s["solved"] += solved
        s["best_streak"] = max(s["best_streak"], best_streak)
        if mode == "challenge":
            s["best_score"] = max(s["best_score"], score)
        if fastest is not None:
            s["fastest"] = fastest if s["fastest"] is None else min(s["fastest"], fastest)
        if day and day not in s["days"]:
            s["days"].append(day)
        if stage and stars >= 1:
            s["top_level"] = max(s["top_level"], stage)
        if stars >= 3:
            s["perfect"] += 1
        if room_win:
            s["room_wins"] += 1
        new = [b for b in BADGES if b[4](s) and b[0] not in s["badges"]]
        s["badges"] += [b[0] for b in new]
        everyone[key(player)] = s
        write_json(STATS, everyone)
    return [badge_out(b, True) for b in new]


def stats_of(player):
    s = read_json(STATS, {}).get(key(player)) if player and player != GUEST else None
    return {**fresh(), **(s or {})}


def badges_of(player):
    s = stats_of(player)
    return {
        "badges": [badge_out(b, b[0] in s["badges"]) for b in BADGES],
        "stats": {k: s[k] for k in ("games", "solved", "best_streak", "best_score", "fastest", "top_level", "room_wins")}
        | {"days": len(s["days"])},
        "guest": not player or player == GUEST,
    }
