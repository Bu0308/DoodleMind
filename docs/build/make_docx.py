"""Build the Word report in the faculty template (same layout as our previous report).

    uv run --with lxml python docs/build/make_docx.py

The template's cover, front pages, styles and numbering are kept; the text is replaced.
The table of contents and the lists of figures and tables are Word fields: Word fills in
the page numbers when the file is opened (answer Yes), or right-click > Update Field.
"""
import html
import re
import struct
import sys
import zipfile
from pathlib import Path

from lxml import etree

ROOT = Path(__file__).resolve().parents[2]
FIG = ROOT / "figures"
TEMPLATE = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / "report" / "Report_523K0033_523K0049.docx"
OUT = ROOT / "docs" / "Report_523K0033_523K0049_DoodleMind.docx"

TITLE = "Vision-Language Models and Their Application to DoodleMind, a Drawing Game for Children"
OLD_TITLE = "Face Landmarks and Their Application to Driver Drowsiness Detection"

NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "m": "http://schemas.openxmlformats.org/officeDocument/2006/math",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "pic": "http://schemas.openxmlformats.org/drawingml/2006/picture",
    "w14": "http://schemas.microsoft.com/office/word/2010/wordml",
}
W = "{%s}" % NS["w"]


def esc(t):
    return html.escape(t, quote=False)


# ------------------------------------------------------------ text runs ----

RPR = '<w:rFonts w:eastAsia="Times New Roman" w:cs="Times New Roman"/>'


def run(t, b=False, i=False, extra=""):
    return f'<w:r><w:rPr>{RPR}{"<w:b/>" if b else ""}{"<w:i/>" if i else ""}{extra}</w:rPr><w:t xml:space="preserve">{esc(t)}</w:t></w:r>'


def runs(text, extra=""):
    """**bold**, *italic* and x_{sub} inside a sentence."""
    out = []
    for part in re.split(r"(\*\*.+?\*\*|\*.+?\*|_\{.+?\})", text):
        if part.startswith("_{"):
            out.append(run(part[2:-1], i=True, extra=extra + '<w:vertAlign w:val="subscript"/>'))
        elif part.startswith("**"):
            out.append(run(part[2:-2], b=True, extra=extra))
        elif part.startswith("*") and len(part) > 1:
            out.append(run(part[1:-1], i=True, extra=extra))
        elif part:
            out.append(run(part, extra=extra))
    return "".join(out)


# --------------------------------------------------------- body builder ----


class Doc:
    def __init__(self):
        self.x = []
        self.toc = []  # (level, text, bookmark)
        self.lof, self.lot = [], []
        self.bm = 700
        self.ch = 0
        self.sec = 0
        self.fig = self.tab = self.eq = 0
        self.images = []  # (rid, file)
        self.pic = 1000

    def mark(self):
        self.bm += 1
        return self.bm, f"_Toc2026{self.bm:05d}"

    # headings
    def h1(self, text, numbered=True):
        i, name = self.mark()
        if numbered:
            self.ch += 1
            self.sec = self.fig = self.tab = self.eq = 0
            ppr = '<w:pStyle w:val="Heading1"/><w:pageBreakBefore/>'
            self.toc.append((1, f"CHAPTER {self.ch}. {text}", name))
        else:
            ppr = '<w:pStyle w:val="Heading1"/><w:pageBreakBefore/><w:numPr><w:ilvl w:val="0"/><w:numId w:val="0"/></w:numPr><w:jc w:val="center"/>'
            self.toc.append((1, text, name))
        self.x.append(f'<w:p><w:pPr>{ppr}</w:pPr><w:bookmarkStart w:id="{i}" w:name="{name}"/>{run(text)}<w:bookmarkEnd w:id="{i}"/></w:p>')

    def h2(self, text, numbered=True):
        i, name = self.mark()
        if numbered:
            self.sec += 1
            ppr = '<w:pStyle w:val="Heading2"/>'
            self.toc.append((2, f"{self.ch}.{self.sec} {text}", name))
        else:
            ppr = '<w:pStyle w:val="Heading2"/><w:numPr><w:ilvl w:val="0"/><w:numId w:val="0"/></w:numPr>'
            self.toc.append((2, text, name))
        self.x.append(f'<w:p><w:pPr>{ppr}</w:pPr><w:bookmarkStart w:id="{i}" w:name="{name}"/>{run(text)}<w:bookmarkEnd w:id="{i}"/></w:p>')

    # paragraphs
    def p(self, *texts):
        for t in texts:
            self.x.append(f'<w:p><w:pPr><w:pStyle w:val="Nidungvnbn"/></w:pPr>{runs(t)}</w:p>')

    def numbered(self, items):
        for k, t in enumerate(items, 1):
            self.x.append(
                '<w:p><w:pPr><w:pStyle w:val="Nidungvnbn"/><w:tabs><w:tab w:val="left" w:pos="425"/></w:tabs>'
                '<w:spacing w:after="60"/><w:ind w:left="425" w:hanging="425"/></w:pPr>'
                f'{run(f"{k}.")}<w:r><w:rPr>{RPR}</w:rPr><w:tab/></w:r>{runs(t)}</w:p>'
            )

    def bullets(self, items):
        for t in items:
            self.x.append(f'<w:p><w:pPr><w:pStyle w:val="Nidungvnbn"/><w:numPr><w:ilvl w:val="0"/><w:numId w:val="10"/></w:numPr></w:pPr>{runs(t)}</w:p>')

    def code(self, lines):
        for k, line in enumerate(lines):
            last = k == len(lines) - 1
            self.x.append(
                f'<w:p><w:pPr><w:pStyle w:val="CodeBlock"/>{"" if last else "<w:keepNext/>"}'
                f'<w:spacing w:before="{80 if k == 0 else 0}" w:after="{160 if last else 0}"/><w:ind w:left="454"/></w:pPr>'
                f'<w:r><w:t xml:space="preserve">{esc(line)}</w:t></w:r></w:p>'
            )

    # captions
    def caption(self, kind, text):
        if kind == "Figure":
            self.fig += 1
            n = self.fig
        else:
            self.tab += 1
            n = self.tab
        i, name = self.mark()
        label = f"{kind} {self.ch}.{n}: {text}"
        (self.lof if kind == "Figure" else self.lot).append((label, name))
        field = lambda instr, val: (
            f'<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> {instr} </w:instrText></w:r>'
            f'<w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:rPr><w:noProof/></w:rPr><w:t>{val}</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r>'
        )
        keep = '<w:keepNext/>' if kind == "Table" else ""
        self.x.append(
            f'<w:p><w:pPr><w:pStyle w:val="Caption"/>{keep}</w:pPr><w:bookmarkStart w:id="{i}" w:name="{name}"/>'
            f'{run(kind + " ")}{field("STYLEREF 1 \\s", self.ch)}{run(".")}{field(f"SEQ {kind} \\* ARABIC \\s 1", n)}'
            f'{run(": " + text)}<w:bookmarkEnd w:id="{i}"/></w:p>'
        )
        return f"{self.ch}.{n}"

    def figure(self, file, text, width_cm=15.0, max_h_cm=11.5):
        png = (FIG / file).read_bytes()
        w, h = struct.unpack(">II", png[16:24])
        cx = int(width_cm * 360000)
        cy = int(cx * h / w)
        if cy > max_h_cm * 360000:
            cy = int(max_h_cm * 360000)
            cx = int(cy * w / h)
        rid = f"rIdDM{len(self.images) + 1}"
        self.images.append((rid, file))
        self.pic += 1
        d = esc(text)
        self.x.append(
            '<w:p><w:pPr><w:pStyle w:val="Nidungvnbn"/><w:keepNext/><w:spacing w:before="120" w:line="240" w:lineRule="auto"/>'
            '<w:ind w:firstLine="0"/><w:jc w:val="center"/></w:pPr><w:r><w:drawing>'
            f'<wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="{cx}" cy="{cy}"/>'
            f'<wp:docPr id="{self.pic}" name="Picture {self.pic}" descr="{d}"/>'
            '<wp:cNvGraphicFramePr><a:graphicFrameLocks noChangeAspect="1"/></wp:cNvGraphicFramePr>'
            '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic>'
            f'<pic:nvPicPr><pic:cNvPr id="{self.pic}" name="{file}"/><pic:cNvPicPr/></pic:nvPicPr>'
            f'<pic:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
            f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>'
            '</pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>'
        )
        return self.caption("Figure", text)

    def table(self, text, rows, widths):
        self.caption("Table", text)
        total = sum(widths)
        grid = "".join(f'<w:gridCol w:w="{c}"/>' for c in widths)
        trs = []
        for r, row in enumerate(rows):
            head = r == 0
            tr = '<w:trPr><w:cantSplit/>' + ("<w:tblHeader/>" if head else "") + '<w:jc w:val="center"/></w:trPr>'
            cells = []
            for c, (cell, wd) in enumerate(zip(row, widths)):
                jc = '<w:jc w:val="center"/>' if head else ""
                keep = "<w:keepNext/>" if r < len(rows) - 1 else ""
                body = runs(str(cell), extra='<w:sz w:val="24"/>') if not head else run(str(cell), b=True, extra='<w:sz w:val="24"/>')
                cells.append(f'<w:tc><w:tcPr><w:tcW w:w="{wd}" w:type="dxa"/></w:tcPr><w:p><w:pPr><w:pStyle w:val="TableText"/>{keep}{jc}</w:pPr>{body}</w:p></w:tc>')
            trs.append(f"<w:tr>{tr}{''.join(cells)}</w:tr>")
        self.x.append(
            f'<w:tbl><w:tblPr><w:tblStyle w:val="TableGrid"/><w:tblW w:w="{total}" w:type="dxa"/><w:jc w:val="center"/>'
            '<w:tblLayout w:type="fixed"/><w:tblLook w:val="04A0" w:firstRow="1" w:lastRow="0" w:firstColumn="1" w:lastColumn="0" w:noHBand="0" w:noVBand="1"/></w:tblPr>'
            f'<w:tblGrid>{grid}</w:tblGrid>{"".join(trs)}</w:tbl>'
        )
        self.x.append("<w:p/>")

    def equation(self, omml):
        self.eq += 1
        n = f"({self.ch}.{self.eq})"
        self.x.append(
            '<w:p><w:pPr><w:pStyle w:val="Equation"/><w:tabs><w:tab w:val="center" w:pos="4394"/><w:tab w:val="right" w:pos="8787"/></w:tabs>'
            f'<w:jc w:val="left"/></w:pPr><w:r><w:tab/></w:r><m:oMath>{omml}</m:oMath><w:r><w:tab/><w:t>{n}</w:t></w:r></w:p>'
        )
        return n

    def refs(self, items):
        for k, t in enumerate(items, 1):
            self.x.append(f'<w:p><w:pPr><w:pStyle w:val="RefEntry"/></w:pPr><w:r><w:t>[{k}]</w:t></w:r><w:r><w:tab/></w:r>{runs(t)}</w:p>')


