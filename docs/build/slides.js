// Build the presentation. Numbers are read from results/*.json, so the slides match the report.
const NM = "/Users/apple/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/";
const SK = process.env.SKILL;
const P = require(NM + "pptxgenjs"), fs = require("fs"), path = require("path");
const { applyTheme } = require(SK + "/scripts/apply_theme.js");
const ROOT = path.resolve(__dirname, "../.."), FIG = ROOT + "/figures/";
const R = n => JSON.parse(fs.readFileSync(`${ROOT}/results/${n}.json`, "utf8"));
const [models, early, few, style, blip, speed, e2e] = ["models", "early", "fewshot", "style", "blip", "speed", "e2e"].map(R);
const b16 = models["CLIP ViT-B/16"]["ensemble of 5 sketch prompts"];
const ten = few.by_shots["10"]["text + examples"], zero = few.by_shots["0"]["text only (zero-shot)"];
const f1 = v => v.toFixed(1) + "%";

const THEME = { name: "DoodleMind", headFontFace: "Arial", bodyFontFace: "Arial", colors: { dk1: "1F2933", lt1: "FFFFFF", dk2: "7C2D12", lt2: "FFF7ED", accent1: "EA580C", accent2: "0D9488", accent3: "7C5CD6", accent4: "6B7280", accent5: "15803D", accent6: "B91C1C", hlink: "EA580C", folHlink: "7C5CD6" } };
const p = new P(); p.layout = "LAYOUT_WIDE"; p.title = "DoodleMind: Vision-Language Models at Play"; p.author = "Tran Quoc Bao, Le Minh Quan";
p.theme = { headFontFace: "Arial", bodyFontFace: "Arial" };
const C = p.SchemeColor;
const ttl = (color, y, h, sz) => ({ placeholder: { options: { name: "title", type: "title", x: .6, y, w: 12.1, h, fontSize: sz, bold: true, color, align: "left", valign: "middle", margin: 0 }, text: "" } });
p.defineSlideMaster({ title: "Cover", background: { color: C.text2 }, objects: [ttl(C.background1, 1.9, 2.1, 44), { placeholder: { options: { name: "body", type: "body", x: .6, y: 4.2, w: 12.1, h: 2.2, fontSize: 20, color: C.background2, align: "left", valign: "top", margin: 0 }, text: "" } }] });
p.defineSlideMaster({ title: "Content", background: { color: C.background1 }, objects: [ttl(C.text1, .4, .9, 32)], slideNumber: { x: 12.2, y: 6.95, w: .6, h: .3, fontSize: 11, color: C.accent4, align: "right" } });
let sec;
const slide = (title, notes) => { const s = p.addSlide({ masterName: "Content", sectionTitle: sec }); s.addText(title, { placeholder: "title" }); s.addNotes(notes); return s; };
const section = t => { p.addSection({ title: t }); sec = t; };
const size = f => { const b = fs.readFileSync(FIG + f + ".png"); return [b.readUInt32BE(16), b.readUInt32BE(20)]; };
const img = (s, f, x, y, w, h, alt) => { const [a, b] = size(f), k = Math.min(w / a, h / b); s.addImage({ path: FIG + f + ".png", x: x + (w - a * k) / 2, y: y + (h - b * k) / 2, w: a * k, h: b * k, altText: alt }); };
const txt = (s, t, x, y, w, h, o = {}) => s.addText(t, { x, y, w, h, fontSize: 18, color: C.text1, margin: 0, valign: "top", isTextBox: true, ...o });
const list = (s, items, x, y, w, h, o = {}) => txt(s, items.map((t, i) => ({ text: t, options: { bullet: { indent: 18 }, breakLine: i < items.length - 1 } })), x, y, w, h, { paraSpaceAfter: 10, ...o });
const table = (s, rows, x, y, w, colW, rowH, fs_ = 16) => s.addTable(rows.map((r, i) => r.map((c, j) => ({ text: String(c), options: { bold: i === 0 || j === 0, color: i === 0 ? C.background1 : C.text1, fill: { color: i === 0 ? C.accent1 : i % 2 ? C.background1 : C.background2 }, valign: "middle", margin: [.04, .12, .04, .12] } }))), { x, y, w, colW, rowH, fontSize: fs_, border: { type: "solid", pt: .75, color: "D1D5DB" } });
const big = (s, number, label, x, y, w, color = C.accent1) => txt(s, [{ text: number, options: { fontSize: 40, bold: true, color, breakLine: true } }, { text: label, options: { fontSize: 15, color: C.text1 } }], x, y, w, 1.4);

