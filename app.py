"""DoodleMind: you draw, CLIP guesses while you draw, BLIP describes and explains.

Run:  python app.py   then open http://127.0.0.1:7860
The game page (web/) is served at /, its API (game.py) at /api, and the
original Gradio interface, used for the experiments, at /lab.
"""
import os

os.environ.setdefault("HF_HUB_OFFLINE", "1")  # before gradio imports huggingface_hub
os.environ["GRADIO_ANALYTICS_ENABLED"] = "False"  # nothing leaves this machine

import json
import random
import socket
import time
from pathlib import Path

import gradio as gr
import torch
import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

import vlm
from doodle import DATA, drawing_index, find_drawings, from_canvas, game_guesser, load_drawings, render, split
from auth import auth
from rooms import rooms
from game import DECK, EN, VI, api, name, save_round

ROUND_SECONDS = 20
WEB = Path(__file__).parent / "web"


def pen():
    return gr.Brush(default_size=10, colors=["#1f2937"], color_mode="fixed")


def sketchpad(label, height=470, elem_id=None):
    return gr.Sketchpad(
        label=label,
        elem_id=elem_id,
        type="numpy",
        image_mode="RGBA",
        canvas_size=(600, 600),
        brush=pen(),
        eraser=gr.Eraser(default_size=24),
        layers=False,
        transforms=(),
        height=height,
    )


# ---------------------------------------------------------------- game ----


def new_round(player, level, board):
    word = random.choice(DECK[level])
    state = {"word": word, "start": time.time(), "done": False, "player": player or "Anonymous", "level": level}
    card = f"## Draw: **{word}**\n<span class='en'>({VI[word]})</span>"
    return state, card, f"## ⏱ {ROUND_SECONDS}", None, {}, "🤖 I am waiting for you to draw…", "", board


def tick(state):
    if not state or state.get("done"):
        return gr.update()
    left = max(0, ROUND_SECONDS - int(time.time() - state["start"]))
    return f"## ⏱ {left}"


def bubble(guesses, word=None):
    top = list(guesses)
    if not top:
        return "🤖 I can't see anything yet…"
    first = top[0]
    p = guesses[first]
    if word and first == word:
        return f"🤖 **Oh! It's {name(first)}!** 🎉"
    if p > 0.5:
        return f"🤖 I'm quite sure it's **{name(first)}**…"
    if len(top) > 1:
        return f"🤖 It looks like **{name(first)}**… or **{name(top[1])}**?"
    return f"🤖 Is it **{name(first)}**?"


def shown(guesses):
    return {name(k): v for k, v in guesses.items()}


def play_stroke(canvas, state, board):
    image = from_canvas(canvas)
    if image is None:
        return {}, "🤖 I can't see anything yet…", gr.update(), state, board
    guesses = game_guesser().guess(image, k=5)
    if not state or state.get("done"):
        return shown(guesses), bubble(guesses), gr.update(), state, board
    elapsed = time.time() - state["start"]
    if elapsed > ROUND_SECONDS:
        return shown(guesses), bubble(guesses), gr.update(), state, board
    if next(iter(guesses)) == state["word"]:
        points = 10 + round(90 * (1 - elapsed / ROUND_SECONDS))
        state = {**state, "done": True}
        board = record(state, image, guesses, True, elapsed, points, board)
        result = f"### ✅ The AI got it after {elapsed:.1f} s · +{points} points\n{describe(image)}"
        return shown(guesses), bubble(guesses, state["word"]), result, state, board
    return shown(guesses), bubble(guesses), gr.update(), state, board


def time_up(canvas, state, board):
    """Called by the timer once the clock reaches zero."""
    if not state or state.get("done") or time.time() - state["start"] < ROUND_SECONDS:
        return gr.update(), state, board
    state = {**state, "done": True}
    image = from_canvas(canvas)
    guesses = game_guesser().guess(image, k=5) if image else {}
    board = record(state, image, guesses, False, ROUND_SECONDS, 0, board)
    text = f"### ⌛ Time's up! The word was **{name(state['word'])}**"
    if image:
        text += "\n" + describe(image)
    return text, state, board


def describe(image):
    caption = vlm.captioner().caption([image], prompt="a drawing of")[0]
    return f"BLIP describes your drawing: *“a drawing of {caption}”*"


def record(state, image, guesses, guessed, seconds, points, board):
    """Every round is saved, so the group's own drawings become a test set.
    The leaderboard belongs to the game page (best run), so the lab leaves it alone."""
    save_round(state["player"], state["level"], state["word"], image, guessed, seconds, points, guesses, mode="lab")
    return board