# ----------------------------------------------------------------- math ----

MRPR = '<w:rPr><w:rFonts w:ascii="Cambria Math" w:hAnsi="Cambria Math"/><w:sz w:val="28"/></w:rPr>'


def M(t, plain=False):
    sty = '<m:rPr><m:sty m:val="p"/></m:rPr>' if plain else ""
    return f'<m:r>{sty}{MRPR}<m:t xml:space="preserve">{esc(t)}</m:t></m:r>'


def F(name):  # function name, upright
    return M(name, plain=True)


def SUB(b, s):
    return f"<m:sSub><m:e>{b}</m:e><m:sub>{s}</m:sub></m:sSub>"


def SUP(b, s):
    return f"<m:sSup><m:e>{b}</m:e><m:sup>{s}</m:sup></m:sSup>"


def FRAC(n, d):
    return f"<m:f><m:num>{n}</m:num><m:den>{d}</m:den></m:f>"


def SQRT(x):
    return f'<m:rad><m:radPr><m:degHide m:val="1"/></m:radPr><m:deg/><m:e>{x}</m:e></m:rad>'


def PAR(x, b="(", e=")"):
    return f'<m:d><m:dPr><m:begChr m:val="{b}"/><m:endChr m:val="{e}"/></m:dPr><m:e>{x}</m:e></m:d>'


def SUM(sub, sup, e):
    hide = "" if sup else '<m:supHide m:val="1"/>'
    return f'<m:nary><m:naryPr><m:chr m:val="∑"/><m:limLoc m:val="undOvr"/>{hide}</m:naryPr><m:sub>{sub}</m:sub><m:sup>{sup}</m:sup><m:e>{e}</m:e></m:nary>'


L = lambda s: SUB(M("ℒ"), s)

# ------------------------------------------------------------- content ----

d = Doc()

