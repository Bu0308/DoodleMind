# DoodleMind: review questions before the defence

Notes for the team to revise with. Every number below comes from `results/*.json` and matches the report.

## 1. General questions

**What does the project do, in one sentence?**
A drawing game: the player draws a word in 20 seconds, CLIP guesses after every stroke, and BLIP describes the drawing, answers questions and shows which strokes it looks at.

**Why not an image search app like last time?**
The feedback on the previous project was that it leaned too much on theory. This time every piece of theory serves an app that runs. Each decision in the app (difficulty levels, stroke width, prompts, number of examples) comes from a measured experiment.

**Is any model trained?**
No fine-tuning. CLIP and BLIP keep their pretrained weights. The only "learning" is averaging the vectors of a few example drawings (prototypes). That needs no gradients and runs in a few seconds.

**What is the data?**
Google's Quick, Draw! (CC BY 4.0): 345 classes, 40 drawings each, 13,800 drawings from 130 countries (92 from Vietnam). The first 10 drawings of each class are the examples (3,450 drawings). The other 30 are the test set (10,350 drawings). The test set is never used to pick parameters.

## 2. Parts A and B: the models

**How does CLIP work?**
CLIP has two separate encoders: a ViT-B/16 for images and a 12-layer Transformer for text. Each side projects to a 512-dimensional vector, then normalises it. Trained on 400 million image–caption pairs, CLIP learns to give matching pairs a high cosine and mismatched pairs a low one. The loss is a symmetric cross-entropy over the rows and columns of the similarity matrix, divided by a learned temperature τ (1/τ at most 100).

**How does CLIP classify without training (zero-shot)?**
Put the 345 class names into 5 prompts, for example "a doodle of a {}." or "a black and white sketch of a {}.". Encode the prompts with the text encoder, average and normalise them into a matrix W (345 × 512). A drawing x is classified with softmax(100 · W x). The text encoder "writes" the classifier.

**What is CLIP's connector?**
CLIP has no separate connector network. Two linear projections (768 → 512 for images, 512 → 512 for text) are the only bridge, and the two meet in the final dot product (late fusion). For comparison: BLIP-2 uses a Q-Former, and LLaVA uses an MLP projection that feeds image tokens into a large language model.

**How is BLIP different from CLIP?**
BLIP has cross-attention between text and image (intermediate fusion), so it can write captions (LM), answer questions (VQA) and judge whether an image and a sentence match (ITM). BLIP is slower: 0.47 s for a caption, while a CLIP guess takes 0.04 s. So CLIP guesses after every stroke, and BLIP only runs when a button is pressed.

**Where does the heatmap come from?**
Grad-CAM on cross-attention layer 8 of BLIP's ITM encoder. Take the attention from the word being explained to the image patches, multiply it by the gradient of the ITM score, keep the positive part, and lay it over the drawing.

**What is the modality gap and why does it matter?**
CLIP's image vectors and text vectors sit in different regions of the space. So you cannot add an example vector to a text vector. We add scores instead of vectors:
`logit = 100·cos(x, t_c) + α·100·cos(x, p_c)`.

## 3. Part C: the app

**How many modes does the app have?**
Four modes (in the Gradio version shown at the defence):
1. 20-second challenge: difficulty levels, scoring and a leaderboard.
2. Free drawing and ask the AI: guesses over custom labels (Vietnamese words work too), BLIP captions, BLIP answers, heatmap.
3. The AI draws for you: type an animal or a thing; CLIP finds the real drawing among 13,800 that best matches the text and redraws it stroke by stroke.
4. Watch the AI think: replay a real drawing in stroke order.

**Where do Easy, Medium and Hard come from?**
From the measured test accuracy of each class (experiment E3, with 10 examples):
- Easy: 60% and above (80 classes);
- Medium: 50% to 60% (44 classes);
- Hard: 40% to 50% (49 classes).

The scored modes use these 173 classes. The other 172 are left out: 40% is the lowest accuracy at which a good drawing is rarely missed, and four classes cannot be drawn sensibly (camouflage, animal migration, squiggle, line).

**How is the canvas image processed?**
1. Find the inked part.
2. Crop a square around the strokes.
3. Scale to 216 px and pad by 20 px to 256 px.
4. If the lines are too thin, thicken them with a MaxFilter to match the 6 px lines in the data.
5. Binarise to black strokes on white.

The goal is to make the canvas image look as much as possible like an image rendered from the data.

**How does "The AI draws for you" work? Does the AI create a new drawing?**
No. It is text-to-image retrieval (direction 3 of the brief). CLIP encodes the typed text with the 5 prompts into one text vector, then compares its cosine with the image vectors of the 13,800 drawings (computed when the app starts). If the text is one of the 345 classes, it only searches that class and takes the most "typical" drawing; an unknown phrase such as "a motorcycle" or "kitten" searches everything and lands on the closest meaning. The chosen drawing is a real one, so it can be redrawn in the player's own stroke order. Finally BLIP captions it as a check. Making a brand-new drawing would need an image generator (diffusion), not CLIP or BLIP.