section("Introduction");
{ const s = p.addSlide({ masterName: "Cover", sectionTitle: sec });
  s.addText("DoodleMind: vẽ đi, AI đoán", { placeholder: "title" });
  s.addText([{ text: "Vision-Language Models at play, with CLIP and BLIP", options: { breakLine: true } }, { text: " ", options: { breakLine: true } }, { text: "Tran Quoc Bao 523K0033, Le Minh Quan 523K0049", options: { fontSize: 16, breakLine: true } }, { text: "Instructor: Dr. Pham Van Huy", options: { fontSize: 16 } }], { placeholder: "body" });
  s.addNotes("Good morning, professor and everyone. Instead of only explaining vision-language models, we built a game with them. You draw, and the AI guesses what you draw while you are still drawing. Later in the talk you can try it yourselves. (20 seconds)"); }
{ const s = slide("Can an AI recognise a doodle it has never been trained on?", "A child recognises a cat from three lines. A normal image classifier cannot, unless someone labels thousands of drawings. CLIP has learned from 400 million images with captions. In theory it can recognise a drawing just from the word cat. We tested this on real drawings that people made in 20 seconds, and we turned the test into a game. Here you see the AI changing its mind while a real drawing is replayed stroke by stroke. Green means right, red means wrong. (45 seconds)");
  img(s, "filmstrip", 6.4, 1.3, 6.4, 5.7, "Four drawings replayed stroke by stroke with CLIP's guesses");
  list(s, ["No drawing data, no training: only the word", "13,800 real drawings, 345 classes, from Quick, Draw!", "CLIP guesses after every stroke", "BLIP describes, answers and explains"], .6, 1.6, 5.5, 3.4, { fontSize: 20 });
  txt(s, "Six questions, seven experiments, one game.", .6, 5.4, 5.5, .8, { fontSize: 20, bold: true, color: C.accent1 }); }

section("Part A: Overview");
{ const s = slide("Multi-modal models: where do image and text meet?", "A modality is one type of data. The key design question is when image and text meet. Late fusion, used by CLIP, compares only two final vectors. That is fast enough to run after every stroke. Intermediate fusion, used by BLIP, lets every word look at every image patch with cross-attention. That is slower but can point at details. Our game uses both, each for what it does best. (45 seconds)");
  img(s, "fusion", .6, 1.5, 12.1, 3.9, "Early, late and intermediate fusion");
  txt(s, "Inputs are joined first", .6, 5.75, 3.8, .9, { align: "center" }); txt(s, "Fast. CLIP guesses with this", 4.75, 5.75, 3.8, .9, { align: "center", bold: true, color: C.accent2 }); txt(s, "Precise. BLIP explains with this", 8.9, 5.75, 3.8, .9, { align: "center", bold: true, color: C.accent3 }); }
{ const s = slide("Two models, two jobs in the game", "CLIP has two separate encoders and a contrastive loss. It cannot write, but it is very fast, because the class vectors are stored. BLIP has encoder and decoder modes with cross-attention. It can write captions and answer questions. In DoodleMind, CLIP guesses after every stroke, and BLIP describes the finished drawing, answers questions and shows where it looks. (40 seconds)");
  table(s, [["", "CLIP (OpenAI, 2021)", "BLIP (Salesforce, 2022)"], ["Fusion", "Late: one dot product", "Intermediate: cross-attention"], ["Training", "Contrastive, 400M web pairs", "ITC + ITM + LM, 14M images, CapFilt"], ["Can write text", "No", "Yes: captions, answers"], ["Speed", `${speed["CLIP guess (seconds)"].toFixed(2)} s per guess`, `${speed["BLIP caption"].toFixed(2)} s per caption`], ["Job in DoodleMind", "Guess after every stroke", "Describe, answer, explain"]], .6, 1.6, 12.1, [2.6, 4.75, 4.75], .78, 18); }

