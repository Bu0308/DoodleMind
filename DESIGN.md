# DoodleMind design

Decisions for the game page (`web/`). Change them here first, then in the code.

## Style

- Doodle: squared paper background, hand-drawn uneven borders (`--wob`), hard sticker shadow (`--pop`), handwritten fonts.
- Fonts: **Mali** for headings and numbers, **Patrick Hand** for text (both also cover Vietnamese). Stored in `web/fonts/` so the page works offline.
- Colours (`web/app.css`, `:root`):
  - `--primary` #e8590c: the DoodleMind orange (main button, timer, score bonus).
  - `--ai` #3b5bdb: blue ink, used only for the AI's words (thought bubble, quotes).
  - `--note` #fff3b0: the sticky note with the word to draw.
  - `--hl` #ffe08a: highlighter (active tab, selected tool).
  - `--ok` / `--bad`: right / wrong stamps.
- Icons: Lucide (`web/icons.js`, only the ones used).
- Logo: an orange robot with a light-bulb idea. `figures/logo.png` is the full logo (README), `web/mark.png` the robot head in the top bar, `web/icon-192.png` and `web/icon-512.png` the app icons.
- No dark mode.
- All text is English. The game still accepts Vietnamese words where players type (AI draws, the label list in Free draw).

## Screens (chosen layout "D")

- **Home**: a notebook with two pages.
  - Left page: name, "Play now" (or Space) right under it, then personal best and the account line. The button must be in sight on a 360 × 640 phone.
  - Right page: rules and leaderboard.
  - The seven modes are tabs on the notebook's edge; under 900 px they move to a bottom bar.
- **Playing**: word card and timer on top, canvas on the left, the AI on the right.
  - There is no percentage table; instead a thought bubble and a robot.
  - On phones the robot sits beside the bubble above the canvas, and the whole screen fits without scrolling from 360 × 640 up.
  - Phones on their side: canvas on the left with the tools beside it; word, clock and robot on the right; no top bar while playing.
  - Tablets upright: the canvas shrinks to leave room for the word, the robot and the tools.
