"""
Figure: the three bottlenecks as a concept diagram. Left: three input lines with a short label each; middle: a
bottleneck (the lines are squeezed through a narrow neck); right: answer accuracy (EM / SM).
图：三个瓶颈的概念图。左边三条输入线，各带简短标签；中间是瓶颈（三条线被挤过窄颈）；右边是答案准确率（EM / SM）。

Numbers (hard-coded, with their sources) / 数字（写死在下面，并注明来源）:
    - Phase 1 ReAct run (vLLM, Wiki2 test, 1258 questions), scripts/analysis/analyze_ranks.py:
      61.1% of relevant entities
      are not in the top 1000 of any Search; 1.3% are in the top 3 of some Search.
      Phase 1 ReAct 运行（vLLM，Wiki2 测试集，1258 题），scripts/analysis/analyze_ranks.py。
    - TRQA paper (Oracle retrieval, Wiki2): GPT-5.2 EM 27.11.   TRQA 论文（Oracle 检索，Wiki2）。

Usage / 用法:
    python report/scripts/fig_bottlenecks.py      ->  report/figures/fig_bottlenecks.pdf / .png
"""

from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, PathPatch
from matplotlib.path import Path as MplPath

OUT = Path(__file__).resolve().parents[1] / "figures"

# Categorical slots 1-3 (validated; slots 2 and 3 are below 3:1 contrast, so every line carries a text label).
# 分类色 1-3（已验证；2、3 号对白底对比度不足 3:1，所以每条线都有文字标签）。
C1, C2, C3 = "#257de0", "#f47230", "#00b894"
INK, INK2, EDGE, FILL = "#191919", "#707070", "#8c8c8c", "#f1f1f1"

# (colour, label, short evidence) per input line, top to bottom / 每条输入线（从上到下）：颜色、标签、简短证据
LINES = [
    (C1, "Retrieval", "61% of relevant entities never retrieved"),
    (C2, "Ranking", "only 1.3% reach the top 3"),
    (C3, "Reasoning", "oracle passages: EM 27 (GPT-5.2)"),
]
Y_IN = [80, 50, 20]
Y_MID, NECK = 50, 5.5  # centre and half height of the neck / 窄颈的中心和一半高度
X_START, X_MOUTH, X_NECK0, X_NECK1, X_EXIT = 33, 45, 62, 73, 77
MOUTH = 42  # half height of the mouth / 宽口的一半高度


def outline(sign):
    """One side of the bottle (sign +1 = top, -1 = bottom) as a smooth curve.   瓶子一侧的平滑曲线。"""
    y = lambda d: Y_MID + sign * d  # noqa: E731
    verts = [
        (X_MOUTH, y(MOUTH)),
        (X_MOUTH + 10, y(MOUTH)),
        (X_NECK0 - 8, y(NECK)),
        (X_NECK0, y(NECK)),
        (X_NECK1, y(NECK)),
        (X_NECK1 + 2, y(NECK)),
        (X_EXIT - 1, y(NECK + 2.5)),
        (X_EXIT, y(NECK + 3)),
    ]
    codes = [MplPath.MOVETO, MplPath.CURVE4, MplPath.CURVE4, MplPath.CURVE4, MplPath.LINETO]
    codes += [MplPath.CURVE4, MplPath.CURVE4, MplPath.CURVE4]
    return verts, codes


def main():
    fig = plt.figure(figsize=(9, 3.3))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 100)
    ax.set_ylim(2, 98)
    ax.axis("off")

    # Bottle: filled shape, outlined only along the two sides / 瓶子：填充形状，只描两侧的边
    top_v, top_c = outline(+1)
    bot_v, bot_c = outline(-1)
    fill_v = top_v + bot_v[::-1] + [top_v[0]]
    fill_c = (
        top_c + [MplPath.LINETO] + [MplPath.CURVE4] * 3 + [MplPath.LINETO] + [MplPath.CURVE4] * 3 + [MplPath.CLOSEPOLY]
    )
    ax.add_patch(PathPatch(MplPath(fill_v, fill_c), fc=FILL, ec="none", zorder=0))
    for v, c in ((top_v, top_c), (bot_v, bot_c)):
        ax.add_patch(PathPatch(MplPath(v, c), fc="none", ec=EDGE, lw=1.3, capstyle="round", zorder=1))

    # Input lines: straight up to the mouth, then the bottle's own curve scaled towards the centre, so each line
    # stays inside the outline and runs parallel to it.
    # 输入线：到瓶口之前是直线，之后沿瓶身曲线按比例向中心缩放，所以每条线都在轮廓内，并与轮廓平行。
    for (color, label, evidence), y in zip(LINES, Y_IN, strict=True):
        f = (y - Y_MID) / MOUTH
        side = [(x, Y_MID + f * (yy - Y_MID)) for x, yy in top_v[:5]]  # mouth -> curve -> neck end
        verts = [(X_START, y)] + side
        codes = [MplPath.MOVETO, MplPath.LINETO, MplPath.CURVE4, MplPath.CURVE4, MplPath.CURVE4, MplPath.LINETO]
        ax.add_patch(PathPatch(MplPath(verts, codes), fc="none", ec=color, lw=2.6, capstyle="round", zorder=2))
        ax.plot(X_START, y, "o", ms=7, color=color, zorder=3)
        ax.text(X_START - 2.5, y + 3.2, label, ha="right", va="center", fontsize=11, weight="bold", color=INK)
        ax.text(X_START - 2.5, y - 4.2, evidence, ha="right", va="center", fontsize=8.5, color=INK2)

    # Output and accuracy / 输出与准确率
    ax.add_patch(
        FancyArrowPatch(
            (X_NECK1 + 1, Y_MID),
            (85, Y_MID),
            arrowstyle="-|>",
            mutation_scale=13,
            lw=1.5,
            color=INK,
            shrinkA=0,
            shrinkB=0,
            zorder=2,
        )
    )
    ax.text(86.5, Y_MID + 2.5, "EM / SM", ha="left", va="center", fontsize=15, weight="bold", color=INK)
    ax.text(86.5, Y_MID - 6.5, "answer accuracy", ha="left", va="center", fontsize=8.5, color=INK2)

    OUT.mkdir(parents=True, exist_ok=True)
    for ext in ("pdf", "png"):
        fig.savefig(OUT / f"fig_bottlenecks.{ext}", dpi=200, bbox_inches="tight")
    print(f"Wrote {OUT / 'fig_bottlenecks.pdf'} and .png")


if __name__ == "__main__":
    main()