d.h1("INTRODUCTION")
d.h2("Motivation")
d.p(
    "Children spend a lot of time on phones and tablets, and many of the games they play teach them very little. "
    "Drawing is different: it trains observation, hand control and imagination. Learning English is another skill that "
    "children in Viet Nam practise from an early age, and it is easier when a word comes with a picture.",
    "We wanted to build a game that joins these two activities. The child draws a word, and a computer tries to guess "
    "the drawing while the child is still drawing. Every word is shown in English with its Vietnamese name, so the child "
    "learns the English word together with the picture. The computer answers at once, like a friend playing along.",
    "For a computer this is a hard task. A doodle has no colour, no texture and no background, and every person draws "
    "differently. A normal image classifier must be trained on thousands of labelled drawings for every class. "
    "Vision-Language Models (VLMs) such as CLIP and BLIP learn from pictures and their captions, so they can connect a "
    "drawing with a word without any drawing data. This is why we chose this topic.",
)
d.h2("Objectives")
d.numbered([
    "Understand what vision-language models are and how CLIP and BLIP work.",
    "Compare CLIP and BLIP and choose the right job for each model.",
    "Build DoodleMind, a drawing game for children in which CLIP guesses the drawing and BLIP describes it.",
    "Measure how well the models work on real drawings and use the results to design the game.",
])
d.h2("Scope")
d.p(
    "We use the public, pre-trained versions of CLIP and BLIP and do not train any network. The drawings come from "
    "Google's Quick, Draw! dataset, with 345 classes such as cat, bicycle and house. The game runs on one laptop, an "
    "Apple M1 with 8 GB of memory, and it is used in a web browser.",
    "The application covers three directions of the assignment, all on hand drawings: image-text retrieval (the AI "
    "finds and draws the picture for a word), image captioning (BLIP describes a drawing) and visual question answering "
    "(BLIP answers questions about a drawing). The models only understand English; Vietnamese is used only to show "
    "the names of the words. We have not tested the game with children yet.",
)

d.h1("THEORETICAL BACKGROUND")
d.h2("Vision-Language Models")
d.p(
    "A modality is one kind of data, such as images, text or sound. A multi-modal model learns from two or more "
    "modalities at the same time [1]. A vision-language model connects images with text. Its main advantage is that "
    "language becomes the interface: we can describe what we want with any sentence, and we are not limited to a list "
    "of classes that was fixed during training.",
    "The main design question is where the image and the text meet. Figure 2.1 shows the three options:",
)
d.bullets([
    "**Early fusion** joins the inputs first, and one model reads both.",
    "**Late fusion** encodes the image and the text separately and only compares the two results at the end. It is "
    "very fast, because the results can be computed once and stored. CLIP works like this.",
    "**Intermediate fusion** lets the text look at the image inside the network, through cross-attention. It is slower, "
    "but it sees more details and can write text. BLIP works like this.",
])
d.figure("fusion.png", "Three places where image and text can meet", 15)
d.h2("Vision Transformer")
d.p(
    "Both CLIP and BLIP read images with a Vision Transformer (ViT) [2]. Figure 2.2 shows the steps with a real photo. "
    "The image is resized to 224 × 224 pixels and cut into 14 × 14 = 196 patches of 16 × 16 pixels. Each patch is "
    "turned into a vector of 768 numbers, and a position vector is added so that the model knows where the patch was. "
    "A special [CLS] token is added in front, so the Transformer receives 197 tokens.",
)
d.figure("theory_vit.png", "How a Vision Transformer turns a photo into 197 tokens", 15.5)
d.p(
    "The Transformer has 12 layers. In each layer, every token compares itself with every other token and takes a "
    "weighted mix of them. This is called self-attention [3]:",
)
d.equation(
    F("Attention") + PAR(M("Q, K, V")) + M(" = ") + F("softmax") + PAR(FRAC(M("Q") + SUP(M("K"), M("T")), SQRT(SUB(M("d"), M("k"))))) + M(" V")
)
d.p(
    "Here *Q*, *K* and *V* (query, key and value) are three linear projections of the tokens, and *d*_{k} is their size. "
    "After the last layer, the output of the [CLS] token is used as the vector of the whole image.",
)
d.h2("CLIP")
d.p(
    "CLIP (Contrastive Language-Image Pre-training) was published by OpenAI in 2021 [4]. It was trained on 400 million "
    "images with their captions from the internet, without any manual class labels. It has two encoders: a Vision "
    "Transformer for images and a 12-layer Transformer for text. Two linear layers project both outputs into the same "
    "space of 512 numbers, and both vectors are scaled to length 1. The image and the text only meet in one number, "
    "their cosine similarity, so CLIP uses late fusion.",
    "During training, CLIP sees a batch of N images and their N captions and computes the similarity of every image "
    "with every caption (Figure 2.3). The correct pairs are on the diagonal of this N × N table.",
)
d.figure("clip_architecture.png", "CLIP training: the matching pairs on the diagonal should get high scores", 15)
d.p("The similarity of image *i* and caption *j* is divided by a temperature τ:")
d.equation(SUB(M("s"), M("ij")) + M(" = ") + FRAC(F("cos") + PAR(SUB(M("I"), M("i")) + M(", ") + SUB(M("T"), M("j"))), M("τ")))
d.p("For each image, the loss asks the model to pick its own caption among the N captions:")
d.equation(
    L(M("I→T")) + M(" = −") + FRAC(M("1"), M("N")) + SUM(M("i=1"), M("N"), F("log") + FRAC(F("exp") + PAR(SUB(M("s"), M("ii"))), SUM(M("j=1"), M("N"), F("exp") + PAR(SUB(M("s"), M("ij"))))))
)
d.p("The same is done for each caption, and the two directions are averaged:")
d.equation(M("ℒ = ") + FRAC(M("1"), M("2")) + PAR(L(M("I→T")) + M(" + ") + L(M("T→I"))))
d.p(
    "The temperature τ is learned. It starts at 0.07, and 1/τ is limited to 100. The batch size was 32,768, so every "
    "image is compared with 32,767 wrong captions in each step.",
)
d.h2("Zero-Shot Classification with CLIP")
d.p(
    "After training, CLIP can classify images without any new training. This is called zero-shot classification. "
    "Figure 2.4 shows how we use it for drawings. Each class name is written into sentences, for example "
    "*“a doodle of a cat.”* We use five sketch templates per class. The text encoder turns the sentences into "
    "vectors, and we average them. The 345 classes give a matrix *W* of 345 × 512 numbers. For a drawing with image "
    "vector *x*, the probability of each class is:",
)
d.figure("zero_shot.png", "How CLIP becomes a 345-class drawing classifier without any training", 15)
d.equation(M("p = ") + F("softmax") + PAR(M("100 · W x")))
d.p(
    "The number 100 is 1/τ from training. In other words, the text encoder writes the classifier: to add a new class, "
    "we only add a new sentence. CLIP also handles drawings better than models trained only on photos. On "
    "ImageNet-Sketch [5], zero-shot CLIP reaches 60.2%, while a ResNet-101 trained on ImageNet reaches 25.2% [4].",
)
d.h2("Learning from a Few Drawings")
d.p(
    "If we also have a few example drawings of a class, we can average their image vectors into a prototype. "
    "However, CLIP's image vectors and text vectors stay in two separate areas of the shared space. This is called the "
    "modality gap [6]. An image is always much closer to other images (cosine about 0.7 to 0.9) than to any text "
    "(about 0.2 to 0.35). So we do not average the prototype with the text vector. Like Tip-Adapter [7], we add their "
    "two scores:",
)
d.equation(
    SUB(F("logit"), M("c")) + M(" = 100 · ") + F("cos") + PAR(M("x, ") + SUB(M("t"), M("c"))) + M(" + α · 100 · ") + F("cos") + PAR(M("x, ") + SUB(M("p"), M("c")))
)
d.p(
    "Here *t*_{c} is the text vector and *p*_{c} the prototype of class *c*. The weight α is chosen on drawings that are not "
    "in the test set; the best value was α = 4. Nothing is retrained.",
)
d.h2("BLIP")
d.p(
    "BLIP (Bootstrapping Language-Image Pre-training) was published by Salesforce in 2022 [8]. Earlier models were good "
    "at either understanding or writing text, and BLIP does both. It has a ViT image encoder and one BERT-like [9] text "
    "network that works in three modes (Figure 2.5). Each mode is trained with its own loss:",
)
d.bullets([
    "**ITC** (image-text contrastive): the text encoder aligns image and text vectors, like CLIP.",
    "**ITM** (image-text matching): the text also reads the image through cross-attention, and the model decides if "
    "the caption matches the image or not. It is trained with hard negatives, captions that are almost right.",
    "**LM** (language modelling): the decoder writes the caption word by word.",
])
d.figure("blip_architecture.png", "BLIP: one text network used in three ways (redrawn after the paper)", 15)
d.p("The three modes share most of their weights; only the self-attention of the decoder is separate. The total loss is:")
d.equation(L(M("BLIP")) + M(" = ") + L(M("ITC")) + M(" + ") + L(M("ITM")) + M(" + ") + L(M("LM")))
d.p(
    "Captions from the internet are often wrong. BLIP therefore cleans its own training data with CapFilt "
    "(Figure 2.6): a captioner writes new captions for web images, and a filter removes the captions that do not match. "
    "BLIP was trained on 14 million images, and a larger version on 129 million.",
)
d.figure("capfilt.png", "CapFilt: BLIP writes new captions and removes bad ones", 14)
d.p(
    "We use three versions of BLIP that were fine-tuned for different tasks: captioning, visual question answering, "
    "and image-text matching. With the matching model we also compute Grad-CAM [10] on the cross-attention, which "
    "shows which strokes the model looked at when it read a word.",
)
d.h2("Comparison")
d.p("Table 2.1 compares the two models.")
d.table("CLIP and BLIP", [
    ["Criterion", "CLIP", "BLIP"],
    ["Published", "OpenAI, 2021", "Salesforce, 2022"],
    ["Fusion", "Late: cosine of two vectors", "Intermediate: cross-attention"],
    ["Losses", "Contrastive", "ITC, ITM and LM"],
    ["Training data", "400M web pairs", "14M or 129M images, cleaned by CapFilt"],
    ["Writes text", "No", "Yes: captions and answers"],
    ["Speed on our laptop", "0.04 s per guess", "0.47 s per caption"],
    ["Job in DoodleMind", "Guess after every stroke, find drawings by text", "Describe, answer, show where it looks"],
], [2200, 3200, 3386])
d.p(
    "We use each model for what it does best. CLIP is fast enough to guess after every pen stroke, but it can only "
    "choose from a list of words. BLIP is slower, but it can write a sentence about the drawing and answer questions.",
)

