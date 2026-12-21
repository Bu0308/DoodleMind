# DoodleMind: presentation script (English)

Deck: `Slides_DoodleMind_Short.pptx`. 12 slides + References + 1 backup slide.
Total: about 10.5 minutes of talk + 3 minutes of live demo.
Story: DoodleMind is a drawing game for children. They practise drawing and learn English words with an AI playmate, instead of passive screen time.

Speakers: **Bao** = slides 1–7 (introduction and theory), **Quan** = slides 8–12 (application, demo, results, conclusion).
Times in brackets are targets. Text in *[italics]* is what to do or point at, not what to say.

---

## Slide 1 · Title (Bao, 15 s)

Good morning, Dr. Huy, and good morning everyone.
We are Tran Quoc Bao and Le Minh Quan.
Our project is DoodleMind. It is about two vision-language models, CLIP and BLIP.
We did not only study them. We also built a drawing game with them, mainly for children: you draw, and the AI guesses what you are drawing.

## Slide 2 · Problem and Goal (Bao, 50 s)

CLIP was trained on 400 million photos with captions. It never saw a hand drawing.
So our question is simple: can it still recognise a drawing, if we only give it the name of the object?
We test this on 13,800 real drawings from Google's Quick, Draw! dataset, in 345 classes.
*[Point at the grid.]* Here you can see the AI guess while real drawings are replayed stroke by stroke. Green means right, red means wrong.
In our app, CLIP guesses after every stroke, and BLIP describes the drawing and answers questions.

*[Point at the green "Use case" line.]*
Why a drawing game? Many children spend hours on games that do not teach them anything. We wanted a game that is just as fun, but useful.
In DoodleMind, a child gets a word, draws it, and the AI tries to guess it. To win, the child has to draw clearly and quickly, so they practise observation and drawing.
Every word is shown in English, with the Vietnamese word next to it, for example "cat (con mèo)". So the child learns the English word together with the picture.
And the AI gives feedback right away, like a friend playing with them.

This also covers three directions of the assignment: image-text retrieval, image captioning and visual question answering.

## Slide 3 · Three Ways to Combine Image and Text (Bao, 40 s)

A vision-language model has to combine an image and a text. The question is where they meet.
In early fusion, the inputs are joined first and one model reads both.
In late fusion, each side has its own encoder, and we only compare the two vectors at the end. CLIP works like this. It is very fast, because the vectors can be computed once and stored.
In intermediate fusion, the text model looks at the image inside its layers, through cross-attention. BLIP works like this. It is slower, but it sees details and it can write text.

## Slide 4 · Vision Transformer (Bao, 40 s)

Both CLIP and BLIP read images with a Vision Transformer.
*[Point from left to right.]* The image is 224 by 224 pixels. It is cut into 14 by 14, so 196 patches of 16 by 16 pixels.
Each patch becomes a vector of 768 numbers, plus a position embedding. A special CLS token is added in front, so we have 197 tokens.
The Transformer has 12 layers of self-attention. This is the attention formula: each token compares itself with every other token and takes a weighted mix of them.
At the end, the output of the CLS token is the vector for the whole image.

## Slide 5 · CLIP: Training with Image-Text Pairs (Bao, 45 s)

CLIP was published by OpenAI in 2021.
It has two encoders: one for images and one for text. Both map into the same 512-dimensional space.
During training, a batch has N images and their N captions. CLIP computes the similarity of every image with every caption. That is this table.
The correct pairs are on the diagonal. The loss pushes the diagonal up and everything else down, in both directions: image to text, and text to image.
*[Point at the formula.]* This is that loss. The temperature tau is learned.
The important point: CLIP needs no class labels, only images and their captions from the web.

## Slide 6 · CLIP: Zero-Shot Classification (Bao, 45 s)

After training, CLIP can classify without any new training. This is called zero-shot.
We write each class name into sentences, for example "a doodle of a cat". We use 5 sentence templates per class.
The text encoder turns them into vectors, and we average them. So 345 classes give a 345 by 512 matrix.
For a drawing, we compute its image vector and pick the class with the highest similarity.
So in CLIP, the text side builds the classifier. To add a new class, we only add a new word.
We chose CLIP because it handles drawings well: on ImageNet-Sketch it reaches 60.2 percent, while a normal ResNet-101 trained on photos gets 25.2 percent.
Its limits: it is weak at counting and small details, and it cannot write text.