def board_table(board):
    rows = sorted((board or {}).items(), key=lambda kv: -kv[1])[:10]
    if not rows:
        return "*Nobody has played yet.*"
    medals = ["🥇", "🥈", "🥉"]
    lines = ["| | Player | Points |", "|---|---|---|"]
    lines += [f"| {medals[i] if i < 3 else i + 1} | {p} | {s} |" for i, (p, s) in enumerate(rows)]
    return "\n".join(lines)


# ----------------------------------------------------------- free draw ----


def parse_labels(text):
    labels = []
    for part in (text or "").split(","):
        part = part.strip()
        if part:
            labels.append(EN.get(part.lower(), part))
    return labels


def free_guess(canvas, use_examples, labels_text):
    image = from_canvas(canvas)
    if image is None:
        return {}, None
    labels = parse_labels(labels_text)
    g = game_guesser()
    if labels:  # open vocabulary: any words the user types become the classes
        text = torch.stack([g.text_vector(w) for w in labels])
        p = (100 * g.embed([image]) @ text.T).softmax(-1)[0]
        guesses = {labels[i]: float(p[i]) for i in p.argsort(descending=True)[:5]}
        return {name(k) if k in VI else k: v for k, v in guesses.items()}, image
    guesses = g.guess(image, k=5, use_examples=use_examples)
    return {name(k): v for k, v in guesses.items()}, image


def free_caption(canvas):
    image = from_canvas(canvas)
    if image is None:
        return "Please draw something first."
    cap = vlm.captioner()
    a, b = cap.caption([image], prompt="a drawing of")[0], cap.caption([image])[0]
    return f"**BLIP:** a drawing of {a}\n\n<small>(starting with “a picture of”: {b})</small>"


def free_ask(canvas, question, log):
    image = from_canvas(canvas)
    if image is None or not question:
        return log, ""
    answer = vlm.vqa().answer(image, question)
    return f"**You:** {question}  \n**BLIP:** {answer}\n\n" + (log or ""), ""


def free_explain(canvas):
    image = from_canvas(canvas)
    if image is None:
        return None, "Please draw something first."
    word = next(iter(game_guesser().guess(image, k=1)))
    words, maps = vlm.matcher().heatmap(image, f"a drawing of a {word}")
    keep = [m for w, m in zip(words, maps) if w in word.lower().split()] or maps[-1:]
    heat = sum(keep)
    return vlm.overlay(image, heat), f"Warm colours show where BLIP looks when it reads the word **{word}**."


# ---------------------------------------------------------- AI draws ----


def ai_draw(text, again, last):
    """The player types a word; CLIP finds the real drawing that matches it best
    (text-to-image retrieval) and the app redraws it stroke by stroke."""
    text = (text or "").strip()
    if again and last.get("text") == text:
        rank = last["rank"] + 1
    else:
        rank = 0
    if not text:
        yield None, "Please type an animal or an object.", last
        return
    word = EN.get(text.lower(), text)
    found = find_drawings(word, k=5)
    rank %= len(found)
    hit, drawing, score = found[rank]
    last = {"text": text, "rank": rank}
    strokes = drawing["drawing"]
    total = sum(len(xs) for xs, _ in strokes)
    head = f"The AI is drawing **{name(hit)}**…"
    if word not in VI:
        head = f"*“{text}”* is not one of the 345 classes, so CLIP picks the closest meaning: **{name(hit)}**. " + head
    done = 0
    for xs, _ in strokes:  # one frame per stroke piece, in the order the person drew
        for end in range(min(len(xs), 6), len(xs) + 6, 6):
            done_now = done + min(end, len(xs))
            yield render(strokes, fraction=done_now / total, width=5).resize((512, 512)), head, last
            time.sleep(0.04)
        done += len(xs)
    image = render(strokes)
    caption = vlm.captioner().caption([image], prompt="a drawing of")[0]
    pool = f"{len(drawing_index()[0]):,}"
    note = (
        f"### ✅ Done: {name(hit)}\n"
        f"This is a real drawing by a Quick, Draw! player ({drawing.get('countrycode', '?')}), "
        f"with {len(strokes)} strokes. CLIP picked it from {pool} drawings as the best match for "
        f"*“{word}”* (cosine {score:.3f}, rank {rank + 1}).\n\n"
        f"BLIP looks at it and says: *“a drawing of {caption}”*"
    )
    yield render(strokes, width=5).resize((512, 512)), note, last


# -------------------------------------------------------------- replay ----

TEST = split(load_drawings())[1]