section("Part B: CLIP in detail");
{ const s = slide("CLIP learns by matching images with captions", "CLIP has an image encoder, a Vision Transformer, and a text encoder. Each gives a vector of 512 numbers, scaled to length one. In training, a batch of 32,768 pairs gives a table of similarities. The diagonal holds the correct pairs. The loss pushes the diagonal up and everything else down, in both directions. The temperature is learned and ends at one over one hundred. That is why we multiply by 100 in our classifier. (60 seconds)");
  img(s, "clip_architecture", .6, 1.4, 8, 4.2, "CLIP training with an N by N similarity table");
  list(s, ["ViT-B/16: 196 patches + [CLS], 12 layers", "Text: 12 layers, 512 wide, 77 tokens", "Loss: cross-entropy over rows and columns", "1/τ learned, capped at 100"], 8.9, 1.6, 4, 4, { fontSize: 17 });
  txt(s, "L = ½ [ CE(image→text) + CE(text→image) ],   sᵢⱼ = cos(Iᵢ, Tⱼ) / τ", .6, 6.0, 12.1, .6, { fontSize: 20, bold: true, color: C.accent1, align: "center" }); }
{ const s = slide("The text encoder writes the classifier for us", "CLIP was never trained to classify drawings. We write each class name into five sketch sentences, encode them, average and stack the vectors into a matrix W. A drawing is classified by softmax of 100 times W x. Adding a new class means adding one line of text. The wording matters: we test this in experiment E1. (40 seconds)");
  img(s, "zero_shot", .6, 1.5, 12.1, 3.7, "Building a zero-shot classifier from class names");
  txt(s, [{ text: "Templates: ", options: { bold: true } }, { text: "\"a drawing of a {}.\"   \"a black and white sketch of a {}.\"   \"a doodle of a {}.\"   \"a simple line drawing of a {}.\"   \"a child's drawing of a {}.\"" }], .6, 5.6, 12.1, .9, { fontSize: 16 }); }
{ const s = slide("A few drawings help: add scores, not vectors", "With a few example drawings per class we build a prototype: the average image vector. But image vectors and text vectors live in different regions of CLIP's space. This is called the modality gap. So we cannot average them. Like Tip-Adapter, we add the two scores instead. Alpha was chosen on drawings outside the test set. The same formula lets a player teach the game a new word in a few seconds, without retraining. (45 seconds)");
  txt(s, "logit_c = 100 · cos(x, t_c) + α · 100 · cos(x, p_c)", .6, 1.7, 12.1, .8, { fontSize: 28, bold: true, color: C.accent1, align: "center" });
  for (const [x, h, items] of [[.6, "t_c: text vector", ["Average of 5 sketch templates", "Knows the meaning of the word", "Works with zero drawings"]], [4.75, "p_c: prototype", ["Average of the example drawings", "Knows how people draw it", "Image side of the space"]], [8.9, "α: weight", [`Chosen on validation drawings: α = ${few.alpha}`, "Never tuned on the test set", "Also used to teach new words"]]]) {
    s.addShape(p.shapes.RECTANGLE, { x, y: 2.9, w: 3.8, h: 3.3, fill: { color: C.background2 }, objectName: h });
    txt(s, h, x + .3, 3.1, 3.2, .5, { fontSize: 21, bold: true, color: C.text2 }); list(s, items, x + .3, 3.8, 3.2, 2.3, { fontSize: 17 }); } }

section("Part C: Application");
{ const s = slide("DoodleMind: the pipeline", "The fast path on top runs after every stroke. The canvas is cleaned up: cropped, centred and the lines thickened, so it looks like the training drawings. CLIP's image encoder makes one vector, which is compared with 345 stored text vectors and 345 prototypes. The game logic checks if the right word is on top. The slow path below uses BLIP only when the round ends or when the player asks. (45 seconds)");
  img(s, "doodle_pipeline", .6, 1.4, 12.1, 4.5, "DoodleMind pipeline");
  txt(s, "Everything runs offline on an 8 GB Apple M1 laptop.", .6, 6.2, 12.1, .5, { fontSize: 18, bold: true }); }
{ const s = slide("Four modes, each shows one idea", "Mode one is the 20-second challenge. The levels come from measured accuracy, so no word is impossible by design. Mode two is free drawing: you can type your own labels, even in Vietnamese, ask BLIP questions, and see a heatmap. Mode three: type a word and the AI draws it. CLIP searches 13,800 real drawings by text and redraws the best match stroke by stroke. Mode four replays real drawings so you can watch the AI think. Now let us show it live. (40 seconds, then live demo 3 minutes)");
  img(s, "app_game", 5.2, 1.3, 7.6, 5.6, "The 20-second challenge");
  table(s, [["Mode", "Shows"], ["20-second challenge", "Zero/few-shot recognition, live"], ["Free drawing", "Open vocabulary, captions, VQA, heatmap"], ["AI draws for you", "Text-to-image retrieval"], ["Replay", "How the guess changes with each stroke"]], .6, 1.6, 4.3, [1.9, 2.4], .82, 14);
  txt(s, "LIVE DEMO", .6, 6.0, 4.3, .6, { fontSize: 26, bold: true, color: C.accent1 }); }