## Slide 7 · BLIP: Architecture and Training (Bao, 55 s)

BLIP was published by Salesforce in 2022. It can match, describe and answer.
It has one image encoder and one text network that works in three modes, each with its own loss.
First, ITC, image-text contrastive. This is the same idea as CLIP: align the image vector and the text vector.
Second, ITM, image-text matching. Here the text looks at the image through cross-attention, and the model says yes or no: does this caption match this image? It is trained with hard negatives, captions that are almost right.
Third, LM, language modeling. The decoder writes the caption word by word.
The three modes share most weights. Only the self-attention layer of the decoder is separate.
BLIP also cleans its own training data with CapFilt: a captioner writes new captions for web images, and a filter removes captions that do not match.
The total loss is simply the sum of the three.

## Slide 8 · Comparing CLIP and BLIP (Quan, 30 s)

*[Bao: "Now Quan will show you our application."]*

Thank you, Bao.
This table sums up the two models. CLIP uses late fusion, so it is very fast: 0.04 seconds per guess on our laptop. That is fast enough to guess after every stroke. But it can only choose from a list of words.
BLIP uses cross-attention. It is slower, about half a second for a caption, but it can write captions, answer questions and show where it looks.
So in our app, CLIP guesses and BLIP explains.

## Slide 9 · DoodleMind: System Overview (Quan, 45 s)

This is how the app works.
After every stroke, we clean the canvas: crop, centre and thicken the lines, so it looks like the dataset. CLIP turns it into a vector.
We compare it with two things for each class: the text vector from the 5 sentences, and a prototype, which is the average vector of 10 example drawings.
*[Point at the formula.]* We add the two scores, with weight alpha equal to 4. We add the scores, not the vectors, because image vectors and text vectors live in different areas of the space. This is called the modality gap.
BLIP runs only when the round ends or when the player asks.
The app has four modes: a 20-second challenge, free drawing where you can ask BLIP, an AI that draws any word you type, and a replay mode.
Let us show it live.

## Live demo (Quan draws, Bao explains, 3 min)

