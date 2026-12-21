"""Diagrams for the theory slides: ViT tokens, attention masks, connectors."""
from diagrams import S, V, L, X, N, G, W_

GRAY = "#4b5563"


def vit():
    import base64, io
    from PIL import Image
    src = Image.open("/Users/apple/study/CV/vlm-project/data/images/1009434119.jpg").convert("RGB")
    img = src.crop((120, 15, 435, 330)).resize((224, 224), Image.LANCZOS)

    def uri(im, size=None):
        if size: im = im.resize(size, Image.LANCZOS)
        b = io.BytesIO(); im.save(b, "PNG")
        return "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()

    def put(x, y, w, h, im, size=None):
        s.o.append(f'<image x="{x}" y="{y}" width="{w}" height="{h}" href="{uri(im, size)}"/>')

    patch = lambda k: img.crop(((k % 14) * 16, (k // 14) * 16, (k % 14) * 16 + 16, (k // 14) * 16 + 16))
    s = S(1000, 370)
    # 1. the real photo with the 14 x 14 cut lines
    put(15, 50, 150, 150, img, (448, 448))
    s.text(90, 222, "Image 224 × 224", 14, "middle", True)
    s.text(90, 240, "real photo", 12, "middle", color=GRAY)
    s.arrow((172, 125), (190, 125))
    # 2. exploded patches
    for k in range(196):
        put(190 + (k % 14) * 12, 44 + (k // 14) * 12, 9.6, 9.6, patch(k), (32, 32))
    s.text(274, 222, "cut into 14 × 14 = 196 patches", 14, "middle", True)
    s.text(274, 240, "of 16 × 16 pixels", 12, "middle", color=GRAY)
    s.arrow((362, 125), (385, 125))
    s.box(387, 87, 170, 76, "Linear projection", L, 15, True, "each patch → 768 numbers\n+ position embedding")
    s.arrow((557, 125), (583, 125))
    s.box(585, 67, 170, 116, "Transformer\nencoder", V, 16, True, "12 layers of\nself-attention + MLP")
    s.arrow((755, 125), (781, 125))
    s.box(783, 87, 200, 76, "[CLS] output", X, 15, True, "768 → 512 projection\n= image vector")
    # 3. token sequence with the real patch pictures
    x0 = 300
    s.box(x0, 268, 50, 50, "[CLS]", X, 12, True)
    picks = [(0, "p1"), (1, "p2"), (2, "p3"), (None, "…"), (61, "p62"), (None, "…"), (195, "p196")]
    for i, (k, lab) in enumerate(picks):
        x = x0 + 60 + i * 58
        if k is None:
            s.text(x + 25, 300, "…", 18, "middle", True)
        else:
            put(x, 268, 50, 50, patch(k), (64, 64))
            s.o.append(f'<rect x="{x}" y="268" width="50" height="50" fill="none" stroke="#b45309" stroke-width="1.5"/>')
            s.text(x + 25, 334, lab, 12, "middle", color=GRAY)
    s.o.append(f'<line x1="{x0}" y1="258" x2="{x0 + 60 + 6 * 58 + 50}" y2="258" stroke="#374151" stroke-width="1.5"/>')
    s.arrow((472, 163), (472, 256), dash=True)
    s.arrow((670, 258), (670, 186), dash=True)
    s.text(x0 + 225, 356, "Sequence fed to the Transformer: [CLS] + 196 patch tokens = 197 tokens (p62 shows the dog's face)", 12.5, "middle", color=GRAY)
    s.save("theory_vit")


def attention():
    s = S(1000, 330)
    words = ["a", "cat", "on", "a", "mat"]

    def grid(x0, title, sub, rows, cols, filled, color, collabels, rowlabels):
        s.text(x0 + 130, 28, title, 17, "middle", True)
        s.text(x0 + 130, 48, sub, 12.5, "middle", color=GRAY)
        cw = 34
        gx = x0 + 130 - cols * cw / 2 + 15
        for j, t in enumerate(collabels):
            s.text(gx + j * cw + cw / 2, 82, t, 12, "middle", color=GRAY)
        for i, t in enumerate(rowlabels):
            s.text(gx - 8, 106 + i * cw + 4, t, 12, "end", color=GRAY)
            for j in range(cols):
                s.box(gx + j * cw, 90 + i * cw, cw - 3, cw - 3, "", color if filled(i, j) else W_)
    grid(10, "Self-attention", "every token sees every token", 5, 5, lambda i, j: True, V, words, words)
    grid(345, "Causal self-attention", "a word sees only earlier words", 5, 5, lambda i, j: j <= i, L, words, words)
    grid(680, "Cross-attention", "text asks (Q), image answers (K, V)", 5, 6, lambda i, j: True, X,
         ["p1", "p2", "p3", "p4", "…", "p576"], words)
    s.text(140, 290, "ViT, BLIP text encoder", 13, "middle", True)
    s.text(475, 290, "CLIP text encoder, BLIP decoder", 13, "middle", True)
    s.text(810, 290, "BLIP ITM encoder and decoder", 13, "middle", True)
    s.text(500, 320, "Coloured cell: the row token may look at the column token.", 13, "middle", color=GRAY)
    s.save("theory_attention")


def connectors():
    s = S(1000, 370)
    cols = [
        ("CLIP", "2021", ("Image encoder", "ViT or ResNet"), ("Linear projection", "+ dot product"), ("Text encoder", "12-layer Transformer"), "similarity score"),
        ("BLIP", "2022", ("Image encoder", "ViT-B/16 or ViT-L/16"), ("Cross-attention", "in every text layer"), ("BERT-style text", "encoder / decoder"), "score, caption, answer"),
        ("BLIP-2", "2023", ("Frozen image encoder", "ViT-g"), ("Q-Former", "32 learned queries"), ("Frozen LLM", "OPT or FlanT5"), "free text"),
        ("LLaVA", "2023", ("CLIP ViT-L/14", "frozen"), ("Projection", "linear, MLP in v1.5"), ("LLM", "Vicuna"), "chat answers"),
    ]
    for k, (name, year, img, con, lang, out) in enumerate(cols):
        x = 15 + k * 245
        s.text(x + 110, 26, name, 18, "middle", True)
        s.text(x + 110, 45, year, 12.5, "middle", color=GRAY)
        s.box(x, 270, 220, 60, img[0], V, 14, True, img[1])
        s.box(x, 170, 220, 60, con[0], X, 14, True, con[1])
        s.box(x, 70, 220, 60, lang[0], L, 14, True, lang[1])
        s.arrow((x + 110, 270), (x + 110, 232))
        if k == 0:
            s.arrow((x + 110, 130), (x + 110, 168))
        else:
            s.arrow((x + 110, 170), (x + 110, 132))
        s.text(x + 110, 352, "output: " + out, 13, "middle", color=GRAY, italic=True)
    s.save("theory_connectors")


for f in (vit, attention, connectors):
    f()
