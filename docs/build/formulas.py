"""Render the slide formulas as LaTeX-style images (matplotlib mathtext, Computer Modern)."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pathlib import Path
FIG = Path(__file__).resolve().parents[2] / "figures"
plt.rcParams["mathtext.fontset"] = "cm"

EQ = {
    "eq_attention": r"$\mathrm{Attention}(Q,K,V)=\mathrm{softmax}\left(\frac{QK^{\top}}{\sqrt{d}}\right)V$",
    "eq_clip": r"$\mathcal{L}=\frac{1}{2}\left(\mathcal{L}_{I\rightarrow T}+\mathcal{L}_{T\rightarrow I}\right),\quad"
               r"\mathcal{L}_{I\rightarrow T}=-\frac{1}{N}\sum_{i=1}^{N}\log\frac{\exp(s_{ii})}{\sum_{j=1}^{N}\exp(s_{ij})},\quad"
               r"s_{ij}=\frac{\cos(I_i,T_j)}{\tau}$",
    "eq_blip": r"$\mathcal{L}_{\mathrm{BLIP}}=\mathcal{L}_{\mathrm{ITC}}+\mathcal{L}_{\mathrm{ITM}}+\mathcal{L}_{\mathrm{LM}}$",
    "eq_logit": r"$\mathrm{logit}_c=100\cdot\cos(x,t_c)+\alpha\cdot100\cdot\cos(x,p_c),\quad\alpha=4$",
}
for name, tex in EQ.items():
    fig = plt.figure(figsize=(0.01, 0.01))
    fig.text(0, 0, tex, fontsize=28, color="#1F2933")
    fig.savefig(FIG / f"{name}.png", dpi=300, transparent=True, bbox_inches="tight", pad_inches=0.04)
    plt.close(fig); print(name)