*[Switch to the browser: http://localhost:7860]*

Bao: "Imagine a child, about eight years old, playing this after school. Let us play the way they would."

1. **20-second challenge.** *[Tab "20-second challenge": level "Easy", press "▶ New round", draw the word.]*
   "The child gets a word in English, with the Vietnamese word below it, here *[read the card]*. They have 20 seconds.
   Look on the right: the AI guesses after every stroke and talks back, like a friend. If it guesses right quickly, the child gets more points. So the child learns to draw the important parts first.
   Every round goes to the leaderboard, so friends or classmates can play against each other."
2. **The AI draws for you.** *[Tab "The AI draws for you": type "con mèo", press "✏️ Draw it".]*
   "Now the other way round. The child does not know how to draw something, or does not know the English word. They type it in Vietnamese, for example 'con mèo'.
   CLIP compares the word with 13,800 real drawings and picks the best one. Then it draws it stroke by stroke, so the child can see how to draw it, and learns the word 'cat'."
   *[Type "a motorcycle".]* "This word is not one of the 345 classes, but CLIP still finds a motorbike, because it understands the meaning of the word."
3. **Free drawing and asking the AI.** *[Draw a cat, or copy the drawing the AI just made.]*
   "Now the child copies the drawing. BLIP describes it in an English sentence." *[Tab "Free drawing & ask the AI", sub-tab "BLIP describes": press "Ask BLIP to describe it".]*
   "The child can ask questions in English, which is also English practice." *[Sub-tab "Ask BLIP": type "is it an animal?" and press Enter.]*
   "And this heatmap shows which strokes the AI looked at." *[Sub-tab "Why this guess?": press "Show where BLIP looks".]*
4. **Replay** *(skip if time is short)*. *[Tab "Watch the AI think": pick "bicycle (xe đạp)", press "▶ Play".]* "Here we replay a real drawing and watch the AI change its mind."

Bao: "So in three minutes, the child has drawn, learned a few English words, and practised asking questions in English."

*[Back to the slides.]*

## Slide 10 · Result 1: Recognition Accuracy (Quan, 40 s)

Now the numbers. We tested on 10,350 drawings that the model never used, in 345 classes. Random guessing would give 0.3 percent.
With text only, zero-shot, CLIP gets 25.4 percent right at the first guess. That is about 80 times better than chance, with no training at all.
When we add 10 example drawings per class as prototypes, top-1 goes up to 41.4 percent, and top-5 to almost 70 percent.
The green line is always above the orange line, so the text still helps even when we have examples. This is the setting our game uses.

## Slide 11 · Result 2: BLIP on Sketches and Testing in the App (Quan, 45 s)

Next, BLIP. On 345 drawings, BLIP's caption names the correct object for 18.8 percent, and its answer to "what is this?" for 16.8 percent.
The heatmaps look sensible, for example it looks at the ears of the cat.
We also tried to let BLIP re-rank CLIP's top 5 guesses, but it did not help: 24.8 percent against 24.9 for CLIP alone. So BLIP is useful to explain, not to guess.
Finally, we tested the real app. A script drew 60 drawings with the mouse in Chrome. Through the app, 38.3 percent were right. The same drawings rendered directly gave 45.0 percent. With only 60 drawings, part of this gap is chance, and our offline check shows the clean-up step itself costs less than one point.
Each guess takes 0.04 seconds on an 8 GB MacBook.

## Slide 12 · Conclusion (Quan, 40 s)

To conclude.
First, a vision-language model is a classifier you can write in words. CLIP recognises 345 kinds of drawings it never saw, just from their names.
Second, the domain matters more than the model size. CLIP is very good on photos, but on doodles it gets about one in four.
Third, a few example drawings help more than clever prompts.
And every setting in our app comes from an experiment.
Next, we would like BLIP to ask yes-or-no questions to help guessing, use the stroke order to guess earlier, collect drawings from Vietnamese players, and test the game with children in a real class.
We hope DoodleMind shows that AI can make screen time more useful: children draw, learn English, and have fun at the same time.
Thank you for listening. We are happy to answer your questions.

---

## Backup slides (only if asked)

**References.** Do not present. Leave it on screen during questions.

**Backup: Guessing While the User Draws.** If asked "how early can the AI guess?":
We cut real drawings at 10, 20, up to 100 percent of the ink. In the first half, the strokes fit too many objects, so the model is almost never right. Half of the drawings need about 80 percent of the ink before the first right guess. But the game stops at the first right guess, so 54.8 percent of drawings are right at some point, more than the 43.1 percent for finished drawings.

---

## Short answers for likely questions

**Where is the "language" in your project?**
In CLIP, the classifier is made of text: each class is a sentence like "a doodle of a cat", turned into a vector. Without the text side, CLIP cannot guess anything. In BLIP, the output is language: captions and answers. And in "AI draws for you", the user's word is used to search images.

**Does the AI really draw?**
No. It finds the real drawing that best matches the word, using CLIP's text and image vectors. This is text-to-image retrieval. Generating a new drawing would need a generative model such as a diffusion model, which is not CLIP or BLIP.

**Why not fine-tune CLIP to get higher accuracy?**
Fine-tuning would surely give higher accuracy. But we wanted to show what the models can do as they are, and keeping CLIP frozen means the same vectors work for guessing, searching and adding new words. Fine-tuning is in our future work.

**Why is the accuracy only about 40 percent?**
There are 345 classes, the drawings are very rough, and many are drawn in a few seconds. Even top-5 is almost 70 percent, and random guessing is 0.3 percent.

**How does it help children? Did you test it with children?**
The game asks them to draw a word clearly in 20 seconds, which trains observation and drawing. Every word appears in Vietnamese and English, and the AI-draws mode and BLIP's English captions and answers add more English practice. We have not tested it with children yet: our tests used real drawings from the dataset and our own drawings. A test with a class of children is our next step. *(Be honest here: do not claim it is proven to develop the brain.)*

**Can it understand Vietnamese?**
CLIP only understands English. The app translates the 345 Vietnamese names to English before using the model. Vietnamese is only used for display.

**What is the modality gap?**
Image vectors and text vectors of CLIP stay in two separate areas of the shared space. So averaging an image vector with a text vector does not work well. That is why we add the two similarity scores instead.
