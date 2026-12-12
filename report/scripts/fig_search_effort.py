"""
Figure: search effort and entities seen on the dev set (400 questions), drawn like Figure 4 of the TRQA paper.
图：dev 集（400 题）上的搜索量与看到的实体，画法参照 TRQA 论文的 Figure 4。

    (a) retrieval coverage group: number of Search steps per question against the number of gold entities of
        the question (mean per bin of gold entities).
        检索覆盖组：每题 Search 步数 对 该题 gold 实体数（每个 gold 实体数区间的平均值）。
    (b) entity exposure group: mean number of distinct entities seen per question against the number of Search
        steps, on a log scale: gold entities (relevant, solid) and distractor entities (all other entities,
        dashed) among the passages shown at all Search steps. Questions without a Search are left out of (b).
        实体曝光组：每题看到的不同实体数的平均值 对 Search 步数（对数纵轴）：所有 Search 步骤展示的段落里的
        gold 实体（相关，实线）和干扰实体（其余所有实体，虚线）。没有 Search 的题不画进 (b)。
    Entity of a passage = dra.evaluation.entity_id (same as the official extract_entity_id); gold entities =
    entities of the passages in the qrels. A point is drawn at the mean x of the questions in its bin; bins with
    fewer than MIN_BIN questions are left out.
    段落的实体 = dra.evaluation.entity_id（与官方 extract_entity_id 相同）；gold 实体 = qrels 里段落的实体。
    每个点画在该区间题目的平均 x 处；题数少于 MIN_BIN 的区间不画。

Layout for acmart: a figure* at \\textwidth (7 in), text in Libertinus Serif (the open version of the Linux
Libertine used by acmart; fonts/ holds the font files and their licence, OFL.txt), fonts embedded in the PDF.
Include with \\includegraphics[width=\\textwidth]{figures/fig_search_effort.pdf}, so the text keeps its size.
acmart 排版：figure*，宽 \\textwidth（7 英寸）；文字用 Libertinus Serif（acmart 所用 Linux Libertine 的开源版本；
fonts/ 里是字体文件及其许可证 OFL.txt），字体嵌入 PDF。用 width=\\textwidth 插入，文字保持原大小。

Usage / 用法:
    python report/scripts/fig_search_effort.py      ->  report/figures/fig_search_effort.pdf / .png
"""

import json
import sys
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
from matplotlib import font_manager
from matplotlib.lines import Line2D
from matplotlib.ticker import FixedLocator, NullLocator

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "scripts" / "analysis"), str(ROOT / "src")]

from bottleneck_table import load_qrels  # noqa: E402

from dra.evaluation import entity_id  # noqa: E402

DEV = ROOT / "results" / "autodl_dev400"
QRELS_DEV = ROOT / "dev" / "trec_qrels_wiki2_dev400.txt"
OUT = ROOT / "report" / "figures" / "fig_search_effort"

# Categorical palette (validated), fixed order. Each configuration keeps its own colour, so the baseline is the
# same blue in both panels and no colour is reused for a different configuration.
# 分类调色板（已验证），固定顺序。每个配置有自己的颜色：基线在两图里是同一个蓝色，不同配置不重复用色。
BASE = ("ReAct baseline", DEV / "1_baseline" / "baseline" / "dev_baseline.jsonl", "#257de0", "o")
COVERAGE = [
    BASE,
    ("+ seen-document memory", DEV / "2_coverage" / "memory_v2" / "dev_memory_v2.jsonl", "#f47230", "s"),
    ("+ stagnation controller", DEV / "2_coverage" / "controller" / "dev_controller.jsonl", "#00b894", "^"),
    ("+ rank fusion", DEV / "2_coverage" / "fusion" / "dev_fusion.jsonl", "#f2a600", "D"),
]
EXPOSURE = [
    BASE,
    ("+ rerank", DEV / "3_exposure" / "rerank" / "dev_rerank.jsonl", "#ee7fac", "v"),
    ("+ top-5", DEV / "3_exposure" / "topk5" / "dev_topk5.jsonl", "#008a17", "P"),
    ("+ top-10", DEV / "3_exposure" / "topk10" / "dev_topk10.jsonl", "#6a4ce2", "X"),
    ("+ skip seen passages", DEV / "3_exposure" / "skip_passage" / "dev_skip_passage.jsonl", "#ec4647", "h"),
]

# Bins (inclusive ranges) / 区间（含两端）
GOLD_BINS = [(1, 2), (3, 4), (5, 6), (7, 9), (10, 12), (13, 15), (16, 18), (19, 21)]
SEARCH_BINS = [(1, 1), (2, 2), (3, 3), (4, 4), (5, 5), (6, 7), (8, 10), (11, 15), (16, 20)]
MIN_BIN = 10

INK, INK2, GRID = "#191919", "#5c5c5c", "#e8e8e8"


def setup_style():
    for f in sorted((HERE / "fonts").glob("*.otf")):
        font_manager.fontManager.addfont(str(f))
    mpl.rcParams.update(
        {
            "font.family": "Libertinus Serif",
            "mathtext.fontset": "custom",
            "mathtext.rm": "Libertinus Serif",
            "font.size": 8,
            "axes.titlesize": 8.5,
            "axes.labelsize": 8,
            "xtick.labelsize": 7.5,
            "ytick.labelsize": 7.5,
            "legend.fontsize": 7.5,
            "axes.edgecolor": INK2,
            "axes.labelcolor": INK,
            "axes.linewidth": 0.6,
            "xtick.color": INK2,
            "ytick.color": INK2,
            "xtick.major.width": 0.6,
            "ytick.major.width": 0.6,
            "xtick.major.size": 2.5,
            "ytick.major.size": 2.5,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "grid.color": GRID,
            "grid.linewidth": 0.5,
            "axes.axisbelow": True,
            "lines.linewidth": 1.4,
            "lines.markersize": 3.8,
            "pdf.fonttype": 42,
        }
    )