d.h1("THE DOODLEMIND GAME")
d.h2("Overview")
d.p(
    "DoodleMind is a drawing game in which the guesser is a computer. Figure 3.1 shows how it works. After every stroke, "
    "the canvas is cleaned up and CLIP turns it into a vector. The vector is compared with the 345 text vectors and the "
    "345 prototypes, and the five best classes are shown. This fast path must finish before the player draws the next "
    "stroke. BLIP is slower, so it only runs when a round ends or when the player asks.",
)
d.figure("doodle_pipeline.png", "How DoodleMind works: the fast path (top) and BLIP on request (bottom)", 15.5)
d.h2("Data")
d.p(
    "Quick, Draw! is a public dataset from Google with 50 million drawings in 345 classes, under the CC BY 4.0 licence "
    "[11]. People around the world drew each picture in at most 20 seconds, which is the same situation as in our game. "
    "Each drawing is stored as a list of pen strokes in the order they were drawn, not as an image. This lets us "
    "replay a drawing stroke by stroke and stop it at any point.",
    "We keep the first 40 drawings of each class: 13,800 drawings from 130 countries, 92 of them from Viet Nam. In each "
    "class, the first 10 drawings are examples for the prototypes, and the other 30 form the test set of 10,350 "
    "drawings. The two sets never overlap.",
)
d.h2("From Strokes to an Image")
d.p(
    "The models need an image, so we draw the strokes as black lines on a white 256 × 256 square. When a player draws "
    "in the browser, the canvas is 600 × 600 pixels with a transparent background. Our clean-up finds the ink, cuts a "
    "square around it, adds the same margin as in the dataset and scales it to 256 × 256. A thin pen line becomes very "
    "thin after scaling, which hurts recognition, so the clean-up also makes thin lines thicker. Table 3.1 follows one "
    "drawing through the game.",
)
d.table("From the canvas to five guesses", [
    ["Step", "What happens", "Size"],
    ["1. Canvas", "The browser sends the drawing", "600 × 600 × 4"],
    ["2. Clean-up", "Crop, centre, thicken, black on white", "256 × 256 × 3"],
    ["3. Pre-processing", "Resize and normalise for CLIP", "3 × 224 × 224"],
    ["4. Patches", "196 patches plus [CLS]", "197 × 768"],
    ["5. ViT", "12 layers of self-attention", "197 × 768"],
    ["6. Projection", "Keep [CLS], project, length 1", "512"],
    ["7. Compare", "Text scores plus prototype scores", "345"],
    ["8. Softmax", "Keep the best five", "5"],
], [2200, 4400, 2186])
d.p("All eight steps take about 0.04 seconds on the laptop. This is the main part of the code that scores the classes (simplified from doodle.py); it is formula (2.6):")
d.code([
    "out = 100 * emb @ self.text.T",
    "out = out + alpha * 100 * (emb @ self.proto.T)",
    "p = out.softmax(-1)",
])
d.h2("The Four Modes")
d.p(
    "**Mode 1: the 20-second challenge.** The child picks a level and presses *New round*. The game shows a word in "
    "English with its Vietnamese name, for example *picture frame (khung ảnh)*. The child has 20 seconds to draw it. "
    "After every stroke, CLIP shows its five guesses and talks to the child, for example *“It looks like a "
    "clock… or a cookie?”* As soon as the first guess is the right word, the round is won. The faster the "
    "guess, the more points:",
)
d.equation(M("points = 10 + 90 × ") + FRAC(M("time left"), M("20")))
d.p(
    "The words are sorted into three levels by how often the AI recognised them in our tests (Section 4.3): easy "
    "(60% or more), medium (30% to 60%) and hard (below 30%). A game that cannot be won is not fun, so the "
    "experiments decide the levels. A leaderboard lets friends or classmates play against each other. In Figure 3.2, "
    "the AI recognised the picture frame after 3.8 seconds, and BLIP described the drawing.",
)
d.figure("app_game.png", "The 20-second challenge: the AI guessed the picture frame after 3.8 seconds", 15)
d.p(
    "**Mode 2: free drawing and asking the AI.** There is no word and no timer. The child can draw anything, ask BLIP "
    "to describe it, and ask questions in English such as *“does it have ears?”* (Figure 3.3). This is also "
    "practice in English. The child can type their own list of labels, even in Vietnamese, and CLIP chooses among "
    "them. The *Why this guess?* button shows a heatmap of the strokes that BLIP linked to the guessed word.",
)
d.figure("app_free.png", "Free drawing: CLIP guesses a cat, and BLIP answers questions in English", 13, 13)
d.p(
    "**Mode 3: the AI draws for you.** This mode works the other way: from text to image. The child types an animal or "
    "an object, in English or Vietnamese. CLIP turns the word into a text vector and compares it with the image vectors "
    "of all 13,800 drawings. This is image-text retrieval. If the word is one of the 345 classes, the search stays "
    "inside that class and returns its most typical drawing. Other words are searched in all drawings. In Figure 3.4, "
    "*“a motorcycle”* is not a class, but CLIP still found a motorbike, drawn by a player from Viet Nam. The "
    "drawing is redrawn stroke by stroke, in the order its author drew it, so the child can see how to draw it. BLIP "
    "then describes the result. The AI does not create a new drawing; it finds the best real one.",
)
d.figure("app_draw.png", "The AI draws for you: the word “a motorcycle” finds a real motorbike drawing", 15)
d.p(
    "**Mode 4: watch the AI think.** A real drawing from the test set is replayed in 20 steps, in the order the person "
    "drew it, while CLIP's guesses change (Figure 3.5). At the end, the app says after what share of the ink the first "
    "right guess appeared. This mode needs no drawing skill, so it is useful in a presentation.",
)
d.figure("app_replay.png", "Watch the AI think: CLIP recognises the cat from half of the ink", 15)
d.h2("Implementation")
d.p(
    "We wrote the program in Python with PyTorch, the Hugging Face Transformers library [12] and Gradio [13] for the "
    "web page. All models run in half precision on the M1 GPU, so CLIP and the three BLIP models fit in 8 GB of memory "
    "together. They are loaded once before the page opens, so the first player does not wait. Table 3.2 lists the "
    "main files.",
)
d.table("Main source files", [
    ["File", "Content"],
    ["app.py", "The web page and the four modes"],
    ["doodle.py", "Strokes and canvas to image, CLIP guesses, search by text"],
    ["vlm.py", "Wrappers for CLIP and the three BLIP models"],
    ["evaluate.py", "The experiments in Chapter 4"],
    ["figures.py", "The charts in Chapter 4"],
    ["e2e.py", "Plays the real app in Chrome to test it"],
    ["download.py", "Downloads the models and the drawings"],
], [2200, 6586])