section("Experiments");
{ const s = slide(`E1: without training, CLIP gets ${f1(b16.top1)} right`, "Ten thousand three hundred fifty test drawings, 345 classes. Chance is 0.3 percent. The best zero-shot setting gets about one in four right at the first guess, and almost half in the top five. Saying drawing instead of photo adds about three points. The smaller patches of ViT-B/16 help with thin strokes. BLIP's contrastive score is not better, probably because it saw far fewer images. (45 seconds)");
  img(s, "models_chart", .6, 1.4, 8.6, 4.4, "Top-1 accuracy for three models and six prompts");
  big(s, f1(b16.top1), "top-1, CLIP ViT-B/16, 5 sketch prompts", 9.6, 1.6, 3.2);
  big(s, f1(b16.top5), "top-5", 9.6, 3.2, 3.2, C.accent2);
  big(s, "0.3%", "random guessing", 9.6, 4.8, 3.2, C.accent4); }
{ const s = slide(`E2: the AI needs about ${Math.round(100 * early.median_fraction_needed)}% of the drawing`, "We replayed real drawings and cut them at 10, 20, up to 100 percent of the ink. The model is almost never right in the first half. The first strokes fit too many objects: a circle is an apple, a clock or a face. Details at the end decide. But the game ends at the first right guess, and about 55 percent of drawings are right at some point while being drawn, against 43 percent for the finished drawing. Sometimes the last strokes hurt: a bicycle becomes a motorbike when the spokes are added. (45 seconds)");
  img(s, "early_chart", .6, 1.4, 12.1, 4.6, "Accuracy against the share of ink drawn"); }
{ const s = slide(`E3: ten drawings per class lift accuracy to ${f1(ten.top1)}`, "With ten example drawings per class, combined with the name, top-1 goes from 25 to 41 percent, and top-5 to almost 70. One drawing alone is worse than the name, because one drawing is noisy. From two drawings on, the drawings win. Name and drawings together are always best. This is the setting the app uses. (40 seconds)");
  img(s, "fewshot_chart", .6, 1.4, 7.4, 4.8, "Accuracy against the number of example drawings");
  big(s, `${f1(zero.top1)} → ${f1(ten.top1)}`, "top-1, text only → text + 10 drawings", 8.3, 1.7, 4.5);
  big(s, `${f1(zero.top5)} → ${f1(ten.top5)}`, "top-5", 8.3, 3.4, 4.5, C.accent2);
  txt(s, "Winners: swing set 0% → 70%, cookie 0% → 67%", 8.3, 5.2, 4.5, .8, { fontSize: 16 }); }
{ const s = slide("E4 and E6: line width matters, speed is fine", "Line width matters: very thick lines lose eight points because they fill in eyes and spokes. So the app normalises line width. And speed: one guess takes four hundredths of a second on the laptop, fast enough after every stroke. BLIP takes about half a second, which is fine at the end of a round. (35 seconds)");
  img(s, "style_strip", .6, 1.4, 12.1, 2.7, "One drawing rendered with six line styles");
  table(s, [["Request (Apple M1)", "Seconds"], ["CLIP guess", speed["CLIP guess (seconds)"].toFixed(3)], ["BLIP heatmap", speed["BLIP heatmap"].toFixed(3)], ["BLIP answer", speed["BLIP answer"].toFixed(3)], ["BLIP caption", speed["BLIP caption"].toFixed(3)]], 3.6, 4.4, 6, [4, 2], .45, 16); }
{ const s = slide("E5: BLIP describes and explains, but cannot correct CLIP", "BLIP's captions name the exact class only for about one drawing in five, but often a close word: truck for car, woman for Mona Lisa. The heatmaps are useful: the word cat looks at the ears and whiskers. But when we let BLIP choose among CLIP's top five, accuracy does not change. On photos, the same trick gained 24 points. A method must be tested again in each new domain. (45 seconds)");
  img(s, "heatmaps_sketch", .6, 1.4, 7.2, 2.6, "Where BLIP looks for the class word");
  img(s, "blip_examples", .6, 4.1, 7.2, 2.9, "BLIP captions and answers");
  table(s, [["BLIP test (345 drawings)", "Result"], ["Caption names the class", f1(blip["caption names the object ('a drawing of')"])], ["Answer names the class", f1(blip["VQA answer names the object"])], ["CLIP top-1", f1(blip.rerank["CLIP top-1"])], ["CLIP top-5 → BLIP picks", f1(blip.rerank["CLIP top-5 then BLIP ITM"])]], 8.1, 1.6, 4.7, [3.2, 1.5], .55, 15); }
{ const s = slide(`E7: the whole app tested through the browser`, `A script opened the app in Chrome and redrew ${e2e.n} real drawings with mouse movements, stroke by stroke. Through the canvas and our clean-up, the first guess was right in ${f1(e2e["through the app (canvas + clean-up), top-1"])} of cases, against ${f1(e2e["rendered directly, top-1"])} when the same drawings are rendered directly. The browser path loses a few points, and the two paths agree on the first guess only about half the time, because many sketches sit close to two or three classes. A separate offline check showed our clean-up itself costs less than one point. Our first test run was wrong: it read the guess too early. Testing the real interface caught that. (45 seconds)`);
  img(s, "e2e_first", .6, 1.4, 7.6, 5.4, "Automated test drawing on the real canvas");
  big(s, f1(e2e["through the app (canvas + clean-up), top-1"]), `top-1 through the app (${e2e.n} drawings)`, 8.6, 1.7, 4.2);
  big(s, f1(e2e["rendered directly, top-1"]), "same drawings, rendered directly", 8.6, 3.3, 4.2, C.accent2);
  big(s, f1(e2e["same first guess both ways"]), "same first guess on both paths", 8.6, 4.9, 4.2, C.accent4); }

