"""Optional player accounts.

Anyone can still play by typing a name. An account reserves that name: its best run stays
the owner's, and nobody else can play under it. Accounts live in data/users.json; passwords
are stored only as PBKDF2 hashes, and a device that keeps typing wrong ones has to wait. A login gives a signed token (30 days) that the page sends
in the Authorization header.
"""

import base64
import hashlib
import hmac
import json
import math
import secrets
import threading
import time

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, Field

from doodle import DATA

USERS = DATA / "users.json"
SECRET = DATA / "secret.key"
ITERATIONS = 200_000
TOKEN_DAYS = 30
GUEST = "Anonymous"
LOCK = threading.Lock()
WAIT = 5 * 60  # wrong passwords are remembered for this many seconds
NAME_TRIES, DEVICE_TRIES = 5, 30  # wrong passwords one device may type for one name, and in all
TRIES = {}  # (name, address) and address -> times of the wrong passwords
TRIES_LOCK = threading.Lock()

auth = APIRouter(prefix="/api/auth")


def secret():
    if not SECRET.exists():
        SECRET.write_bytes(secrets.token_bytes(32))
    return SECRET.read_bytes()


def clean_name(text):
    return " ".join(text.split())[:24]


def key(name):
    return clean_name(name).casefold()


def read_users():
    try:
        return json.loads(USERS.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def hash_password(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS).hex()


def b64(data):
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def unb64(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def sign(text):
    return b64(hmac.new(secret(), text.encode(), hashlib.sha256).digest())


def make_token(name_key):
    body = f"{b64(name_key.encode())}.{int(time.time()) + TOKEN_DAYS * 86400}"
    return f"{body}.{sign(body)}"


def account_from(authorization):
    """The account's display name for a valid 'Bearer <token>' header, else None."""
    if not authorization or not authorization.startswith("Bearer "):
        return None
    try:
        user, expires, mac = authorization[7:].split(".")
        if not hmac.compare_digest(mac, sign(f"{user}.{expires}")) or int(expires) < time.time():
            return None
        record = read_users().get(unb64(user).decode())
    except (ValueError, UnicodeDecodeError):
        return None
    return record["name"] if record else None


def is_taken(name):
    """True when a registered account owns this name (case and spacing ignored)."""
    return key(name) in read_users()


class Credentials(BaseModel):
    name: str = Field(max_length=100)
    password: str = Field(max_length=200)


def reply(record):
    return {"token": make_token(key(record["name"])), "name": record["name"]}


@auth.post("/signup")
def signup(body: Credentials):
    name = clean_name(body.name)
    if len(name) < 2:
        raise HTTPException(400, "The name needs at least 2 characters.")
    if key(name) == key(GUEST):
        raise HTTPException(400, "Please pick another name.")
    if len(body.password) < 6:
        raise HTTPException(400, "The password needs at least 6 characters.")
    with LOCK:
        users = read_users()
        if key(name) in users:
            raise HTTPException(409, "This name is already registered. Pick another name or sign in.")
        salt = secrets.token_bytes(16)
        record = {"name": name, "salt": salt.hex(), "hash": hash_password(body.password, salt), "created": int(time.time())}
        users[key(name)] = record
        tmp = USERS.with_suffix(".tmp")
        tmp.write_text(json.dumps(users, ensure_ascii=False, indent=1))
        tmp.replace(USERS)  # never half a file
    return reply(record)


def start_try(name, address):
    """Count a password as wrong until it proves right, so many tries at once do not slip
    through. Past the limit: 429 with the time to wait."""
    now = time.time()
    with TRIES_LOCK:
        for k in list(TRIES):
            TRIES[k] = [t for t in TRIES[k] if t > now - WAIT]
            if not TRIES[k]:
                del TRIES[k]
        for k, most in (((name, address), NAME_TRIES), (address, DEVICE_TRIES)):
            times = TRIES.get(k, [])
            if len(times) >= most:
                minutes = math.ceil((times[-most] + WAIT - now) / 60)
                raise HTTPException(429, f"Too many wrong passwords. Try again in {minutes} minute{'s' if minutes > 1 else ''}.")
        for k in ((name, address), address):
            TRIES.setdefault(k, []).append(now)
    return now


def right_password(name, address, started):
    with TRIES_LOCK:
        TRIES.pop((name, address), None)
        if started in TRIES.get(address, []):
            TRIES[address].remove(started)


@auth.post("/login")
def login(body: Credentials, request: Request):
    name, address = key(body.name), request.client.host if request.client else ""
    started = start_try(name, address)
    record = read_users().get(name)
    if not record or not hmac.compare_digest(record["hash"], hash_password(body.password, bytes.fromhex(record["salt"]))):
        time.sleep(0.4)  # slows down password guessing
        raise HTTPException(401, "Wrong name or password.")
    right_password(name, address, started)
    return reply(record)


@auth.get("/me")
def me(authorization: str = Header(default="")):
    name = account_from(authorization)
    if not name:
        raise HTTPException(401, "Your session has expired.")
    return {"name": name}