- **Result**:
  - Left: the run's drawings, stretched to the height of the right column.
  - Right: result card (stamp, points, words solved, best streak, BLIP's caption of the fastest drawing, "Play again") and the leaderboard.
  - The name is asked once on the home page, not again here.
- **Free drawing / AI draws / Replay**: canvas on the left. On the right, a compact robot plus panels. These modes show the percentages, because exploring the model is their point.

## The robot

Drawn like the logo, with a brush pen and a marker (`web/robots.js`): an ink line that swells, thins and never runs quite straight, colour that sits a little beside the line, a big tilted head on a small body, solid oval eyes close together. Nothing is symmetrical, and each mode has its own build, not a recoloured copy:

| Mode | Robot | Its own movement |
|---|---|---|
| Challenge | orange, the robot of the logo, with a stopwatch | the stopwatch rattles |
| Daily | a yellow sun with a calendar page | the rays turn |
| Levels | tall and red, with a flag and a star | the flag flutters |
| Class room | a wide teal teacher with glasses, bow tie and megaphone | shouts through the megaphone |
| Free draw | a round blue one with a spring and a crayon | the spring boings |
| AI draws | a green painter with a beret and a brush | paints, tips the beret |
| AI thinks | a purple television with a magnifying glass | lifts the glass to its eye |

The robot stands still and pays attention; it does not bounce on its own. Its eyes follow the pointer, the finger, the pen and the field being typed in, and it blinks. On the menu pages it answers what the player does (`chatty()` in `app.js`): pointing at a locked level makes it shake its head, typing a name makes it wave, typing a password makes it shut its eyes, each avatar gets its own remark. A remark goes away after about 3 seconds, and during a game the bubble belongs to the guesses. With "reduce motion" on, only the face and the words change.

## Avatars

Class room players pick one of twelve doodles (cat, bear, frog, bunny, penguin, octopus, ghost, cactus, mushroom, robot, dinosaur, strawberry), drawn with the same pen. A new player starts with a random one; the choice stays on the device. Avatars show in the lobby, in the live scores and on the podium at the end. Two players may pick the same one: the name tells them apart.

One face for each moment (the face names are the code's keys); the numbers come from CLIP's first guess, after `calm()` in `doodle.py` has made its percentages honest:

| Face | When | Bubble |
|---|---|---|
| chao | a menu page opens, someone joins the room | "Hi! Draw anything…" |
| cho | no ink yet | "Waiting for you to draw…" |
| boi-roi | first guess < 25 % | "Hmm… X?" |
| nghi | < 50 %, or sure of a wrong word in a game | "Hmm… X? Or maybe Y?", "Is it X? If not, show me more!" |
| sap-ra | the right word is in the top 5 but does not count yet; ≥ 50 % in free drawing | "Getting warm!", "Oh! Looks like X…" |
| vui | right word (or ≥ 80 % in free drawing) | "X! Did I get it?" |
| buon | time up or skipped | "I give up…" |
| ngu | waking up | "Waking up…" |
| loi | network or model error | error text and "Try again" |

## Game rules ("why it is fun")

Inspired by one-button arcade games: start in one tap, short rounds, a single number to beat, instant retry, and fast, funny failure.

- 3 hearts. Time up or skip: lose a heart and the streak.
- The clock: 20 s, minus 1 s per solved word, minimum 10 s.
- Words get harder: words 1–3 are Easy; 4–6 half Easy, half Medium; 7–10 mostly Medium; from 11, 30 % Hard.
- Points: 10 + 90 × share of time left, times the streak bonus (x1, x1.5, x2, x2.5, x3 every 3 words in a row).
- Leaderboard: best run per name.
- Sound: short synthesised blips. Mute button in the top bar.
- Keys: Space to start or replay, Z to undo.

## Added after the first build

- **Free drawing** fits one screen: guesses, an "Ask the AI" panel (describe, where does the AI look, ask in English) and options folded away. The AI answers in its own bubble; the heatmap is a picture in the bubble, not on the canvas.
- **Accounts** are optional (`#/account`). Without one, players type a name as before. With one, the name is theirs; a guest who types it gets a message with "Sign in" and "Change name".
- **Start of a run**: the first time, a three-line how-to over the canvas and "Ready!"; then always a 3-2-1 countdown.
- **During a run**: a toast and fanfare when the score passes the player's record; a short vibration on phones for right and wrong.
- **Leaving a run** counts as ending it: the score is saved.
- **Result**: "Share score" shares on phones and copies on computers.
- **When something fails**: the sad robot says what happened and offers "Try again", on every page that loads data.
- **Saving drawings**: one checkbox with the whole notice as its label, below the main button so it never pushes that button out of sight.
- **Leaderboard**: runs with 0 points are not listed; accounts carry a small person icon.

## Daily, levels, class room and badges

- **Top bar**: the four ways to play (Challenge, Daily, Levels, Room), a dashed line, then the three ways to explore the AI. Badges sit behind an award icon next to the sound button. On phones the top bar keeps only the four ways to play; the home page's bottom bar has all seven.
- **Daily and levels** reuse the playing screen. Without hearts, the row under the word card shows one dot per word: green when guessed, red when missed, yellow for the current word. Skip costs nothing there. A daily run that was left shows "Go on with word 4" on the daily page; the clock of an open word does not stop.
- **Fair judging**: when CLIP's second or third guess counts, the bubble says "Close enough!" and which guess it was. When the word is in the top 5 but does not count yet, the robot leans in and says "Getting warm!".
- **Levels**: 50 levels in five worlds of ten, each world under its own heading with its star count. Cards show the number, stars and "Easy words · 21 s"; locked levels are dashed, faded and show a lock. The next level to play has a dashed outline, and the page scrolls to it. On phones the cards drop the text and fit five to a row.
- **Class room**: the join form and the host form sit side by side. In the lobby the canvas shows the room code in large letters and the join address, so a teacher can put it on the projector. The right column lists players with a crown for the host, a tick and the time for those who finished, "away" for those who are gone, and the host's "Next word" or "End this word" button. A host who only runs the room sees the word in large letters on the canvas, for the projector, and is listed last without points.
- **Result**: the stamp changes by mode ("Daily done!", "Level 2 passed!"), levels show stars and a "Level 3" button, and new badges appear as chips and a toast. A guest who passes a level gets a name field and "Save and play level 2" instead.

## Landing page (`site/`)

- A separate static page for GitHub Pages; the game's own home stays as it is. English, for teachers and students first, then course reviewers; desktop first (projector), phones too.
- Same brand: paper #fbf7ee, ink #2b2b2b, button orange #cc4a0b, Mali for headings and Patrick Hand for text (Google Fonts), the robot head `mark.png` as the logo.
- Every picture is a real screenshot from `figures/`, cropped and saved as WebP in `site/img/`.
- The hero has a greeter: the blue Free draw robot of `web/robots.js` with the greeting face, pasted as inline SVG. It waves when it comes into view, on hover and on a click (a click also changes its words); its eyes follow the pointer. Beside the window on desktops, on its top edge below 1024px. No waving under reduced motion.
- The three steps are one row each, with the game screen up to 850px wide and never cropped: the same cat from the first line to the right guess. Phones get their own upright pictures (`round-N-phone.webp`), so the game text stays readable.
- Sections: hero, one round in three steps, seven modes as tabs, class room, the two models (dark section), how to run it, close. "Get the game" points to the run section until there is an online version.