section("Conclusion");
{ const s = slide("What we learned", "Four lessons. A VLM is a classifier you can write: the class list is a text file. Domain matters more than model size: one doodle in four, where photos work very well. A few examples beat clever prompts. And measure before you design: every setting in the app comes from an experiment. Thank you, and now you can play. (45 seconds)");
  for (const [x, h, items] of [[.6, "Findings", [`Zero-shot: ${f1(b16.top1)} of 345 classes`, `10 drawings: ${f1(ten.top1)}`, `Needs ~${Math.round(100 * early.median_fraction_needed)}% of the ink`, `${speed["CLIP guess (seconds)"].toFixed(2)} s per guess`]], [4.75, "Lessons", ["A VLM is a classifier you write", "Domain beats model size", "Examples beat clever prompts", "Measure, then design"]], [8.9, "Next steps", ["BLIP asks yes/no questions to guess", "Use stroke order to guess earlier", "Collect Vietnamese drawings in the game"]]]) {
    s.addShape(p.shapes.RECTANGLE, { x, y: 1.6, w: 3.8, h: 4.4, fill: { color: C.background2 }, objectName: h });
    txt(s, h, x + .3, 1.85, 3.2, .5, { fontSize: 22, bold: true, color: C.text2 }); list(s, items, x + .3, 2.6, 3.2, 3.3, { fontSize: 17 }); }
  txt(s, "Thank you. Now it is your turn to draw!", .6, 6.25, 12.1, .5, { fontSize: 20, bold: true, color: C.accent1 }); }
{ const s = slide("References", "Backup slide. No need to present it.");
  list(s, ["A. Radford et al., Learning Transferable Visual Models From Natural Language Supervision (CLIP), ICML 2021", "J. Li et al., BLIP: Bootstrapping Language-Image Pre-training, ICML 2022", "J. Jongejan et al., The Quick, Draw! A.I. Experiment, Google 2016 (dataset, CC BY 4.0)", "R. Zhang et al., Tip-Adapter, ECCV 2022;  W. Liang et al., Mind the Gap, NeurIPS 2022", "R. R. Selvaraju et al., Grad-CAM, ICCV 2017", "T. Wolf et al., Transformers, EMNLP 2020;  A. Abid et al., Gradio, 2019"], .6, 1.6, 12.1, 4.8, { fontSize: 17 }); }
(async () => { const f = ROOT + "/docs/Slides_DoodleMind.pptx"; await p.writeFile({ fileName: f }); await applyTheme(f, THEME); console.log(f); })();
