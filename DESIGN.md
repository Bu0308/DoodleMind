# DoodleMind design

Decisions for the game page (`web/`). Change them here first, then in the code.

## Style

- Doodle: squared paper background, hand-drawn uneven borders (`--wob`), hard sticker shadow (`--pop`), handwritten fonts.
- Fonts: **Mali** for headings and numbers, **Patrick Hand** for text (both with Vietnamese). Stored in `web/fonts/` so the page works offline.
- Colours (`web/app.css`, `:root`):
  - `--primary` #e8590c: the DoodleMind orange (main button, timer, score bonus).
  - `--ai` #3b5bdb: blue ink, used only for the AI's words (thought bubble, quotes).
  - `--note` #fff3b0: the sticky note with the word to draw.
  - `--hl` #ffe08a: highlighter (active tab, selected tool).
  - `--ok` / `--bad`: right / wrong stamps.
- Icons: Lucide (`web/icons.js`, only the ones used).
- No dark mode.
- All text is Vietnamese. The word to draw is shown in English with Vietnamese in brackets, so children learn the English word.

## Screens (chosen layout "D")

- **Home**: a notebook with two pages.
  - Left page: name, personal best, "Chơi ngay" (or Space).
  - Right page: rules and leaderboard.
  - The four modes are tabs on the notebook's edge; under 900 px they move to a bottom bar.
- **Playing**: word card and timer on top, canvas on the left, the AI on the right.
  - There is no percentage table; instead a thought bubble and a robot.
  - On phones the robot sits beside the bubble above the canvas, and the whole screen fits without scrolling at 375 × 812.
- **Result**:
  - Left: the run's drawings, stretched to the height of the right column.
  - Right: result card (stamp, points, words solved, best streak, BLIP's caption of the fastest drawing, "Chơi lại") and the leaderboard.
  - The name is asked once on the home page, not again here.
- **Free drawing / AI draws / Replay**: canvas on the left. On the right, a compact robot plus panels. These modes show the percentages, because exploring the model is their point.

## The robot

One face for each moment; the numbers come from CLIP's first guess:

| Face | When | Bubble |
|---|---|---|
| cho | no ink yet | "Đang chờ bạn vẽ…" |
| boi-roi | first guess < 25 % | "Hmm… X à?" |
| nghi | < 50 % | "Hmm… X? Hay là Y nhỉ?" |
| sap-ra | ≥ 50 % | "À! Hình như là X…" |
| vui | right word (or ≥ 80 % in free drawing) | "X! Đúng chưa nè?" |
| buon | time up or skipped | "Chịu thua rồi…" |
| ngu | waking up | "Đang thức dậy…" |
| loi | network or model error | error text and "Thử lại" |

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

- **Free drawing** fits one screen: guesses, a "Hỏi thêm AI" panel (describe, where does the AI look, ask in English) and options folded away. The AI answers in its own bubble; the heatmap is a picture in the bubble, not on the canvas.
- **Accounts** are optional (`#/tai-khoan`). Without one, players type a name as before. With one, the name is theirs; a guest who types it gets a message with "Đăng nhập" and "Đổi tên".
- **Start of a run**: the first time, a three-line how-to over the canvas and "Sẵn sàng!"; then always a 3-2-1 countdown.
- **During a run**: a toast and fanfare when the score passes the player's record; a short vibration on phones for right and wrong.
- **Leaving a run** counts as ending it: the score is saved.
- **Result**: "Khoe điểm" shares on phones and copies on computers.
- **Leaderboard**: runs with 0 points are not listed; accounts carry a small person icon.
