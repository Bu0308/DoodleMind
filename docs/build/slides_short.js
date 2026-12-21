// Short final deck (14 slides + references): CLIP/BLIP theory and the DoodleMind application in one talk.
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
const card = (s, head, items, x, y, w, h, color = C.text2, sz = 17) => {
  s.addShape(p.shapes.RECTANGLE, { x, y, w, h, fill: { color: C.background2 }, objectName: head });
  txt(s, head, x + .3, y + .25, w - .6, .5, { fontSize: 21, bold: true, color });
  list(s, items, x + .3, y + .95, w - .6, h - 1.1, { fontSize: sz });
};
const formula = (s, f, alt, x, y, w, h) => { s.addShape(p.shapes.RECTANGLE, { x, y, w, h, fill: { color: C.background2 }, line: { color: "FED7AA" } }); img(s, f, x + .25, y + .1, w - .5, h - .2, alt); };

section("Introduction");
{ const s = p.addSlide({ sectionTitle: sec }); s.background = { color: C.text2 };
  img(s, "cover_doodles", 6.95, .2, 6.1, 7.1, "Nine real Quick, Draw! doodles on paper cards; one half-finished card is marked with a question mark");
  txt(s, "TDTU  ·  COMPUTER VISION  ·  FINAL PROJECT", .6, .7, 6.2, .4, { fontSize: 12, bold: true, color: "FDBA74", charSpacing: 1 });
  txt(s, "DoodleMind", .6, 1.6, 6.2, 1.2, { fontSize: 60, bold: true, color: C.background1, valign: "middle" });
  txt(s, "vẽ đi, AI đoán", .6, 2.8, 6.2, .7, { fontSize: 30, bold: true, color: "FDBA74", valign: "middle" });
  s.addShape(p.shapes.RECTANGLE, { x: .6, y: 3.75, w: 1.2, h: .06, fill: { color: C.accent1 }, line: { color: C.accent1 } });
  txt(s, [{ text: "Sketch Recognition with", options: { breakLine: true } }, { text: "Vision-Language Models (CLIP and BLIP)" }], .6, 4.05, 6.2, .9, { fontSize: 20, color: C.background2 });
  txt(s, [{ text: "Tran Quoc Bao  523K0033", options: { breakLine: true } }, { text: "Le Minh Quan  523K0049", options: { breakLine: true } }, { text: " ", options: { fontSize: 8, breakLine: true } }, { text: "Instructor: Dr. Pham Van Huy", options: { color: "FDBA74" } }], .6, 5.3, 6.2, 1.4, { fontSize: 16, color: C.background1 });
  s.addNotes("Good morning, professor and everyone. We study two vision-language models, CLIP and BLIP, and instead of only explaining them, we built a game with them: you draw, and the AI guesses while you are still drawing. (15 seconds)"); }

{ const s = slide("Problem and Goal", "CLIP learned from 400 million photos with captions, never from doodles. Can it still recognise a drawing just from the word? Here the AI changes its mind while real drawings are replayed stroke by stroke: green is right, red is wrong. Our use case is a drawing game for children: they practise drawing, learn the English word for each picture, and get instant feedback from the AI, instead of passive screen time. It covers three directions of the assignment on hand-drawn sketches: retrieval by text, captioning, and visual question answering. (45 seconds)");
  img(s, "filmstrip", 6.4, 1.3, 6.4, 5.7, "Four drawings replayed stroke by stroke with CLIP's guesses");
  list(s, ["No drawing data, no training: only the word", "13,800 real drawings, 345 classes (Quick, Draw!)", "CLIP guesses after every stroke", "BLIP describes, answers and explains"], .6, 1.5, 5.5, 2.6, { fontSize: 20 });
  txt(s, [{ text: "Use case: ", options: { bold: true } }, { text: "a drawing game for children. They practise drawing, learn the English word for each picture and get instant feedback from the AI, instead of passive screen time." }], .6, 4.05, 5.5, 1.15, { fontSize: 16, color: C.accent2 });
  txt(s, [{ text: "Assignment directions covered: ", options: { bold: true } }, { text: "image-text retrieval (3), captioning (2) and VQA (1), on sketches." }], .6, 5.45, 5.5, 1.0, { fontSize: 17, color: C.accent1 }); }