def replay(choice):
    first = (choice or "").split(" (")[0]
    word = first if first in VI else EN.get(first.lower()) or random.choice(list(VI))
    drawing = random.choice(TEST[word])["drawing"]
    g = game_guesser()
    first = None
    steps = 20
    for i in range(1, steps + 1):
        f = i / steps
        image = render(drawing, fraction=f)
        guesses = g.guess(image, k=5)
        if first is None and next(iter(guesses)) == word:
            first = f
        status = f"Drawing **{name(word)}**: {round(100 * f)}% of the ink."
        if first:
            status += f" The AI was right from **{round(100 * first)}%** of the ink."
        yield image, {name(k): v for k, v in guesses.items()}, status
        time.sleep(0.12)
    if first is None:
        yield image, {name(k): v for k, v in guesses.items()}, f"The AI did not guess **{name(word)}**."


# ------------------------------------------------------------------ UI ----

THEME = gr.themes.Soft(primary_hue="orange", secondary_hue="indigo", font=[gr.themes.Font("ui-sans-serif"), gr.themes.Font("system-ui"), gr.themes.Font("sans-serif")])
CSS = """
.card h2 {font-size: 2.1rem; margin: 0}
.card .en {color: #6b7280; font-size: 1.1rem}
.clock h2 {font-size: 2.4rem; margin: 0; text-align: right}
.bubble {font-size: 1.25rem; background: #fff7ed; color: #7c2d12; border-radius: 14px; padding: 10px 14px}
.bubble * {color: #7c2d12 !important}
footer {display: none !important}
"""

# Pick the brush on every canvas as soon as it appears, so players can draw at once.
PICK_BRUSH = """() => {
  setInterval(() => {
    document.querySelectorAll('.block').forEach(pad => {
      const brush = pad.querySelector('button[aria-label="Brush"]');
      if (brush && brush.offsetParent && pad.innerText.includes('select the draw tool')) brush.click();
    });
  }, 500);
}"""


with gr.Blocks(title="DoodleMind") as demo:
    board = gr.State(json.loads((DATA / "leaderboard.json").read_text()) if (DATA / "leaderboard.json").exists() else {})
    gr.Markdown("# ✏️ DoodleMind: you draw, the AI guesses\nCLIP guesses after every stroke. BLIP describes your drawing, answers questions and shows where it looks.")
    with gr.Tabs():
        with gr.Tab("🎮 20-second challenge"):
            state = gr.State({})
            with gr.Row():
                player = gr.Textbox(label="Player name", value="Team 1", scale=2)
                level = gr.Radio(list(DECK), value="Easy", label="Level", scale=2)
                start = gr.Button("▶ New round", variant="primary", scale=1)
            with gr.Row():
                card = gr.Markdown("## Press **New round** to get a word", elem_classes="card", elem_id="card")
                clock = gr.Markdown(f"## ⏱ {ROUND_SECONDS}", elem_classes="clock")
            with gr.Row():
                pad = sketchpad("Draw here", elem_id="game_pad")
                with gr.Column():
                    speech = gr.Markdown("🤖 I am waiting for you to draw…", elem_classes="bubble")
                    guesses = gr.Label(num_top_classes=5, label="CLIP is thinking", elem_id="game_label")
                    result = gr.Markdown()
            leaderboard = gr.Markdown(board_table(board.value))
            timer = gr.Timer(1.0)

            start.click(new_round, [player, level, board], [state, card, clock, pad, guesses, speech, result, board])
            pad.change(play_stroke, [pad, state, board], [guesses, speech, result, state, board], show_progress="hidden")
            timer.tick(tick, state, clock, show_progress="hidden")
            timer.tick(time_up, [pad, state, board], [result, state, board], show_progress="hidden")
            board.change(board_table, board, leaderboard)

        with gr.Tab("🖌️ Free drawing & ask the AI"):
            with gr.Row():
                free_pad = sketchpad("Draw anything", elem_id="free_pad")
                with gr.Column():
                    use_examples = gr.Checkbox(True, label="Use 10 example drawings per class (few-shot). Untick to see zero-shot CLIP.")
                    labels = gr.Textbox(
                        label="Your own labels (optional), separated by commas",
                        placeholder="e.g. cat, tiger, lion, a Pikachu",
                    )
                    free_label = gr.Label(num_top_classes=5, label="CLIP guesses", elem_id="free_label")
                    with gr.Tab("BLIP describes"):
                        caption_btn = gr.Button("Ask BLIP to describe it")
                        caption = gr.Markdown()
                    with gr.Tab("Ask BLIP"):
                        question = gr.Textbox(label="Your question (in English), press Enter", placeholder="does it have wings? how many legs?")
                        answers = gr.Markdown()
                    with gr.Tab("Why this guess?"):
                        explain_btn = gr.Button("Show where BLIP looks")
                        heat = gr.Image(label="Heatmap", height=300)
                        heat_note = gr.Markdown()
            cleaned = gr.Image(visible=False)
            for trigger in (free_pad.change, use_examples.change, labels.submit):
                trigger(free_guess, [free_pad, use_examples, labels], [free_label, cleaned], show_progress="hidden")
            caption_btn.click(free_caption, free_pad, caption)
            question.submit(free_ask, [free_pad, question, answers], [answers, question])
            explain_btn.click(free_explain, free_pad, [heat, heat_note])

        with gr.Tab("🤖 The AI draws for you"):
            gr.Markdown("Type an animal or an object (in English or Vietnamese). CLIP searches 13,800 real hand drawings for the one that best matches your word, then redraws it stroke by stroke, in the order the person drew it.")
            last_draw = gr.State({})
            with gr.Row():
                ask = gr.Textbox(label="What should the AI draw?", placeholder="e.g. cat, bicycle, a motorcycle, con mèo", scale=3)
                draw_btn = gr.Button("✏️ Draw it", variant="primary", scale=1)
                again_btn = gr.Button("🔄 Draw another", scale=1)
            with gr.Row():
                drawn = gr.Image(label="The AI is drawing", height=440, elem_id="ai_draw")
                draw_note = gr.Markdown()
            first = gr.State(False)
            more = gr.State(True)
            for trigger in (draw_btn.click, ask.submit):
                trigger(ai_draw, [ask, first, last_draw], [drawn, draw_note, last_draw], show_progress="hidden")
            again_btn.click(ai_draw, [ask, more, last_draw], [drawn, draw_note, last_draw], show_progress="hidden")

        with gr.Tab("🎬 Watch the AI think"):
            gr.Markdown("Replay a real Quick, Draw! drawing in the order it was drawn, and watch CLIP change its mind.")
            with gr.Row():
                pick = gr.Dropdown([name(w) for w in sorted(VI, key=str.lower)], label="Pick a class (empty = random)")
                go = gr.Button("▶ Play", variant="primary")
            with gr.Row():
                frame = gr.Image(label="Strokes", height=360)
                with gr.Column():
                    replay_label = gr.Label(num_top_classes=5, label="CLIP guesses")
                    replay_note = gr.Markdown()
            go.click(replay, pick, [frame, replay_label, replay_note])
    demo.load(None, js=PICK_BRUSH)