d.h1("RESULTS")
d.h2("Test Set-up")
d.p(
    "All tests use the 10,350 test drawings (30 per class) that are never used to choose any setting. Top-1 means that "
    "the right word is the first guess, which is what wins a round. Top-5 means that it is among the five guesses on "
    "the screen. With 345 classes, random guessing gives 0.3% top-1.",
)
d.h2("Recognition without Training")
d.p(
    "First we compared three models and six ways to write the class name, with no example drawings (Figure 4.1 and "
    "Table 4.1).",
)
d.figure("models_chart.png", "Top-1 accuracy for three models and six ways to write the class name", 15)
d.table("Top-1 / top-5 accuracy (%) without example drawings", [
    ["Class name written as", "CLIP ViT-B/32", "CLIP ViT-B/16", "BLIP ITC"],
    ["bare label", "19.8 / 38.8", "22.0 / 40.8", "20.7 / 37.8"],
    ["“a photo of a …”", "19.6 / 40.4", "21.7 / 41.4", "20.9 / 37.4"],
    ["“a drawing of a …”", "22.6 / 43.8", "25.2 / 46.9", "21.8 / 39.1"],
    ["average of 5 sketch templates", "23.4 / 45.3", "**25.4 / 47.4**", "22.7 / 40.9"],
], [3000, 1929, 1929, 1928])
d.p(
    "All models recognise drawings far above chance without seeing a single drawing. The best setting, CLIP ViT-B/16 "
    "with five sketch templates, gets 25.4% right at the first guess and 47.4% in the top five. Telling the model "
    "that the picture is a drawing adds about three points, while *“a photo of a”* is no better than the "
    "bare label. ViT-B/16 cuts the image into smaller patches than ViT-B/32 and sees thin strokes better. We use "
    "CLIP ViT-B/16 with the five sketch templates in the game.",
    "Most mistakes are between classes that look the same in a few lines: mug and cup, sweater and t-shirt, cruise "
    "ship and speedboat (Figure 4.2). Some of them are hard for people too.",
)
d.figure("confusions.png", "The most frequent mistakes: a drawing of the true class (top) and of the class CLIP chose (bottom)", 15)
d.h2("Learning from a Few Drawings")
d.p("Next we added k example drawings per class with formula (2.6). Figure 4.3 and Table 4.2 show the results.")
d.figure("fewshot_chart.png", "Top-1 accuracy with k example drawings per class", 12.5)
d.table("Top-1 / top-5 accuracy (%) with k example drawings per class", [
    ["k", "Examples only", "Text + examples"],
    ["0", "–", "25.4 / 47.4 (text only)"],
    ["1", "18.8 / 35.9", "23.4 / 43.5"],
    ["2", "26.9 / 49.4", "31.1 / 55.6"],
    ["5", "36.0 / 62.6", "37.9 / 65.8"],
    ["10", "40.6 / 68.0", "**41.4 / 69.7**"],
], [1500, 3500, 3786])
d.p(
    "With ten drawings per class, top-1 rises from 25.4% to 41.4% and top-5 from 47.4% to 69.7%. One example alone is "
    "worse than the class name, because one drawing is a noisy picture of a class, while the name describes all of "
    "them. Text and examples together are always better than examples alone. The game uses ten examples per class "
    "and α = 4. In this setting, 81 words are easy, 158 medium and 106 hard.",
)
d.h2("Guessing While the Player Draws")
d.p(
    "In the game, the AI guesses before the drawing is finished. We cut real drawings at 10%, 20%, up to 100% of the "
    "ink and checked the guess at each point (Figure 4.4 and Table 4.3).",
)
d.figure("early_chart.png", "Left: top-1 accuracy when only part of the ink is drawn. Right: ink needed for the first right guess", 15)
d.table("Top-1 accuracy (%) when only part of the ink is drawn", [
    ["Ink drawn", "20%", "40%", "60%", "80%", "100%"],
    ["Text + 10 examples (game)", "0.6", "4.1", "13.8", "29.1", "43.1"],
    ["Text only", "0.7", "2.5", "8.6", "17.6", "25.8"],
], [3286, 1100, 1100, 1100, 1100, 1100])
d.p(
    "The AI is almost never right in the first half of a drawing, because the first strokes fit too many objects: a "
    "circle can be an apple, a clock or a face. Half of the recognised drawings need about 80% of the ink before the "
    "first right guess. But the game stops at the first right guess, so 54.8% of the drawings are right at some point "
    "while they are drawn, more than the 43.1% of finished drawings. Figure 4.5 shows four examples.",
)
d.figure("filmstrip.png", "Four test drawings replayed stroke by stroke. Green: right first guess; red: wrong", 15)
d.h2("Line Width")
d.p("We drew the same test drawings with different line widths (Table 4.4).")
d.table("Top-1 / top-5 accuracy (%) on 1,725 drawings with different line widths", [
    ["Line width (at 256 × 256)", "Top-1", "Top-5"],
    ["1 pixel", "24.2", "46.7"],
    ["3 pixels", "25.6", "46.6"],
    ["6 pixels", "**25.7**", "**48.0**"],
    ["10 pixels", "22.7", "43.2"],
    ["16 pixels", "17.2", "34.1"],
], [4386, 2200, 2200])
d.p(
    "Lines of 3 to 6 pixels work best. Very thick lines fill small details such as eyes and wheels and lose eight "
    "points. This is why the clean-up makes thin lines thicker and the pen has a fixed medium width.",
)
d.h2("BLIP on Drawings")
d.p("We tested BLIP on one drawing per class (Table 4.5).")
d.table("BLIP on 345 drawings", [
    ["Test", "Result"],
    ["The caption contains the class name", "18.8%"],
    ["The answer to “what is this a drawing of?” names the class", "16.8%"],
    ["CLIP proposes five words and BLIP picks one", "24.8% (CLIP alone: 24.9%)"],
], [5786, 3000])
d.p(
    "The exact test is strict. BLIP often names a close object, such as truck for car or boat for aircraft carrier. "
    "Letting BLIP choose among CLIP's five guesses does not help, because BLIP was fine-tuned on photos and is not "
    "more reliable on drawings. So in the game, BLIP explains and CLIP guesses. The heatmaps are useful: the word "
    "looks at the strokes that matter, such as the ears of the cat and the shell of the snail (Figure 4.6).",
)
d.figure("heatmaps_sketch.png", "Grad-CAM on BLIP's cross-attention for the word in “a drawing of a …”", 14)
d.h2("Speed")
d.table("Time per request on an Apple M1 (8 GB), average of 20 runs", [
    ["Request", "Seconds"],
    ["CLIP guess", "0.038"],
    ["BLIP caption", "0.467"],
    ["BLIP answer", "0.149"],
    ["BLIP heatmap", "0.153"],
], [5786, 3000])
d.p(
    "A guess takes 0.04 seconds, so the game answers after every stroke without any delay. Half a second for a BLIP "
    "caption is fine at the end of a round.",
)
d.h2("Test through the Real App")
d.p(
    "The tests above give the drawing directly to the model. A player instead draws with a mouse in the browser. To "
    "test the whole path, a script opened the app in Chrome and drew 60 real test drawings with mouse movements, "
    "stroke by stroke (Table 4.7).",
)
d.table("The same 60 drawings through the app and given directly to the model", [
    ["Path", "Top-1"],
    ["Drawn in the browser, with our clean-up", "38.3%"],
    ["Given directly to the model", "45.0%"],
], [5786, 3000])
d.p(
    "The app loses some accuracy. With only 60 drawings, one drawing is 1.7 points, so part of the gap is chance. We "
    "also tested the clean-up alone on 690 drawings: 42.3% against 42.9%, so the clean-up itself costs less than one "
    "point.",
)
d.h2("Live Demo")
d.p("In the demo, we play the game like a child would:")
d.numbered([
    "Mode 1: press *New round* on the easy level and draw the word. The guesses change after every stroke.",
    "Mode 3: type *“con mèo”*. The AI draws a cat stroke by stroke and shows the English word *cat*. Then type *“a motorcycle”*.",
    "Mode 2: draw a cat, ask BLIP to describe it, ask *“is it an animal?”* and show the heatmap.",
    "Mode 4: replay a bicycle and watch the AI change its mind.",
])