section("Theory");
{ const s = slide("Three Ways to Combine Image and Text", "A vision-language model joins two modalities. The key design question is where they meet. Early fusion joins the inputs. Late fusion, used by CLIP, makes one vector per modality and only compares them at the end: very fast, because vectors can be stored. Intermediate fusion, used by BLIP, lets each word look at the image patches through cross-attention: slower, but it sees details and can write text. (40 seconds)");
  img(s, "fusion", .6, 1.4, 12.1, 4.3, "Early, late and intermediate fusion");
  txt(s, "Inputs are joined first", .6, 5.85, 3.8, .7, { align: "center" }); txt(s, "Late = CLIP: fast, vectors stored", 4.75, 5.85, 3.8, .7, { align: "center", bold: true, color: C.accent2 }); txt(s, "Intermediate = BLIP: sees details, writes", 8.9, 5.85, 3.8, .7, { align: "center", bold: true, color: C.accent3 }); }

{ const s = slide("Vision Transformer: Turning an Image into Tokens", "Both models start with a Vision Transformer. The 224 by 224 image is cut into 196 patches of 16 by 16 pixels. Each patch is projected to 768 numbers plus a position embedding, and a CLS token is added in front. After 12 layers of self-attention, the CLS output is projected to the image vector. Here you see a real photo cut this way; patch 62 holds the dog's face. (40 seconds)");
  img(s, "theory_vit", .6, 1.35, 12.1, 4.7, "Vision Transformer on a real photo: 196 patches plus CLS");
  formula(s, "eq_attention", "Attention(Q,K,V) = softmax(Q K transpose / sqrt d) V", 3.4, 6.2, 6.5, .85); }

{ const s = slide("CLIP: Training with Image-Text Pairs", "CLIP, from OpenAI in 2021, was trained on 400 million image-text pairs. Two towers encode images and captions into the same 512-dimensional space. In a batch of 32,768 pairs, the loss pushes the diagonal of the similarity table up and everything else down, in both directions. The temperature is learned, starting at 0.07. No class labels are needed. (45 seconds)");
  img(s, "clip_architecture", .5, 1.4, 7.6, 4.3, "CLIP: two encoders and the N by N similarity table");
  list(s, ["400M web pairs, batch 32,768", "Image: ViT; text: 12-layer Transformer", "Both projected to 512, L2-normalised", "τ learned (starts 0.07, 1/τ ≤ 100)"], 8.4, 1.6, 4.4, 4, { fontSize: 17 });
  formula(s, "eq_clip", "CLIP symmetric contrastive loss: L = half of (L image-to-text + L text-to-image), with InfoNCE over s_ij = cos(I_i, T_j) / tau", 1.6, 5.6, 10.1, 1.35); }

{ const s = slide("CLIP: Zero-Shot Classification", "After training, CLIP classifies without new training. Each class name is written into sentences, encoded, and stacked into a matrix W; a drawing is classified by softmax of 100 times W x. Adding a class means adding a line of text. We chose CLIP because it is robust to style: on ImageNet-Sketch it gets 60.2 percent, against 25.2 for a supervised ResNet-101. Its limits: weak at counting and fine details, cannot write text. (45 seconds)");
  img(s, "zero_shot", .6, 1.35, 12.1, 3.6, "Building a zero-shot classifier from class names");
  card(s, "Why CLIP for drawings", ["ImageNet-Sketch: 60.2% vs 25.2% for a supervised ResNet-101", "New class = one new sentence"], .6, 5.1, 5.9, 1.9, C.accent2, 15);
  card(s, "Limits", ["Weak at counting and fine-grained classes", "Cannot write text or point at regions"], 6.8, 5.1, 5.9, 1.9, C.accent6, 15); }

{ const s = slide("BLIP: Architecture and Training", "BLIP, from Salesforce in 2022, uses one text network in three modes. The text encoder is trained with ITC, the CLIP loss. The image-grounded encoder adds cross-attention and learns ITM, match or no match, with hard negatives. The decoder uses causal attention and learns LM, writing captions word by word. All modes share weights except self-attention. BLIP also cleans its own web data with CapFilt: a captioner writes new captions and a filter removes bad ones. (55 seconds)");
  img(s, "blip_architecture", .6, 1.3, 8.2, 4.5, "BLIP MED architecture with ITC, ITM and LM");
  list(s, ["ITC: align image and text vectors", "ITM: match or not, hard negatives", "LM: write the caption word by word", "Shared weights except self-attention", "CapFilt: captioner + filter clean 14M–129M web images"], 9.0, 1.5, 3.8, 4.6, { fontSize: 15 });
  formula(s, "eq_blip", "L_BLIP = L_ITC + L_ITM + L_LM", 1.6, 6.05, 5.2, .75); }