## 4. Experiments: numbers to remember

| | Main result |
|---|---|
| E1: model and prompts | CLIP ViT-B/16 with the average of 5 prompts reaches 25.4% top-1 (47.4% top-5) over 345 classes; random guessing gives 0.3%. Bare labels reach 22.0%; "a photo of" does worse than "a drawing of". BLIP ITC reaches 22.7%; CLIP B/32 reaches 23.4%. |
| E2: how much must be drawn | The first half of a drawing is almost never guessed. The median first correct guess comes at 80% of the ink. 54.8% of drawings are right at some point while being drawn, while finished drawings are right only 43.1% of the time. |
| E3: learning from a few drawings | 10 examples plus text: 41.4% (top-5 69.7%). Examples only: 40.6%. One example (18.8%) is worse than text only (25.4%). α = 4 picked on the validation split. 291 classes improve, 36 get worse (swing set 0 → 70%, bicycle 83 → 53%). |
| E4: stroke width | 3 to 6 px works best (about 25.7%). 16 px drops to 17.2%. Inverted colours (white on black) reach 24.8%. |
| E5: BLIP | Captions contain the right class name 18.8% of the time; VQA answers 16.8%. Re-ranking CLIP's top 5 with BLIP ITM: 24.8%, against 24.9% for CLIP alone, so it does not help. 146/345 captions contain "white background". |
| E6: speed (M1) | CLIP guess 0.038 s; BLIP heatmap 0.153 s; answer 0.149 s; caption 0.467 s. |
| E7: test through the real interface | A script opens Chrome and redraws 60 drawings with the mouse. Through the app: 38.3%; direct rendering: 45.0%; both give the same first guess on 53.3% of drawings. The clean-up step costs under 1 point (simulated: 42.3% vs 42.9%). |

## 5. Hard questions the examiner may ask

**Why only 25%? Isn't that low?**
With 345 classes, random guessing gets 0.3%, so 25% is about 85 times chance. Top-5 is 47%. Quick, Draw! drawings are made in 20 seconds and many are hard even for people: CLIP gets 10.7% of the drawings that Google's own classifier failed on. Adding 10 examples raises it to 41.4%, still without training.

**Why not fine-tune for better accuracy?**
Fine-tuning would certainly score higher. But the goal is to show what a VLM can do out of the box, and keeping CLIP frozen means one vector space serves both guessing and text search. The report states this as a limitation and as future work.

**α = 4 sits at the edge of the tried range. Is it optimal?**
Not necessarily, and the report says so (section 5.4). Going from α = 2 (36.0%) to α = 4 (36.3%) adds only 0.3 points, so the curve is already almost flat.

**Why can't BLIP fix CLIP's mistakes?**
The right answer is in CLIP's top 5 46.8% of the time, but re-ranking with BLIP ITM only gets 24.8%. BLIP was trained on photos, so on simple drawings it makes the same mistakes as CLIP. The two-stage method that helped a lot on photos (+24 points in the previous project) does nothing for drawings. Lesson: the data domain matters more than model size.

**Why is it lower through the interface (38% vs 45%)?**
There are only 60 drawings, so each one is worth 1.7 points. The difference is 6 drawings lost and 2 gained. The clean-up step was checked separately on 690 drawings and costs under 1 point. The rest comes from the browser (mouse events, how the Sketchpad draws strokes) and chance. The two methods agree only 53% of the time because many drawings sit on the border between 2 or 3 classes. The first run gave 33.3% because of a bug in the test script: it read the result before the last stroke was processed. We fixed it and noted it in the report.

**Why is "a photo of" worse?**
That prompt tells the model to look for a photograph, while the input is a black-and-white line drawing. "a drawing of" or "a doodle of" fits the data better, about 3 points more.

**Do Vietnamese players draw differently?**
Not measured at scale: only 92 drawings in the data come from Vietnam. The report lists this as a limitation. The game saves drawings for 30 days (players can switch that off), so after enough play `plays.py` can measure it.

## 6. Demo: a 3-minute script

1. "20-second challenge" tab: pick Easy, press New round, draw (for example a cloud or the sun). Point at the top 5 changing with each stroke.
2. "Free drawing & ask the AI" tab: draw a cat. Press "Ask BLIP to describe it", ask "is it an animal?", press the heatmap for the word "cat".
3. "The AI draws for you" tab: type "con mèo", then "a motorcycle" (not one of the 345 classes) to show CLIP still finds a motorbike. Press "Draw another" to see the second-best match.
4. "Watch the AI think" tab: pick bicycle or cat to show the AI changing its mind stroke by stroke.

Start the app about 2 minutes before the defence:

```bash
.venv/bin/python app.py
```

Then open http://127.0.0.1:7860/lab for the Gradio version, or http://127.0.0.1:7860 for the game. No internet is needed, but keep the `~/.cache/huggingface` folder.