d.h1("CONCLUSION")
d.h2("Summary")
d.p(
    "In this project, we learned how CLIP and BLIP connect images with words. We then built DoodleMind, a drawing game "
    "for children. CLIP recognises 345 kinds of drawings it was never trained on, just from their names: 25.4% at the "
    "first guess without any training, and 41.4% with ten example drawings per class. It needs only 0.04 seconds per "
    "guess on a laptop. CLIP also finds drawings from a word, so the AI can draw for the child. BLIP describes the "
    "drawings, answers questions in English and shows which strokes it looked at.",
    "The game lets children practise drawing and learn English words, with an AI that answers at once. Every setting "
    "in the game, such as the prompts, the number of examples, the line width and the levels, comes from our tests.",
)
d.h2("Limitations")
d.bullets([
    "The AI is right about four times in ten, so children may sometimes feel that it is unfair.",
    "The models only understand English; Vietnamese is only used to show the names.",
    "The test drawings come from Quick, Draw!, mostly by players from English-speaking countries.",
    "BLIP's captions and answers are often not exact for drawings.",
    "We have not tested the game with children yet.",
])
d.h2("Future Work")
d.bullets([
    "Test the game with children in a real class and ask teachers for feedback.",
    "Let BLIP ask yes-or-no questions about the drawing to help the guess.",
    "Use the order of the strokes to guess earlier.",
    "Collect drawings from Vietnamese players and add local words such as *nón lá* or *bánh chưng*.",
    "Make a version for tablets, where children can draw with a finger.",
])