{ const s = slide("Comparing CLIP and BLIP", "The two models complement each other. CLIP is fast enough to run after every pen stroke, but it can only pick from a list of words. BLIP is slower but writes captions, answers questions and, through its cross-attention, shows where it looks. So in DoodleMind CLIP guesses and BLIP explains. (30 seconds)");
  table(s, [["", "CLIP (OpenAI, 2021)", "BLIP (Salesforce, 2022)"], ["Fusion", "Late: dot product of two vectors", "Intermediate: cross-attention"], ["Losses", "Contrastive (InfoNCE)", "ITC + ITM + LM"], ["Data", "400M web pairs", "14M or 129M images, cleaned by CapFilt"], ["Writes text", "No", "Yes: captions, answers"], ["Speed (our laptop)", `${speed["CLIP guess (seconds)"].toFixed(2)} s per guess`, `${speed["BLIP caption"].toFixed(2)} s per caption`], ["Job in DoodleMind", "Guess after every stroke", "Describe, answer, explain"]], .6, 1.6, 12.1, [2.6, 4.75, 4.75], .68, 17); }

section("Application");
{ const s = slide("DoodleMind: System Overview", "The fast path runs after every stroke: clean the canvas, encode it with CLIP, compare with 345 text vectors and 345 prototypes from ten example drawings. Because of the modality gap we add the two scores, not the vectors. The slow path uses BLIP when the round ends or when the player asks. The app has four modes: a 20-second challenge, free drawing with BLIP questions and heatmaps, an AI that draws any word you type by searching 13,800 real drawings with CLIP, and a replay. Now the live demo. (45 seconds, then 3 minutes of demo)");
  img(s, "doodle_pipeline", .6, 1.3, 7.4, 3.15, "DoodleMind pipeline");
  formula(s, "eq_logit", "logit_c = 100 cos(x, t_c) + alpha 100 cos(x, p_c), alpha = " + few.alpha, .6, 4.58, 7.4, .7);
  table(s, [["Mode", "Shows"], ["20-second challenge", "Zero/few-shot recognition"], ["Free drawing", "Captions, VQA, heatmap"], ["AI draws for you", "Text-to-image retrieval"], ["Replay", "How the guess changes"]], .6, 5.45, 7.4, [2.8, 4.6], .3, 13);
  img(s, "app_game", 8.3, 1.3, 4.5, 4.6, "The 20-second challenge");
  txt(s, "LIVE DEMO", 8.3, 6.1, 4.5, .6, { fontSize: 26, bold: true, color: C.accent1, align: "center" }); }

section("Results");
{ const s = slide("Result 1: Recognition Accuracy", "On 10,350 test drawings in 345 classes, where chance is 0.3 percent, zero-shot CLIP gets 25.4 percent at the first guess. Writing drawing instead of photo in the prompt adds about three points. With ten example drawings per class, added as a second score, top-1 rises to 41.4 percent and top-5 to almost 70. That is the setting the game uses. (40 seconds)");
  img(s, "fewshot_chart", .6, 1.4, 7.2, 4.9, "Accuracy against the number of example drawings");
  big(s, `${f1(zero.top1)} → ${f1(ten.top1)}`, "top-1: text only → text + 10 drawings", 8.2, 1.6, 4.6);
  big(s, `${f1(zero.top5)} → ${f1(ten.top5)}`, "top-5", 8.2, 3.2, 4.6, C.accent2);
  big(s, "0.3%", "random guessing (345 classes)", 8.2, 4.8, 4.6, C.accent4); }