def warm_up():
    """Load every model before the first player arrives."""
    blank = render([[[0, 255], [0, 255]]])
    game_guesser().guess(blank)
    drawing_index()
    vlm.captioner().caption([blank])
    vlm.vqa().answer(blank, "what is it?")
    vlm.matcher().heatmap(blank, "a drawing of a line")


def server():
    """The game page at /, its API at /api, the Gradio lab at /lab."""
    app = FastAPI(title="DoodleMind", docs_url=None, redoc_url=None)
    app.include_router(api)
    app.include_router(auth)
    app.include_router(rooms)
    demo.queue()
    app = gr.mount_gradio_app(app, demo, path="/lab", theme=THEME, css=CSS, footer_links=[])
    app.mount("/", StaticFiles(directory=WEB, html=True), name="web")

    @app.middleware("http")
    async def fresh_page(request, call_next):
        """The browser re-checks the game files each visit (a cheap 304 when unchanged),
        so players get an update as soon as it is saved."""
        response = await call_next(request)
        if not request.url.path.startswith(("/api", "/lab")):
            response.headers["Cache-Control"] = "no-cache"
        return response

    return app


def lan_ip():
    """This machine's address on the local network (no packet is sent)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


if __name__ == "__main__":
    import argparse

    import game

    parser = argparse.ArgumentParser(description="DoodleMind server")
    parser.add_argument("--lan", action="store_true", help="let phones and laptops on the same Wi-Fi play too")
    parser.add_argument("--port", type=int, default=7860)
    parser.add_argument("--keep-days", type=int, default=game.KEEP_DAYS, metavar="N",
                        help="delete players' drawings after N days (default %(default)s); 0 saves none")
    args = parser.parse_args()
    game.KEEP_DAYS = max(0, args.keep_days)
    with game.FILES:
        game.forget_old()
    warm_up()
    print(f"DoodleMind is ready: http://127.0.0.1:{args.port}  (lab: /lab)", flush=True)
    if args.lan:
        game.LAN_URL = f"http://{lan_ip()}:{args.port}"
        print(f"Friends on the same Wi-Fi: {game.LAN_URL}", flush=True)
    uvicorn.run(server(), host="0.0.0.0" if args.lan else "127.0.0.1", port=args.port, log_level="warning")
