set -e
cd "$(dirname "$0")/../.."
export SKILL="/Users/apple/Library/Application Support/Claude/local-agent-mode-sessions/skills-plugin/13113fcf-6c7f-469d-ac5d-3a5c15399e70/ea29e586-556b-4c41-bec3-be48fbc6caf4/skills/pptx"
export NODE_PATH=/Users/apple/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules
node docs/build/slides_theory.js
uv run -q --with defusedxml --with lxml --with python-pptx --with pillow python "$SKILL/scripts/office/validate.py" docs/Slides_CLIP_BLIP_Theory.pptx
S=/private/tmp/claude-501/s/748022443262/scratchpad
mkdir -p $S/ql3; qlmanage -p -o $S/ql3 docs/Slides_CLIP_BLIP_Theory.pptx >/dev/null 2>&1
cd $S; cat > ql.py <<'P'
from playwright.sync_api import sync_playwright
from PIL import Image
import glob,io,os
with sync_playwright() as p:
    b=p.chromium.launch(channel="chrome"); g=b.new_page(viewport={"width":976,"height":600})
    g.goto("file://"+os.path.abspath(glob.glob("ql3/*/Preview.html")[0])); g.wait_for_timeout(1500)
    ims=[Image.open(io.BytesIO(e.screenshot())).convert("RGB") for e in g.query_selector_all("div.slide")]; b.close()
print(len(ims))
for k in range(0,len(ims),8):
    W=Image.new("RGB",(1930,4*548),"gray")
    for i,m in enumerate(ims[k:k+8]): W.paste(m.resize((960,540)),(i%2*968,i//2*548))
    W.save(f"theory{k//8}.png")
P
uv run -q --with playwright --with pillow python ql.py