d.h1("REFERENCES", numbered=False)
d.refs([
    "T. Baltrušaitis, C. Ahuja, and L.-P. Morency, “Multimodal machine learning: A survey and taxonomy,” *IEEE Trans. Pattern Analysis and Machine Intelligence*, vol. 41, no. 2, pp. 423–443, 2019.",
    "A. Dosovitskiy et al., “An image is worth 16x16 words: Transformers for image recognition at scale,” in *Proc. Int. Conf. Learning Representations (ICLR)*, 2021.",
    "A. Vaswani et al., “Attention is all you need,” in *Advances in Neural Information Processing Systems (NeurIPS)*, 2017.",
    "A. Radford et al., “Learning transferable visual models from natural language supervision,” in *Proc. Int. Conf. Machine Learning (ICML)*, 2021.",
    "H. Wang, S. Ge, E. P. Xing, and Z. C. Lipton, “Learning robust global representations by penalizing local predictive power,” in *Advances in Neural Information Processing Systems (NeurIPS)*, 2019.",
    "W. Liang, Y. Zhang, Y. Kwon, S. Yeung, and J. Zou, “Mind the gap: Understanding the modality gap in multi-modal contrastive representation learning,” in *Advances in Neural Information Processing Systems (NeurIPS)*, 2022.",
    "R. Zhang et al., “Tip-Adapter: Training-free adaption of CLIP for few-shot classification,” in *Proc. European Conf. Computer Vision (ECCV)*, 2022.",
    "J. Li, D. Li, C. Xiong, and S. Hoi, “BLIP: Bootstrapping language-image pre-training for unified vision-language understanding and generation,” in *Proc. Int. Conf. Machine Learning (ICML)*, 2022.",
    "J. Devlin, M.-W. Chang, K. Lee, and K. Toutanova, “BERT: Pre-training of deep bidirectional Transformers for language understanding,” in *Proc. NAACL-HLT*, 2019.",
    "R. R. Selvaraju et al., “Grad-CAM: Visual explanations from deep networks via gradient-based localization,” in *Proc. IEEE Int. Conf. Computer Vision (ICCV)*, 2017.",
    "J. Jongejan, H. Rowley, T. Kawashima, J. Kim, and N. Fox-Gieg, “The Quick, Draw! A.I. experiment,” Google, 2016. [Online]. Available: https://github.com/googlecreativelab/quickdraw-dataset",
    "T. Wolf et al., “Transformers: State-of-the-art natural language processing,” in *Proc. EMNLP: System Demonstrations*, 2020.",
    "A. Abid et al., “Gradio: Hassle-free sharing and testing of ML models in the wild,” arXiv:1906.02569, 2019.",
])

d.h1("APPENDIX", numbered=False)
d.h2("How to Run the Program", numbered=False)
d.p("The program needs Python 3.12 and about 3 GB of free disk space. In the project folder, run:")
d.code([
    "python3.12 -m venv .venv",
    ".venv/bin/pip install -r requirements.txt",
    ".venv/bin/python download.py",
    ".venv/bin/python app.py",
])
d.p(
    "The first time, *download.py* downloads the models (about 2 GB) and the 13,800 drawings. Then open "
    "http://127.0.0.1:7860 in a web browser. To repeat the tests in Chapter 4 and draw the charts, run:",
)
d.code([
    ".venv/bin/python evaluate.py models style fewshot early blip speed",
    ".venv/bin/python figures.py",
])

SUMMARY = [
    "This project is about vision-language models, which connect pictures with words. We study two of them, CLIP and BLIP, and use them to build a drawing game for children.",
    "In the theory part, we learn how a Vision Transformer reads an image, how CLIP learns from 400 million images with captions, and how BLIP can also write captions and answer questions. We compare the two models and give each one a job.",
    "In the application part, we build DoodleMind. A child draws a word, and CLIP guesses the drawing after every stroke. The child can also type a word, and the AI finds a real drawing of it and draws it stroke by stroke. BLIP describes the drawings and answers questions in English. Every word is shown in English and Vietnamese, so the child practises drawing and English together.",
]
ABSTRACT = [
    "Drawing and learning English are good activities for children, and a computer that recognises drawings can make them more fun. We present DoodleMind, a drawing game built on two vision-language models. CLIP guesses the drawing after every stroke and finds real drawings from a word; BLIP describes the drawing, answers questions and shows which strokes it looked at.",
    "We tested the models on 10,350 real drawings from Google's Quick, Draw! dataset in 345 classes. Without any training, CLIP ViT-B/16 names the right class first for 25.4% of the drawings, against 0.3% by chance. Ten example drawings per class raise this to 41.4% (top five: 69.7%). A guess takes 0.04 seconds on an Apple M1 laptop, fast enough for a live game. We have not tested the game with children yet.",
]

ABBREV = [
    ("BLIP", "Bootstrapping Language-Image Pre-training"),
    ("CapFilt", "Captioning and Filtering"),
    ("CLIP", "Contrastive Language-Image Pre-training"),
    ("CLS", "Classification token"),
    ("Grad-CAM", "Gradient-weighted Class Activation Mapping"),
    ("ITC", "Image-Text Contrastive loss"),
    ("ITM", "Image-Text Matching loss"),
    ("LM", "Language Modelling loss"),
    ("ViT", "Vision Transformer"),
    ("VLM", "Vision-Language Model"),
    ("VQA", "Visual Question Answering"),
]

# --------------------------------------------------------------- template ----


def frag(xml):
    decl = " ".join(f'xmlns:{k}="{v}"' for k, v in NS.items())
    return list(etree.fromstring(f"<w:body {decl}>{xml}</w:body>".encode()))


def text(el):
    return "".join(el.itertext())


def set_text(p, new):
    """Keep the paragraph and the format of its first text run, replace the text."""
    rs = [r for r in p.iter(W + "r") if r.find(W + "t") is not None]
    rs[0].find(W + "t").text = new
    rs[0].find(W + "t").set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    for r in rs[1:]:
        r.getparent().remove(r)


def entry(style, label, name, last=False, first_instr=None):
    tabs = '<w:tabs><w:tab w:val="clear" w:pos="9111"/><w:tab w:val="right" w:leader="dot" w:pos="8777"/></w:tabs>' if style.startswith("TOC") else '<w:tabs><w:tab w:val="right" w:leader="dot" w:pos="8777"/></w:tabs>'
    begin = (f'<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> {first_instr} </w:instrText></w:r>'
             '<w:r><w:fldChar w:fldCharType="separate"/></w:r>') if first_instr else ""
    end = '<w:r><w:fldChar w:fldCharType="end"/></w:r>' if last else ""
    return (f'<w:p><w:pPr><w:pStyle w:val="{style}"/>{tabs}</w:pPr>{begin}<w:hyperlink w:anchor="{name}" w:history="1">'
            f'<w:r><w:rPr><w:noProof/></w:rPr><w:t xml:space="preserve">{esc(label)}</w:t></w:r><w:r><w:rPr><w:noProof/><w:webHidden/></w:rPr><w:tab/></w:r>'
            f'<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> PAGEREF {name} \\h </w:instrText></w:r>'
            '<w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:rPr><w:noProof/></w:rPr><w:t></w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r>'
            f'</w:hyperlink>{end}</w:p>')


def field_list(style, instr, items):
    return "".join(entry(style if not isinstance(style, list) else style[k], lab, nm, k == len(items) - 1, instr if k == 0 else None)
                   for k, (lab, nm) in enumerate(items))