def per_question(path, gold):
    rows = []
    for line in path.open(encoding="utf-8"):
        r = json.loads(line)
        gold_entities = {entity_id(p) for p in gold.get(r["query_id"], ())}
        steps = [s for s in r.get("reasoning_path", []) if s.get("action_type") == "search"]
        seen = {entity_id(d) for s in steps for d in (s.get("doc_ids") or [])}
        rows.append((len(gold_entities), len(steps), len(seen & gold_entities), len(seen - gold_entities)))
    return np.array(rows, dtype=float)


def binned(x, ys, bins):
    """Mean x and mean of each y per bin, and the bin size.   每个区间的平均 x、各 y 的平均值和题数。"""
    out = []
    for lo, hi in bins:
        m = (x >= lo) & (x <= hi)
        if m.sum() >= MIN_BIN:
            out.append((x[m].mean(), *[y[m].mean() for y in ys], int(m.sum())))
    return np.array(out)


def marker_style(color):
    # White ring around each marker, so overlapping points stay apart / 标记外加白边，重叠的点也能分开
    return {"color": color, "markeredgecolor": "white", "markeredgewidth": 0.6}


def main():
    setup_style()
    gold = load_qrels(QRELS_DEV)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.0, 2.55), gridspec_kw={"wspace": 0.22})

    # (a) Retrieval coverage / 检索覆盖
    print("(a) mean gold entities : mean searches (n)")
    for label, path, color, marker in COVERAGE:
        n_gold, n_search, _, _ = per_question(path, gold).T
        a = binned(n_gold, [n_search], GOLD_BINS)
        print(f"  {label}: " + "  ".join(f"{x:.1f}:{y:.2f}({n:.0f})" for x, y, n in a))
        ax1.plot(a[:, 0], a[:, 1], "-", marker=marker, label=label, **marker_style(color))
    ax1.set_xlabel("Number of gold entities")
    ax1.set_ylabel("Number of searches")
    ax1.set_title("(a) Retrieval coverage: searches vs. gold entities", loc="left")
    ax1.set_xlim(0, 21)
    ax1.set_ylim(0, 10)
    ax1.set_xticks(range(0, 21, 5))

    # (b) Entity exposure / 实体曝光
    print("(b) mean searches : gold seen / distractors seen (n)")
    for label, path, color, marker in EXPOSURE:
        _, n_search, gold_seen, distractor_seen = per_question(path, gold).T
        b = binned(n_search, [gold_seen, distractor_seen], SEARCH_BINS)
        print(f"  {label}: " + "  ".join(f"{x:.1f}:{g:.2f}/{d:.2f}({n:.0f})" for x, g, d, n in b))
        ax2.plot(b[:, 0], b[:, 2], "--", marker=marker, label=label, **marker_style(color))
        ax2.plot(b[:, 0], b[:, 1], "-", marker=marker, **marker_style(color))
    ax2.set_yscale("log")
    ticks = [0.03, 0.1, 0.3, 1, 3, 10, 30]
    ax2.yaxis.set_major_locator(FixedLocator(ticks))
    ax2.yaxis.set_minor_locator(NullLocator())
    ax2.set_yticklabels([f"{t:g}" for t in ticks])
    ax2.set_ylim(0.03, 40)
    ax2.set_xlim(0.5, 9.5)
    ax2.set_xticks(range(1, 10))
    ax2.set_xlabel("Number of searches")
    ax2.set_ylabel("Mean entities seen (log scale)")
    ax2.set_title("(b) Entity exposure: entities seen vs. searches", loc="left")

    # Line-style key inside (b), in its empty bottom strip / 线型说明放在 (b) 底部的空白处
    kinds = [
        Line2D([], [], color=INK2, ls="--", label="distractor entities"),
        Line2D([], [], color=INK2, ls="-", label="gold entities"),
    ]
    ax2.add_artist(
        ax2.legend(handles=kinds, loc="lower left", ncol=2, frameon=False, handlelength=2.2, borderaxespad=0.2)
    )

    # One legend of the configurations under each panel; solid handles, as the line style is keyed above
    # 每图下方一个配置图例；线型已在上面说明，所以这里统一用实线
    legend = {"loc": "upper left", "bbox_to_anchor": (0, -0.2), "frameon": False, "handlelength": 2.2}
    ax1.legend(ncol=2, columnspacing=1.2, **legend)
    runs = [Line2D([], [], ls="-", marker=m, label=lab, **marker_style(c)) for lab, _p, c, m in EXPOSURE]
    ax2.legend(handles=runs, ncol=3, columnspacing=1.0, **legend)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    for ext in ("pdf", "png"):
        fig.savefig(OUT.with_suffix(f".{ext}"), dpi=300, bbox_inches="tight", pad_inches=0.02)
    print(f"Wrote {OUT}.pdf and .png")


if __name__ == "__main__":
    main()