{ const s = slide("Result 2: BLIP on Sketches and Testing in the App", "BLIP's captions name the exact class for about one drawing in five, and the heatmaps show sensible strokes, like the ears of the cat. But BLIP cannot correct CLIP's guesses on sketches. Finally, a script drew 60 real drawings with the mouse in Chrome: through the app 38.3 percent were right, against 45.0 percent when rendered directly; our clean-up itself costs less than one point. Each guess takes 0.04 seconds. (45 seconds)");
  img(s, "heatmaps_sketch", .6, 1.4, 7.4, 2.1, "Where BLIP looks for the class word");
  table(s, [["BLIP test (345 drawings)", "Result"], ["Caption names the class", f1(blip["caption names the object ('a drawing of')"])], ["Answer names the class", f1(blip["VQA answer names the object"])], ["CLIP top-5 → BLIP picks", `${f1(blip.rerank["CLIP top-5 then BLIP ITM"])} (CLIP alone ${f1(blip.rerank["CLIP top-1"])})`]], .6, 3.8, 7.4, [3.6, 3.8], .5, 15);
  big(s, f1(e2e["through the app (canvas + clean-up), top-1"]), `top-1 drawn with the mouse in the app (${e2e.n} drawings)`, 8.4, 1.5, 4.4);
  big(s, f1(e2e["rendered directly, top-1"]), "same drawings, rendered directly", 8.4, 3.1, 4.4, C.accent2);
  big(s, `${speed["CLIP guess (seconds)"].toFixed(2)} s`, "per guess on an 8 GB Apple M1", 8.4, 4.7, 4.4, C.accent3); }

section("Conclusion");
{ const s = slide("Conclusion", "Four lessons. A vision-language model is a classifier you can write in words. Domain matters more than model size: photos work very well, doodles only one in four. A few example drawings beat clever prompts. And every setting in the app comes from an experiment. Next we would let BLIP ask yes-or-no questions, collect Vietnamese drawings, and test the game with children in a real class. Thank you; we are happy to answer questions. (40 seconds)");
  [[.6, "Findings", [`Zero-shot: ${f1(b16.top1)} of 345 classes`, `10 drawings: ${f1(ten.top1)}`, `Real app test: ${f1(e2e["through the app (canvas + clean-up), top-1"])}`, `${speed["CLIP guess (seconds)"].toFixed(2)} s per guess`], C.text2], [4.75, "Lessons", ["A VLM is a classifier you write", "Domain beats model size", "Examples beat clever prompts", "Measure, then design"], C.accent2], [8.9, "Next steps", ["BLIP asks yes/no questions to guess", "Use stroke order to guess earlier", "Collect Vietnamese drawings", "Test with children in a class"], C.accent3]].forEach(([x, h, items, c]) => card(s, h, items, x, 1.6, 3.8, 4.3, c, 17));
  txt(s, "Thank you for listening!", .6, 6.15, 12.1, .5, { fontSize: 22, bold: true, color: C.accent1 }); }

{ const s = slide("References", "Backup slide. No need to present it.");
  list(s, ["A. Radford et al., Learning Transferable Visual Models From Natural Language Supervision (CLIP), ICML 2021", "J. Li, D. Li, C. Xiong, S. Hoi, BLIP: Bootstrapping Language-Image Pre-training, ICML 2022", "A. Dosovitskiy et al., An Image is Worth 16x16 Words (ViT), ICLR 2021", "J. Jongejan et al., The Quick, Draw! A.I. Experiment, Google 2016 (dataset, CC BY 4.0)", "R. Zhang et al., Tip-Adapter, ECCV 2022;  W. Liang et al., Mind the Gap, NeurIPS 2022", "R. R. Selvaraju et al., Grad-CAM, ICCV 2017", "T. Wolf et al., Transformers, EMNLP 2020;  A. Abid et al., Gradio, 2019"], .6, 1.5, 12.1, 5, { fontSize: 15, paraSpaceAfter: 8 }); }

section("Backup");
{ const s = slide("Backup: Guessing While the User Draws", "Backup slide, only if asked. We cut real drawings at 10, 20, up to 100 percent of the ink. The first strokes fit too many objects, so the model is almost never right in the first half; the median first right guess comes at 80 percent. But since the game ends at the first right guess, 55 percent of drawings are right at some point, more than the 43 percent of finished drawings. (35 seconds)");
  img(s, "early_chart", .6, 1.4, 12.1, 4.6, "Accuracy against the share of ink drawn");
  txt(s, `${(100 * (early.n - early.never_right) / early.n).toFixed(1)}% of drawings are right at some point while being drawn, vs ${f1(early.top1_by_fraction_with_examples["1.0"])} for the finished drawing.`, .6, 6.15, 12.1, .5, { fontSize: 17, bold: true, color: C.text2 }); }

(async () => { const f = ROOT + "/docs/Slides_DoodleMind_Short.pptx"; await p.writeFile({ fileName: f }); await applyTheme(f, THEME); console.log(f); })();
