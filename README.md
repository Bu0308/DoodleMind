<p align="center"><img src="figures/logo.png" alt="DoodleMind logo: an orange robot with a light-bulb idea" width="300"></p>

# DoodleMind

**Draw it. I'll guess it!**

A drawing game where an AI does the guessing. You sketch an English word, **CLIP** guesses again after every stroke, and **BLIP** describes your drawing, answers questions about it and shows where it is looking.
It runs fully on your own machine, with no internet needed, and friends can play from their phones over Wi-Fi.

![CLIP guesses after every stroke while the robot thinks out loud](figures/web_solved.png)

| Home | End of a run | On a phone |
|---|---|---|
| ![Home page laid out like a notebook](figures/web_home.png) | ![Result screen](figures/web_result.png) | ![Playing on a phone](figures/web_phone.png) |

| Daily challenge | Levels | Class room |
|---|---|---|
| ![The same 10 words for everyone today, with today's board](figures/web_daily.png) | ![Fifty levels in five worlds, with stars and locks](figures/web_levels.png) | ![A class drawing the same word, with live scores](figures/web_room.png) |

| Room lobby | Level passed | Badges |
|---|---|---|
| ![The room code shown large for a projector](figures/web_room_lobby.png) | ![Result of a level with stars](figures/web_level_result.png) | ![Badges earned and still locked](figures/web_badges.png) |

## Run it

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python download.py       # models (~2 GB) and 13,800 Quick, Draw! drawings (7 MB)
.venv/bin/python app.py            # open http://127.0.0.1:7860
.venv/bin/python app.py --lan      # let phones and laptops on the same Wi-Fi join
```

With `--lan` the server prints an address for your friends (for example `http://192.168.2.37:7860`), and the home page shows it too. Everyone shares one leaderboard. Without `--lan` phones cannot join, and the class room says so.
On the first start the app computes features for the 3,450 example drawings (about a minute) and caches them in `data/examples.pt`.

## Challenge rules

Inspired by one-button games: start right away, short runs, one number to beat, and an instant restart when you lose.

- You have **3 hearts**. For each word, CLIP must recognise your drawing before time runs out.
- Running out of time or pressing Skip costs 1 heart and breaks your streak. No hearts left ends the run.
- The clock starts at 20 seconds and loses 1 second for every word solved, down to 10 seconds.
- Easy words come first, then harder ones. Difficulty comes from CLIP's measured accuracy on each word (`results/per_class.json`).
- Only words CLIP gets right at least 40 % of the time are played (173 of 345), so a good drawing is rarely missed. Easy words have 60 % or more, Medium 50–60 %, Hard 40–50 %.
- Easy words need CLIP's first guess. A Medium word also counts as CLIP's second guess and a Hard word as its third, as long as CLIP gives it at least 15 %. When the word is in CLIP's top 5 but does not count yet, the robot says "Getting warm".
- The AI looks after every stroke, during a long stroke, and once more when time runs out. What counts is when your drawing reached the server, so a busy AI never costs you a heart or points.
- Points per word = 10 + 90 × the share of time left, multiplied by your streak: x1, x1.5 after 3 words, x2 after 6, up to x3.
- The leaderboard keeps each player's best run. The server keeps the clock and works out the points, so a page cannot change them. It cannot check who made a drawing, or how.

## More ways to play

- **Daily challenge** (`#/daily`): the same 10 words for everyone today, picked from the date (4 Easy, 4 Medium, 2 Hard). 20 seconds each, no hearts. Only a player's first try counts on today's board. Closing the page does not end it: the same browser (or account) can go on until midnight, but the clock of an open word keeps running.
- **Levels** (`#/levels`): 50 levels of 5 words in five worlds of ten: Warm-up, Getting going, Steady hand, Tricky and Master. Get 3 words to pass and open the next level; 4 words give 2 stars, all 5 give 3. The clock goes from 22 seconds at level 1 down to 10 seconds at level 50, and the words move from all easy, through medium, to all hard. Progress is saved for named players and accounts; a guest who passes a level can type a name there and keep the stars.
- **Class room** (`#/room`): a host creates a room and shows its 4-letter code; players join from their own phones or laptops. Everyone draws the same word at the same time for 30 seconds; faster drawings score more. Each player picks an avatar, which shows in the lobby, the scores and on the podium. The host starts each word and can end it early, and the room shows who has finished. A teacher can tick "I only run the room" to host without drawing. If the host's page is gone for 10 seconds, another player can go on; a player who closed the page gets the same seat and points back by joining with the same name.
- **Badges** (`#/badges`): 14 badges for things like a first game, a streak of 6, a drawing guessed in under 3 seconds, three daily challenges, passing level 10, 25 or all 50, or winning a class room.

Seven modes, each with its own robot. Its face follows how confident CLIP is, and on the menus it reacts to what you point at, type and pick:

| Mode | What you do | Model |
|---|---|---|
| Challenge | Draw word after word, 3 hearts, scored | CLIP classifying 345 classes |
| Daily | The same 10 words for everyone today | CLIP |
| Levels | 50 levels of 5 words in five worlds, stars to collect | CLIP |
| Class room | A whole class draws the same word at once | CLIP |
| Free draw | Draw anything and ask the AI about it | CLIP, plus BLIP for captions, questions and the heatmap |
| AI draws | Type a word; the AI finds the best match among 13,800 drawings and redraws it stroke by stroke | CLIP text-to-image search |
| AI thinks | Replay a real drawing and watch CLIP change its mind stroke by stroke | CLIP |

Accounts are optional: anyone can type a name and play; an account keeps that name and its best score yours.

## The two AI models and how they were improved

Neither model is **retrained** (no fine-tuning). Every gain comes from how data goes in and how results are read out, so the app runs on a laptop.
The numbers below are measured on the 345 Quick, Draw! classes, with a test set kept apart from the example drawings (`evaluate.py`, results in `results/`).

### CLIP: from 22.0% to 41.4% right on the first guess

| Step | Change | Top-1 | Top-5 |
|---|---|---|---|
| Baseline | CLIP ViT-B/16, label is just the class name (`"cat"`) | 22.0% | 40.8% |
| 1. Prompt | `"a drawing of a cat."` instead of `"cat"` | 25.2% | 46.9% |
| 2. Prompt ensemble | Average of 5 sketch-style prompts (drawing, sketch, doodle, line drawing, child's drawing) | 25.4% | 47.4% |
| 3. Example drawings | 10 example drawings per class as image-side prototypes, added to the text score; weight α = 4 picked on a validation split | **41.4%** | **69.7%** |

![Accuracy by number of example drawings per class](figures/fewshot_chart.png)

- **Model choice**: ViT-B/16 beats ViT-B/32 by about 2 points (25.4% vs 23.4%) and still guesses in about 40 ms on Apple silicon (MPS, half precision).
- **Example drawings are the biggest gain**: +16 points top-1. Examples alone (no text) reach 40.6%; both together reach 41.4%. Just 2 drawings per class already give 31.1%.
- **Canvas clean-up**: the player's drawing is cropped to the ink, centred and scaled to 256 px like the Quick, Draw! data, and very thin lines are thickened. The stroke-width experiment shows 3–6 px lines work best (25.7%), while 16 px lines drop to 17.2%, so the app fixes the pen size and adjusts line width itself.
- **Early guesses**: with 80% of the strokes drawn, the version with example drawings is already right 29.1% of the time, almost twice the text-only version (17.6%). This is what makes the game fun, because CLIP has to get it before the clock runs out.

![Accuracy on partly finished drawings](figures/early_chart.png)

**End-to-end test in a real browser** (`e2e.py`): 60 real drawings are redrawn stroke by stroke on the app's canvas in Chrome. CLIP is right 38.3% of the time through the app, against 45.0% when given the original drawing directly; the gap comes from the trip through the canvas.

**Honest percentages** (`evaluate.py calibration`): adding the example drawings makes CLIP's own percentages far too high. Dividing the scores by 3.3 before the softmax fixes that without changing the order of the guesses. The divisor is picked on one half of the test drawings; on the other half:

| The AI says | Right before | Right after |
|---|---|---|
| over 80% | 56% | 83% |
| 50–80% | 25% | 57% |
| 25–50% | 15% | 43% |

Players see the honest numbers, and the robot's faces follow them. The rules for Medium and Hard words still use CLIP's raw 15%.

### BLIP: for explaining, not for scoring

BLIP (base, Salesforce) does three things in Free draw: it captions the drawing, answers English questions, and draws an **attention heatmap**.

| Use | Measured | Note |
|---|---|---|
| Caption, prompt `"a picture of"` | 18.6% of captions name the right object | |
| Caption, prompt `"a drawing of"` | 18.8% | Slightly better, so the app uses this prompt |
| Asking "what is this a drawing of?" | 16.8% name the right object | |
| BLIP re-ranking CLIP's top 5 | 24.8% (CLIP alone 24.9%) | No gain, so the game scores with CLIP only |

- **Attention heatmap**: the gradient of BLIP's image-text matching (ITM) score with respect to cross-attention layer 8 (Grad-CAM). Warm spots are where BLIP looks when it reads the class CLIP guessed.
- **Caption of your fastest drawing**: at the end of a run, BLIP describes the drawing the AI got fastest, so each run ends on a fun line.
- Speed: caption 0.47 s, answer 0.15 s, heatmap 0.15 s.

BLIP was trained on photos, so it reads black-and-white line drawings much worse than CLIP. It therefore explains and chats, while CLIP does the guessing that counts for points.

![BLIP captions and heatmaps](figures/heatmaps_sketch.png)

### Server performance

Measured on a MacBook (MPS): one player's guess takes about 45 ms; with 16 people drawing at once each guess takes about 0.6 s, about 27 guesses per second in total.
Batching several drawings into one CLIP call was tried but was not faster, because the GPU is already busy, so the app keeps one guess per call for simplicity.

## Experiments

```bash
.venv/bin/python evaluate.py models style fewshot early blip speed calibration   # writes results/*.json
.venv/bin/python figures.py                                          # writes figures/*.png
.venv/bin/python plays.py                                            # stats on saved runs
.venv/bin/python app.py &   # then in another terminal:
uv run --with playwright python e2e.py 60 && .venv/bin/python e2e_score.py
```

## Players' data

Everything stays on the computer that runs the game, and Gradio's usage statistics are switched off.

- Each drawing is saved in `data/plays/` with the player's name, as a test set for `plays.py`, and deleted after 30 days. `app.py --keep-days 7` changes that, `--keep-days 0` saves no drawings at all.
- Players can untick "Save my drawings" on the home, daily, levels and class room pages. Names, scores, stars and badges are kept either way.
- Passwords are stored as hashes, but the page sends them over the Wi-Fi without encryption, so nobody should reuse one from elsewhere. After 5 wrong passwords for a name, a device waits up to 5 minutes.

## Tests

```bash
.venv/bin/python -m unittest discover tests            # rules, levels and class rooms, about 2 seconds
uv run --with playwright python tests/browser.py       # the pages in Google Chrome, about 2 minutes
```

Both use a scripted AI, so they need no models, and they write only to temporary folders, never to `data/`.

## Source

| File | Contents |
|---|---|
| `doodle.py` | stroke rendering, canvas clean-up, the CLIP guesser (prompts + example drawings) |
| `vlm.py` | CLIP and BLIP wrappers, Grad-CAM heatmap |
| `game.py` | game rules, scoring, leaderboard, daily challenge, levels, JSON API |
| `rooms.py` | class rooms: codes, rounds, live scores |
| `badges.py` | player stats and badges |
| `auth.py` | optional accounts: sign up, sign in, reserved names |
| `app.py` | server: the game at `/`, the API at `/api`, the older Gradio UI at `/lab` |
| `web/` | the game page: HTML, hand-drawn CSS, JavaScript, bundled fonts, icons and logo |
| `evaluate.py`, `figures.py` | experiments E1–E6 and charts |
| `e2e.py`, `e2e_score.py` | E7: draw real drawings on the canvas in Chrome and score them |
| `tests/` | automatic tests of the rules, class rooms and pages |
| `docs/build/` | sources of the report and slides |
| `docs/REVIEW_QA.md` | questions and answers for the project defence |
| `DESIGN.md` | interface decisions: colours, fonts, logo, robots, game rules |

Data: Google's [Quick, Draw!](https://github.com/googlecreativelab/quickdraw-dataset), CC BY 4.0.
Models: OpenAI's [CLIP ViT-B/16](https://huggingface.co/openai/clip-vit-base-patch16); Salesforce's [BLIP](https://huggingface.co/Salesforce/blip-image-captioning-base) captioning, VQA and ITM.