def build():
    z = zipfile.ZipFile(TEMPLATE)
    files = {n: z.read(n) for n in z.namelist()}
    root = etree.fromstring(files["word/document.xml"])
    body = root.find(W + "body")
    kids = list(body)

    def find(pred, start=0):
        for k in range(start, len(kids)):
            if pred(kids[k]):
                return k
        raise ValueError("not found")

    # cover pages, summary and abstract titles
    for el in kids:
        if el.tag == W + "p":
            t = text(el).strip()
            if t == OLD_TITLE:
                set_text(el, TITLE)
            elif t == OLD_TITLE.upper():
                set_text(el, TITLE.upper())
            elif t.startswith("The charts were produced"):
                set_text(el, "The charts, diagrams and screenshots were produced by our own programs. The drawings come from Google's Quick, Draw! dataset, published under the CC BY 4.0 licence, and the dog photograph in Figure 2.2 is from the Flickr30k dataset. Every external source is cited in the text and listed in the References.")

    # cover pages: put the names last, just above the city and year
    for title in [el for el in body if el.tag == W + "p" and text(el).strip() == TITLE]:
        names = []
        el = title.getprevious()
        while el is not None and not text(el).strip().startswith("Tran Quoc Bao"):
            el = el.getprevious()
        names = [el, el.getnext()]
        blank = names[1].getnext()
        city = title.getnext()
        while not text(city).strip().startswith("HO CHI MINH CITY"):
            city = city.getnext()
        for n in (names[0], names[1], blank):
            city.addprevious(n)
        if text(names[0].getprevious()).strip():  # right under the instructor: leave a gap
            names[0].find(f"{W}pPr/{W}spacing").set(W + "before", "360")

    def replace_block(first_text, n_old, new_texts, keywords):
        k = find(lambda e: text(e).strip().startswith(first_text))
        paras = kids[k:k + n_old]
        for p, t in zip(paras, new_texts):
            set_text(p, t)
        kw = find(lambda e: text(e).strip().startswith("Keywords:"), k)
        r = [x for x in kids[kw].iter(W + "r")]
        r[-1].find(W + "t").text = " " + keywords
        return k

    replace_block("This project is about face landmarks", 3, SUMMARY, "vision-language models, CLIP, BLIP, drawing game, children.")
    replace_block("Sleepy drivers are dangerous", 2, ABSTRACT, "CLIP, BLIP, zero-shot, few-shot, sketch recognition, Quick, Draw!.")

    # table of contents and the two lists
    kids = list(body)
    toc_title = find(lambda e: text(e).strip() == "TABLE OF CONTENTS")
    lof_head = find(lambda e: text(e).strip() == "LIST OF FIGURES", toc_title + 1)
    lot_head = find(lambda e: text(e).strip() == "LIST OF TABLES", lof_head + 1)
    abbr_head = find(lambda e: text(e).strip() == "LIST OF ABBREVIATIONS", lot_head + 1)
    front = [(1, "LIST OF FIGURES", "_Toc396100501"), (1, "LIST OF TABLES", "_Toc396100502"), (1, "LIST OF ABBREVIATIONS", "_Toc396100503")]
    toc = front + d.toc
    toc_xml = "".join(entry(f"TOC{lv}", lab, nm, k == len(toc) - 1, 'TOC \\o "1-3" \\h \\z \\u' if k == 0 else None) for k, (lv, lab, nm) in enumerate(toc))
    lof_xml = field_list("TableofFigures", 'TOC \\h \\z \\c "Figure"', d.lof)
    lot_xml = field_list("TableofFigures", 'TOC \\h \\z \\c "Table"', d.lot)
    for a, b, xml in ((abbr_head, None, None), (lot_head + 1, abbr_head, lot_xml), (lof_head + 1, lot_head, lof_xml), (toc_title + 1, lof_head, toc_xml)):
        if xml is None:
            continue
        for el in kids[a:b]:
            body.remove(el)
        anchor = kids[b]
        for el in frag(xml):
            anchor.addprevious(el)

    # abbreviations table
    kids = list(body)
    abbr_head = find(lambda e: text(e).strip() == "LIST OF ABBREVIATIONS")
    tbl = kids[abbr_head + 1]
    rows = tbl.findall(W + "tr")
    for r in rows[1:]:
        tbl.remove(r)
    from copy import deepcopy
    proto = rows[0]
    for k, (ab, full) in enumerate(ABBREV):
        r = proto if k == 0 else deepcopy(proto)
        cells = r.findall(W + "tc")
        set_text(cells[0].find(W + "p"), ab)
        set_text(cells[1].find(W + "p"), full)
        if k:
            tbl.append(r)

    # body: replace everything after the front-matter section break
    kids = list(body)
    intro = find(lambda e: e.tag == W + "p" and text(e).strip() == "INTRODUCTION" and e.find(f"{W}pPr/{W}pStyle") is not None
                 and e.find(f"{W}pPr/{W}pStyle").get(W + "val") == "Heading1")
    final = kids[-1]
    assert final.tag == W + "sectPr"
    for el in kids[intro:-1]:
        body.remove(el)
    for el in frag("".join(d.x)):
        final.addprevious(el)

    files["word/document.xml"] = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)

    # pictures: drop the old body images, add ours
    rels = etree.fromstring(files["word/_rels/document.xml.rels"])
    used = set(re.findall(rb'r:(?:embed|id)="([^"]+)"', files["word/document.xml"]))
    for hdr in [n for n in files if n.startswith("word/_rels/header")]:
        pass
    for rel in list(rels):
        if rel.get("Type").endswith("/image") and rel.get("Id").encode() not in used:
            target = "word/" + rel.get("Target")
            files.pop(target, None)
            rels.remove(rel)
    RNS = "http://schemas.openxmlformats.org/package/2006/relationships"
    for rid, f in d.images:
        el = etree.SubElement(rels, "{%s}Relationship" % RNS)
        el.set("Id", rid)
        el.set("Type", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image")
        el.set("Target", f"media/dm_{f}")
        files[f"word/media/dm_{f}"] = (FIG / f).read_bytes()
    files["word/_rels/document.xml.rels"] = etree.tostring(rels, xml_declaration=True, encoding="UTF-8", standalone=True)
    ct = files["[Content_Types].xml"].decode()
    if 'Extension="png"' not in ct:
        ct = ct.replace("<Default ", '<Default Extension="png" ContentType="image/png"/><Default ', 1)
    files["[Content_Types].xml"] = ct.encode()

    core = files["docProps/core.xml"].decode().replace(OLD_TITLE, TITLE)
    core = re.sub(r"2026-12-02T17:00:00Z", "2026-12-13T09:00:00Z", core)
    files["docProps/core.xml"] = core.encode()

    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as out:
        for n, b in files.items():
            out.writestr(n, b)
    print(OUT, f"{len(d.lof)} figures, {len(d.lot)} tables, {len(d.toc)} headings")


if __name__ == "__main__":
    build()
