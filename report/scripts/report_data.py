"""
Every number the report uses, computed only from the results kept in the repository:
    results/cluster_test1258/   test set (1258 questions), cluster runs
    results/autodl_dev400/      dev set (400 questions), AutoDL runs
plus the qrels and the numbers copied from the TRQA paper (PAPER below). Writes report/report_data.md, one
section per table of the report, each with the files it was computed from. A run that is not in the repository
yet is listed as missing and left out, so the script can be run at any time.
报告用到的每个数字，只从仓库里保存的结果计算（上面两个文件夹），再加上 qrels 和从 TRQA 论文抄来的数字（下面的
PAPER）。写出 report/report_data.md，报告里每张表一节，每节写明数字来自哪些文件。还不在仓库里的运行会列为缺失并
跳过，所以随时都可以运行。

Sections / 各节：
    1  Phase 1 retrieval: R@k of Contriever (test) vs the paper
    2  Phase 1 end-to-end: single retrieval and ReAct (test) vs the paper (Table 8)
    3  Bottleneck: where the relevant entities end up (test; scripts/analysis/bottleneck_table.py)
    4  Oracle: accuracy with all relevant passages given (dev, and test when run)
    5  Phase 2 on test: accuracy, paired Wilcoxon vs baseline with bootstrap CI (no correction, as the official code)
    6  Phase 2 on test, mechanism: what the model was shown, answer types (scripts/analysis/analysis_tables.py)
    7  Phase 2 on dev: every configuration by group, Wilcoxon vs its reference (uncorrected); the same numbers
       as a LaTeX table in report/tables/table_dev.tex; the agent's behaviour in report/tables/table_behaviour.tex;
       recall and end-to-end tables of two groups: report/tables/table_coverage.tex (increasing retrieval
       coverage, vs baseline) and report/tables/table_combos.tex (combining modifications, vs rerank)
    1  第一阶段检索：Contriever 的 R@k（test）与论文对比
    2  第一阶段端到端：单次检索和 ReAct（test）与论文 Table 8 对比
    3  瓶颈：相关实体落在哪里（test；scripts/analysis/bottleneck_table.py）
    4  Oracle：给出全部相关段落时的准确率（dev，test 跑完后也有）
    5  第二阶段 test：准确率、与 baseline 的配对 Wilcoxon 检验和 bootstrap 置信区间（与官方一致，不做校正）
    6  第二阶段 test 的机制：模型看到了什么、答案类型（scripts/analysis/analysis_tables.py）
    7  第二阶段 dev：按组列出每个配置，与其参照比的 Wilcoxon（未校正）；同样的数字也写成 LaTeX 表
       report/tables/table_dev.tex；智能体的行为写成 report/tables/table_behaviour.tex；两组的召回和端到端表：
       report/tables/table_coverage.tex（提高检索覆盖，和 baseline 比）和 report/tables/table_combos.tex（组合修改，
       和 rerank 比）

Usage, from the repository root (needs scripts/analysis/ and src/ on the path, added below) / 用法（在仓库根目录运行；
需要 scripts/analysis/ 和 src/ 在路径上，下面会自动加入）：
    python report/scripts/report_data.py
"""

import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.stats import wilcoxon as scipy_wilcoxon

ROOT = Path(__file__).resolve().parents[2]
# The analysis helpers live in scripts/analysis/ (and import the dra package from src/).
# 分析用的辅助函数在 scripts/analysis/ 里（它们会从 src/ 引入 dra 包）。
sys.path[:0] = [str(ROOT / "scripts" / "analysis"), str(ROOT / "src")]
from bottleneck_table import RECALL_KEYS, bottleneck, entity_id, load_qrels, shown_ids  # noqa: E402

TEST = ROOT / "results" / "cluster_test1258"
DEV = ROOT / "results" / "autodl_dev400"
QRELS_TEST = ROOT / "external/total-recall-qa/dataset/TRQA/wiki2/test/trec_qrels_wiki2_test.txt"
QRELS_DEV = ROOT / "dev" / "trec_qrels_wiki2_dev400.txt"
OUT = ROOT / "report" / "report_data.md"

SM = ["1.0", "5.0", "10.0", "20.0", "50.0", "90.0"]
METRICS = ["EM"] + [f"SM{t[:-2]}" for t in SM]

# Numbers from the TRQA paper (Wiki2, partial corpus for Table 8; full corpus for Table 4).
# 从 TRQA 论文抄来的数字（Table 8 是 Wiki2 partial 语料；Table 4 是完整语料）。
PAPER = {
    "retrieval (Table 4, Contriever, full corpus)": {"R@3": 0.80, "R@10": 2.32, "R@100": 8.65, "R@1000": 26.82},
    "single retrieval (Table 8, E5, K=50)": {"EM": 3.42, "SM10": 7.00, "SM20": 8.82, "SM50": 14.47, "SM90": 24.32},
    "ReAct (Table 8, E5)": {"EM": 4.53, "SM10": 15.58, "SM20": 17.01, "SM50": 24.32, "SM90": 38.79},
    "Oracle & Claude 4.5 (Table 5, full corpus)": {"EM": 25.28, "SM10": 33.47, "SM20": 39.75, "SM50": 63.83,
                                                   "SM90": 84.50},
    "Oracle & GPT-5.2 (Table 5, full corpus)": {"EM": 27.11, "SM10": 36.33, "SM20": 43.48, "SM50": 68.36,
                                                "SM90": 92.61},
}  # fmt: skip

# Test runs: name -> per-question results file (missing files are reported, not an error).
# test 运行：名字 -> 逐题结果文件（文件不存在时只报告缺失，不报错）。
TEST_RUNS = {
    "single_retrieval_hf": TEST / "phase1/2_single_retrieval_hf/single_retrieval.jsonl",
    "single_retrieval_vllm": TEST / "phase1/2_single_retrieval_vllm/single_retrieval.jsonl",
    "react_hf": TEST / "phase1/3_react_hf/react.jsonl",
    "baseline": TEST / "baseline/test_baseline.jsonl",
    "rerank": TEST / "phase2_rerank/test_rerank.jsonl",
    "rerank_topk10": TEST / "phase2_rerank_topk10/test_rerank_topk10.jsonl",
    "oracle_react": TEST / "oracle_react/test_oracle_react.jsonl",
}
# Phase 2 test table: the configurations in order, all compared with baseline.
# 第二阶段 test 表：按顺序列出的配置，都和 baseline 比。
TEST_PHASE2 = ["baseline", "rerank", "rerank_topk10"]

# Dev groups (the three bottlenecks of the report, plus the combinations) and the reference each group is
# compared with.   dev 分组（报告里的三个瓶颈，加上组合）以及每组比较的参照。
DEV_GROUPS = [
    ("Increasing retrieval coverage", "baseline", ["memory_v2", "controller", "fusion"]),
    ("Improving entity exposure", "baseline", ["rerank", "topk5", "topk10", "skip_passage"]),
    # skip_document was run on dev (results/autodl_dev400/3_exposure/skip_document/) but is not reported.
    # skip_document 在 dev 上跑过，但报告不用。
    # The summary variants (compress_step, compress_cumulative) are not reported: the report's step / cumulative
    # compression are the facts variants.   不报告 summary 版本：报告里的逐步 / 累计压缩就是 facts 版本。
    ("Easing evidence aggregation", "baseline", ["compress_step_facts", "compress_cumulative_facts"]),
    ("Combining modifications", "rerank", ["rerank_skip", "rerank_topk5", "rerank_topk5_skip", "rerank_topk10",
                                           "rerank_topk10_compress", "rerank_topk10_compress_cumulative",
                                           "rerank_fusion", "rerank_fusion_topk10",
                                           "rerank_topk10_compress_cumulative_fusion"]),
]  # fmt: skip
# Row names in the LaTeX dev table.   LaTeX dev 表里的行名。
DEV_LABELS = {
    "baseline": "ReAct baseline",
    "memory_v2": "+ seen-document memory",
    "controller": "+ stagnation controller",
    "fusion": "+ rank fusion",
    "rerank": "Rerank",
    "topk5": "Top-5",
    "topk10": "Top-10",
    "skip_passage": "Skip seen passages",
    "skip_document": "Skip seen documents",
    "compress_step": "Step summary",
    "compress_cumulative": "Cumulative summary",
    "compress_step_facts": "+ step compression",
    "compress_cumulative_facts": "+ cumulative compression",
    "rerank_skip": "+ skip seen passages",
    "rerank_topk5": "+ top-5",
    "rerank_topk5_skip": "+ top-5, skip seen passages",
    "rerank_topk10": "+ top-10",
    "rerank_topk10_compress": "+ top-10, step compression",
    "rerank_topk10_compress_cumulative": "+ top-10, cumulative compression",
    "rerank_fusion": "+ rank fusion",
    "rerank_fusion_topk10": "+ rank fusion, top-10",
    "rerank_topk10_compress_cumulative_fusion": "+ top-10, cumulative compression, rank fusion",
}
DEV_TABLE = ROOT / "report" / "tables" / "table_dev.tex"
BEHAVIOUR_TABLE = ROOT / "report" / "tables" / "table_behaviour.tex"
COVERAGE_TABLE = ROOT / "report" / "tables" / "table_coverage.tex"
EXPOSURE_TABLE = ROOT / "report" / "tables" / "table_exposure.tex"
EXPOSURE_RANKING_TABLE = ROOT / "report" / "tables" / "table_exposure_ranking.tex"
COMBOS_TABLE = ROOT / "report" / "tables" / "table_combos.tex"
TABLE_METRICS = ["EM", "SM10", "SM20", "SM50", "SM90"]

missing = []


def rel(path):
    return path.relative_to(ROOT).as_posix()


def load_runs(paths):
    runs = {}
    for name, path in paths.items():
        if path.exists():
            with open(path, encoding="utf-8") as f:
                runs[name] = [json.loads(line) for line in f if line.strip()]
        else:
            missing.append(rel(path))
    return runs


def dev_paths():
    """{config: results file} for every dev_<config>.jsonl under results/autodl_dev400/."""
    return {p.stem.removeprefix("dev_"): p for p in sorted(DEV.glob("*/*/dev_*.jsonl"))}


def correct(record, metric):
    if metric == "EM":
        return bool(record["exact_match"])
    tol = metric[2:] + ".0"
    return bool({f"{float(k):.1f}": v for k, v in record["soft_matches"].items()}[tol])


def accuracy(records):
    n = len(records)
    return {m: 100 * sum(correct(r, m) for r in records) / n for m in METRICS}


def paired_scores(a, b, metric):
    """0/1 scores of the questions both runs answered, paired by query_id (sorted, as the official code)."""
    a_of, b_of = {r["query_id"]: r for r in a}, {r["query_id"]: r for r in b}
    qids = sorted(set(a_of) & set(b_of))
    return (np.array([float(correct(a_of[q], metric)) for q in qids]),
            np.array([float(correct(b_of[q], metric)) for q in qids]))  # fmt: skip


def wilcoxon(a, b, metric):
    """
    Two-sided p of the paired Wilcoxon signed-rank test, as the official
    external/total-recall-qa/c5_task_evaluation/significance_test.py (scipy defaults). If the two runs never
    differ the test is undefined and p = 1.
    双侧配对 Wilcoxon 符号秩检验的 p 值，与官方 significance_test.py 相同（scipy 默认参数）。两次运行逐题完全
    相同时检验无定义，记 p = 1。
    """
    x, y = paired_scores(a, b, metric)
    if np.all(x == y):
        return 1.0
    return float(scipy_wilcoxon(x, y, alternative="two-sided").pvalue)


def bootstrap_ci(a, b, metric, n_bootstrap=10000):
    """
    95% bootstrap CI (in points) of mean(b) - mean(a), as the official bootstrap_ci_diff (seed 42).
    mean(b) - mean(a) 的 95% bootstrap 置信区间（百分点），与官方 bootstrap_ci_diff 相同（种子 42）。
    """
    x, y = paired_scores(a, b, metric)
    diffs, rng = y - x, np.random.default_rng(42)
    boot = [np.mean(diffs[rng.integers(0, len(diffs), size=len(diffs))]) for _ in range(n_bootstrap)]
    return 100 * np.percentile(boot, 2.5), 100 * np.percentile(boot, 97.5)


def table(header, rows):
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


def f2(x):
    return "-" if x is None else f"{x:.2f}"


def section_phase1(out, test_runs):
    out.append("## 1. Phase 1 retrieval (test, Contriever)\n")
    summary = TEST / "phase1/1_retrieval/retrieval_summary.json"
    ours = json.loads(summary.read_text(encoding="utf-8"))
    ks = ["R@3", "R@10", "R@100", "R@1000"]
    paper = PAPER["retrieval (Table 4, Contriever, full corpus)"]
    out.append(table(["", *ks], [["paper (full corpus)", *[f2(paper[k]) for k in ks]],
                                  ["ours (partial corpus)", *[f2(ours[k]) for k in ks]]]))  # fmt: skip
    out.append(f"\nSource: `{rel(summary)}`.\n")

    out.append("## 2. Phase 1 end-to-end (test, Qwen2.5-7B)\n")
    cols = ["EM", "SM10", "SM20", "SM50", "SM90"]
    rows = []
    for label, key, run in [
        ("single retrieval, paper (E5)", "single retrieval (Table 8, E5, K=50)", None),
        ("single retrieval, ours, HF", None, "single_retrieval_hf"),
        ("single retrieval, ours, vLLM", None, "single_retrieval_vllm"),
        ("ReAct, paper (E5)", "ReAct (Table 8, E5)", None),
        ("ReAct, ours, HF", None, "react_hf"),
        ("ReAct, ours, vLLM (= Phase 2 baseline)", None, "baseline"),
    ]:
        if key:
            rows.append([label, *[f2(PAPER[key][c]) for c in cols]])
        elif run in test_runs:
            acc = accuracy(test_runs[run])
            rows.append([label, *[f2(acc[c]) for c in cols]])
    out.append(table(["", *cols], rows))
    out.append("\nOfficial scoring (only `<answer>` / Finish). Sources: " +
               ", ".join(f"`{rel(TEST_RUNS[r])}`" for r in ["single_retrieval_hf", "single_retrieval_vllm",
                                                            "react_hf", "baseline"]) + ".\n")  # fmt: skip


def section_bottleneck(out, test_runs, gold_test):
    out.append("## 3. Entity recall of the ReAct baseline (test)\n")
    b = bottleneck(test_runs["baseline"], gold_test)
    out.append(
        table(
            ["", "recall of the shown passages"],
            [["baseline", f2(b["shown %"])]],
        )
    )
    out.append(
        "\nAs Table 6 of the TRQA paper: entity recall (%) of the union of the passages shown to the model at all "
        "Search steps (the doc_ids of the reasoning path, top 3 per search), no cut-off, averaged over the "
        "questions. Recomputing it from the authors' released results (experiment_results.zip of "
        "mahtaa/trqa_experiments, wiki2_test) gives ReAct 2.63, Search-o1 2.28, Search-R1 3.37, as in Table 6.\n"
    )
    labels = ["R@3", "R@10", "R@100", "R@1000"]
    keys = [f"official {k} %" for k in RECALL_KEYS[:4]]
    out.append(table(["", *labels], [["baseline", *[f2(b[k]) for k in keys]]]))
    out.append(
        "\nFor reference: official entity recall (%) of the merged ranking of all Search steps (top 1000 per "
        "search, interleaved), averaged over the questions (record fields written by script 05). "
        f"Source: `{rel(TEST_RUNS['baseline'])}`.\n"
    )


def section_oracle(out, dev_runs, test_runs):
    out.append("## 4. Oracle: all relevant passages given\n")
    rows = []
    for split, runs, names in [("dev", dev_runs, ["baseline", "oracle_react"]),
                               ("test", test_runs, ["baseline", "oracle_react"])]:  # fmt: skip
        for n in names:
            if n in runs:
                acc = accuracy(runs[n])
                rows.append([split, n, *[f2(acc[m]) for m in METRICS]])
    single = DEV / "0_diagnosis/oracle_single/dev_oracle_single_summary.json"
    if single.exists():
        s = json.loads(single.read_text(encoding="utf-8"))
        for label, block in [("oracle_single (official)", s), ("oracle_single (lenient)", s.get("lenient"))]:
            if block:
                rows.append(["dev", label, f2(block["exact_match"]), *[f2(block["soft_match"][t]) for t in SM]])
    for key in ["Oracle & Claude 4.5 (Table 5, full corpus)", "Oracle & GPT-5.2 (Table 5, full corpus)"]:
        rows.append(["paper", key, f2(PAPER[key]["EM"]), "-", "-", *[f2(PAPER[key][m]) for m in METRICS[3:]]])
    out.append(table(["split", "run", *METRICS], rows))
    out.append(
        "\noracle_react: all relevant passages (at most 50) in ReAct's Observation 1, answer with Finish. "
        f"oracle_single lenient: answer taken without the `<answer>` tag. Source of oracle_single: "
        f"`{rel(single)}`.\n"
    )


def section_test_phase2(out, test_runs, gold_test):
    names = [n for n in TEST_PHASE2 if n in test_runs]
    out.append("## 5. Phase 2 on test: accuracy and paired Wilcoxon vs baseline\n")
    rows = [[n, *[f2(accuracy(test_runs[n])[m]) for m in METRICS]] for n in names]
    out.append(table(["config", *METRICS], rows))
    tests = [(n, m, wilcoxon(test_runs["baseline"], test_runs[n], m)) for n in names[1:] for m in METRICS]
    out.append(
        "\nPaired Wilcoxon signed-rank p (two-sided, vs baseline; official significance_test.py, no correction) "
        "and the 95% bootstrap CI of the difference in points:\n"
    )
    rows = []
    for n, m, p in tests:
        lo, hi = bootstrap_ci(test_runs["baseline"], test_runs[n], m)
        rows.append([n, m, f"{p:.4f}", "yes" if p < 0.05 else "no", f"[{lo:+.2f}, {hi:+.2f}]"])
    out.append(table(["config", "metric", "p", "significant (0.05)", "95% CI of diff"], rows))

    out.append("\n## 6. Phase 2 on test: mechanism\n")
    rows = []
    for n in names:
        # No answer types (abstain etc.): they come from keyword rules, not manual labels, so they are not used.
        # 不放答案类型（弃答等）：它们来自关键词规则而不是人工标注，所以不使用。
        b = bottleneck(test_runs[n], gold_test)
        rows.append([n, f2(b["relevant entities shown/q"]), f2(b["precision of shown entities %"])])
    out.append(table(["config", "relevant entities shown/q", "entity precision %"], rows))
    out.append("\nSources: " + ", ".join(f"`{rel(TEST_RUNS[n])}`" for n in names) + ".\n")


def section_dev(out, dev_runs, dev_files):
    out.append("## 7. Phase 2 on dev: all configurations by group\n")
    out.append("Paired Wilcoxon p vs the group's reference (no correction, as the official code).\n")
    for group, ref, names in DEV_GROUPS:
        present = [n for n in names if n in dev_runs and n != ref]
        if not present or ref not in dev_runs:
            continue
        rows = [[f"{ref} (reference)", *[f2(accuracy(dev_runs[ref])[m]) for m in METRICS], ""]]
        for n in present:
            acc = accuracy(dev_runs[n])
            ps = {m: wilcoxon(dev_runs[ref], dev_runs[n], m) for m in METRICS}
            sig = ", ".join(m for m in METRICS if ps[m] < 0.05) or "none"
            rows.append([n, *[f2(acc[m]) for m in METRICS], sig])
        out.append(f"\n### {group} (vs {ref})\n")
        out.append(table(["config", *METRICS, "p < 0.05"], rows))
    out.append("\nSources: " + ", ".join(f"`{rel(p)}`" for p in dev_files.values()) + ".\n")


def write_dev_table(dev_runs, dev_files):
    """
    report/tables/table_dev.tex: EM and SM 10/20/50/90 of every dev configuration, by group. Mark: * paired
    Wilcoxon p < 0.05 against the group's reference (no correction, as the official code). Configurations not
    in the repository yet are left out and named in a comment.
    report/tables/table_dev.tex：按组列出每个 dev 配置的 EM 和 SM 10/20/50/90。标记：* 与本组参照比的配对
    Wilcoxon p < 0.05（与官方一致，不做校正）。还不在仓库里的配置不列出，在注释里写明。
    """
    tests = []  # (config, metric, p)
    for _group, ref, names in DEV_GROUPS:
        if ref in dev_runs:
            tests += [(n, m, wilcoxon(dev_runs[ref], dev_runs[n], m)) for n in names if n in dev_runs
                      for m in TABLE_METRICS]  # fmt: skip
    mark = {(n, m): "$^{*}$" for n, m, p in tests if p < 0.05}

    def row(name, label, marks=True):
        acc = accuracy(dev_runs[name])
        cells = [f"{acc[m]:.2f}{mark.get((name, m), '') if marks else ''}" for m in TABLE_METRICS]
        return f"    {label} & " + " & ".join(cells) + " \\\\"

    absent = [n for _g, _r, names in DEV_GROUPS for n in names if n not in dev_runs]
    lines = [
        "% Generated by report/scripts/report_data.py from results/autodl_dev400/; do not edit by hand.",
        "% Dev set (400 questions). Each group is compared with its reference (baseline, or rerank for the",
        "% combinations) by the paired Wilcoxon signed-rank test (official significance_test.py), no correction.",
        f"% Not in the repository yet (left out): {', '.join(absent) or 'none'}.",
        "\\begin{table}[t]",
        "  \\caption{End-to-end performance of the Phase~2 configurations on the dev set (400 questions). "
        "$^{*}$~$p<0.05$ against the group's reference (paired Wilcoxon signed-rank test).}",
        "  \\label{tab:dev}",
        "  \\setlength{\\tabcolsep}{3pt}",
        "  \\begin{tabular}{@{}lrrrrr@{}}",
        "    \\toprule",
        "    & EM & SM$_{10\\%}$ & SM$_{20\\%}$ & SM$_{50\\%}$ & SM$_{90\\%}$ \\\\",
        "    \\midrule",
        row("baseline", DEV_LABELS["baseline"]),
    ]
    for group, ref, names in DEV_GROUPS:
        present = [n for n in names if n in dev_runs]
        if not present or ref not in dev_runs:
            continue
        lines += ["    \\midrule", f"    \\multicolumn{{6}}{{@{{}}l}}{{\\textit{{{group}}}}} \\\\"]
        if ref != "baseline":
            lines.append(row(ref, f"{DEV_LABELS[ref]} (reference)", marks=False))
        lines += [row(n, DEV_LABELS[n]) for n in present]
    lines += ["    \\bottomrule", "  \\end{tabular}", "\\end{table}"]
    DEV_TABLE.parent.mkdir(parents=True, exist_ok=True)
    DEV_TABLE.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def write_behaviour_table(dev_runs, gold_dev):
    """
    report/tables/table_behaviour.tex (appendix): how each dev configuration behaves, per question: searches, LLM
    calls (record field llm_calls plus the compression calls of compress_log), questions stopped by the iteration
    limit or the prompt-length limit, accumulated recall of the shown passages, relevant entities shown,
    precision of the shown entities (relevant / distinct entities shown), and the length of the last prompt
    (tokens). Same configurations and order as table_dev.tex. No answer-type column: the abstention counts come
    from keyword rules, not from manual labels, so they are not reported.
    report/tables/table_behaviour.tex（附录）：每个 dev 配置的行为（每题平均搜索次数、LLM 调用次数（含压缩调用）、
    因迭代上限或 prompt 长度上限停止的题数、展示段落的累计召回、展示的相关实体数、
    展示实体的精确率（相关 / 看到的不同实体）、最后一次 prompt 的长度（token））。配置和顺序与 table_dev.tex
    相同。不放答案类型列：弃答数来自关键词规则而不是人工标注，所以不报告。
    """

    def row(name, label):
        recs = dev_runs[name]
        n = len(recs)
        b = bottleneck(recs, gold_dev)
        finish = Counter(r.get("finish_reason") for r in recs)
        cells = [
            f"{sum(r['num_searches'] for r in recs) / n:.2f}",
            f"{sum(r['llm_calls'] + len(r.get('compress_log') or []) for r in recs) / n:.2f}",
            str(finish["max_iter"]),
            str(finish["max_prompt"]),
            f"{b['shown %']:.2f}",
            f"{b['relevant entities shown/q']:.2f}",
            f"{b['precision of shown entities %']:.2f}",
            # Length of the last ReAct prompt (tokens), i.e. the context the answer is given from
            # 最后一次 ReAct prompt 的长度（token），即给出答案时的上下文
            f"{sum(r['prompt_tokens_per_call'][-1] for r in recs) / n:,.0f}".replace(",", "{,}"),
        ]
        return f"    {label} & " + " & ".join(cells) + " \\\\"

    lines = [
        "% Generated by report/scripts/report_data.py from results/autodl_dev400/; do not edit by hand.",
        "\\begin{table*}[t]",
        "  \\caption{Behaviour of the agent on the dev set (400 questions), means per question unless stated. "
        "Searches; LLM calls (including compression calls); Iter./Len.: questions stopped by the iteration limit "
        "(20) or the prompt-length limit (11{,}000 tokens), where the answer is forced; Accum.: accumulated recall "
        "(\\%) of all intermediate retrieval steps; Rel.: relevant entities shown; Prec.: relevant entities shown "
        "/ distinct entities shown (\\%); Prompt: tokens in the last prompt of the agent, from which the answer "
        "is given.}",
        "  \\label{tab:behaviour}",
        "  \\begin{tabular}{@{}lrrrrrrrr@{}}",
        "    \\toprule",
        "    & Searches & LLM calls & Iter. & Len. & Accum. & Rel. & Prec. & Prompt \\\\",
        "    \\midrule",
        row("baseline", DEV_LABELS["baseline"]),
    ]
    for group, ref, names in DEV_GROUPS:
        present = [n for n in names if n in dev_runs]
        if not present or ref not in dev_runs:
            continue
        lines += ["    \\midrule", f"    \\multicolumn{{9}}{{@{{}}l}}{{\\textit{{{group}}}}} \\\\"]
        if ref != "baseline":
            lines.append(row(ref, f"{DEV_LABELS[ref]} (reference)"))
        lines += [row(n, DEV_LABELS[n]) for n in present]
    lines += ["    \\bottomrule", "  \\end{tabular}", "\\end{table*}"]
    BEHAVIOUR_TABLE.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def accumulated_recall(record, gold):
    """
    Entity recall of the passages shown at all Search steps of one question (TRQA Table 6, "accumulated recall of
    all intermediate retrieval steps"); 0 if the question has no relevant passage.
    一道题所有 Search 步骤展示过的段落的实体召回（TRQA Table 6 的累计召回）；没有相关段落时为 0。
    """
    entities = {entity_id(p) for p in gold.get(record["query_id"], set())}
    if not entities:
        return 0.0
    return len({entity_id(p) for p in shown_ids(record)} & entities) / len(entities)


RECALL_COLUMNS = [
    ("R@3", lambda r, g: r.get("entity_recall@3", 0.0)),
    ("R@10", lambda r, g: r.get("entity_recall@10", 0.0)),
    ("R@100", lambda r, g: r.get("entity_recall@100", 0.0)),
    ("R@1000", lambda r, g: r.get("entity_recall@1000", 0.0)),
    ("Accum.", accumulated_recall),
]


def wilcoxon_values(a, b):
    """Two-sided paired Wilcoxon p of two per-question value lists; p = 1 if they never differ."""
    x, y = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    if np.all(x == y):
        return 1.0
    return float(scipy_wilcoxon(x, y, alternative="two-sided").pvalue)


def write_recall_table(path, label, caption, ref, names, dev_runs, gold_dev, labels):
    """
    A two-panel LaTeX table: recall (R@k of the merged ranking, record fields entity_recall@k; accumulated recall
    of the shown passages) on top, end-to-end performance (EM, SM 10/20/50/90) below. Mark: paired Wilcoxon
    p < 0.05 against ref, on per-question recall values (top) and 0/1 correctness (bottom). Used for
    table_coverage.tex and table_combos.tex.
    两层的 LaTeX 表：上层是召回（合并排名的 R@k，即记录字段 entity_recall@k；展示段落的累计召回），下层是端到端
    表现（EM、SM 10/20/50/90）。标记：与 ref 比的配对 Wilcoxon p < 0.05，上层用每题的召回值，下层用每题 0/1
    是否答对。用于 table_coverage.tex 和 table_combos.tex。
    """
    rows = [n for n in [ref, *names] if n in dev_runs]
    if ref not in dev_runs:
        return
    width = max(len(labels[n]) for n in rows)

    def per_question(name, fn):
        by_id = {r["query_id"]: r for r in dev_runs[name]}
        return [fn(by_id[q], gold_dev) for q in sorted(by_id)]

    def cell(value, p, is_ref):
        return f"{value:.2f}" + ("" if is_ref or p >= 0.05 else "\\sig")

    def recall_row(name):
        cells = []
        for _col, fn in RECALL_COLUMNS:
            values = per_question(name, fn)
            p = wilcoxon_values(per_question(ref, fn), values)
            cells.append(cell(100 * float(np.mean(values)), p, name == ref))
        return f"    {labels[name]:<{width}} & " + " & ".join(f"{c:<10}" for c in cells) + " \\\\"

    def end_row(name):
        acc = accuracy(dev_runs[name])
        cells = [cell(acc[m], wilcoxon(dev_runs[ref], dev_runs[name], m), name == ref) for m in TABLE_METRICS]
        return f"    {labels[name]:<{width}} & " + " & ".join(f"{c:<10}" for c in cells) + " \\\\"

    lines = [
        "% Generated by report/scripts/report_data.py from results/autodl_dev400/; do not edit by hand.",
        f"% Dev set (400 questions); paired Wilcoxon signed-rank test against {ref} (official significance_test.py),",
        "% on per-question recall values (top) and 0/1 correctness (bottom), no correction.",
        "% R@k: official entity recall (%) of the merged ranking of all searches (top 1000 per search, after",
        "% re-ranking where used, interleaved; record fields entity_recall@k). Accum.: accumulated recall (%) of all",
        "% intermediate retrieval steps, i.e. entity recall of the passages shown at all Search steps.",
        "% \\rlap keeps the significance mark out of the column width, so the numbers stay aligned.",
        "\\begin{table}[t]",
        f"  \\caption{{{caption}}}",
        f"  \\label{{{label}}}",
        "  \\providecommand{\\sig}{\\rlap{$^{*}$}}",
        # Smaller font and column gaps, so the table fits the column width (\columnwidth)
        # 缩小字号和列间距，让表格不超出单栏宽度
        "  \\footnotesize",
        "  \\setlength{\\tabcolsep}{4pt}",
        "  \\begin{tabular}{@{}lrrrrr@{\\hspace{6pt}}}",
        "    \\toprule",
        "    \\textit{Recall} & R@3 & R@10 & R@100 & R@1000 & "
        "\\begin{tabular}[b]{@{}r@{}}Accum.\\\\Recall\\end{tabular} \\\\",
        "    \\midrule",
        *[recall_row(n) for n in rows],
        "    \\midrule",
        "    \\textit{End-to-end} & EM & SM$_{10\\%}$ & SM$_{20\\%}$ & SM$_{50\\%}$ & SM$_{90\\%}$ \\\\",
        "    \\midrule",
        *[end_row(n) for n in rows],
        "    \\bottomrule",
        "  \\end{tabular}",
        "\\end{table}",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def write_exposure_tables(ref, names, dev_runs, gold_dev, labels):
    """
    The exposure group. Top-k and skipping do not change the ranking, so the main table (table_exposure.tex) has
    one panel: accumulated recall of the shown passages and end-to-end performance. The R@k of the merged ranking
    of all configurations goes to the appendix (table_exposure_ranking.tex). Mark: paired Wilcoxon p < 0.05
    against ref, on per-question recall values and 0/1 correctness.
    曝光组。top-k 和跳过不改变排序，所以正文表（table_exposure.tex）只有一层：展示段落的累计召回和端到端表现。
    所有配置的合并排序 R@k 放到附录（table_exposure_ranking.tex）。标记：与 ref 比的配对 Wilcoxon p < 0.05，
    用每题的召回值和每题 0/1 是否答对。
    """
    rows = [n for n in [ref, *names] if n in dev_runs]
    if ref not in dev_runs:
        return
    width = max(len(labels[n]) for n in rows)

    def per_question(name, fn):
        by_id = {r["query_id"]: r for r in dev_runs[name]}
        return [fn(by_id[q], gold_dev) for q in sorted(by_id)]

    def cell(value, p, is_ref):
        return f"{value:.2f}" + ("" if is_ref or p >= 0.05 else "\\sig")

    def recall_cell(name, fn):
        values = per_question(name, fn)
        p = wilcoxon_values(per_question(ref, fn), values)
        return cell(100 * float(np.mean(values)), p, name == ref)

    def line(name, cells):
        return f"    {labels[name]:<{width}} & " + " & ".join(f"{c:<10}" for c in cells) + " \\\\"

    def exposure_row(name):
        acc = accuracy(dev_runs[name])
        ends = [cell(acc[m], wilcoxon(dev_runs[ref], dev_runs[name], m), name == ref) for m in TABLE_METRICS]
        return line(name, [recall_cell(name, accumulated_recall), *ends])

    def ranking_row(name):
        return line(name, [recall_cell(name, fn) for col, fn in RECALL_COLUMNS if col != "Accum."])

    head = [
        "% Generated by report/scripts/report_data.py from results/autodl_dev400/; do not edit by hand.",
        f"% Dev set (400 questions); paired Wilcoxon signed-rank test against {ref} (official significance_test.py),",
        "% on per-question recall values and 0/1 correctness, no correction.",
        "% \\rlap keeps the significance mark out of the column width, so the numbers stay aligned.",
    ]
    start = [
        "  \\providecommand{\\sig}{\\rlap{$^{*}$}}",
        # Smaller font and column gaps, so the table fits the column width (\columnwidth)
        # 缩小字号和列间距，让表格不超出单栏宽度
        "  \\footnotesize",
        "  \\setlength{\\tabcolsep}{4pt}",
    ]
    main = [
        *head,
        "% Accum.: accumulated recall (%) of all intermediate retrieval steps, i.e. entity recall of the passages",
        "% shown at all Search steps. R@k of the merged ranking: table_exposure_ranking.tex (appendix).",
        "\\begin{table}[t]",
        "  \\caption{Improving entity exposure on the dev set (400 questions): accumulated recall (\\%) of all "
        "intermediate retrieval steps, i.e.\\ of the passages shown to the model (Accum.), and end-to-end "
        "performance. $^{*}$~$p<0.05$ against the baseline (paired Wilcoxon signed-rank test). R@$k$ of the merged "
        "ranking: Table~\\ref{tab:exposure-ranking} in Appendix~\\ref{app:results}.}",
        "  \\label{tab:exposure}",
        *start,
        "  \\begin{tabular}{@{}lrrrrrr@{\\hspace{6pt}}}",
        "    \\toprule",
        "    & Recall & \\multicolumn{5}{c}{End-to-end} \\\\",
        "    \\cmidrule(lr){2-2} \\cmidrule(l){3-7}",
        "    & Accum. & EM & SM$_{10\\%}$ & SM$_{20\\%}$ & SM$_{50\\%}$ & SM$_{90\\%}$ \\\\",
        "    \\midrule",
        *[exposure_row(n) for n in rows],
        "    \\bottomrule",
        "  \\end{tabular}",
        "\\end{table}",
    ]
    EXPOSURE_TABLE.write_text("\n".join(main) + "\n", encoding="utf-8", newline="\n")

    appendix = [
        *head,
        "% R@k: official entity recall (%) of the merged ranking of all searches (top 1000 per search, after",
        "% re-ranking where used, interleaved; record fields entity_recall@k).",
        "\\begin{table}[t]",
        "  \\caption{Entity recall (\\%) of the merged ranking of all searches (R@$k$) for the entity exposure "
        "configurations, dev set (400 questions). Only re-ranking changes the ranking; with top-$k$ and skipping, "
        "R@$k$ differs only because the agent issues different queries. $^{*}$~$p<0.05$ against the baseline "
        "(paired Wilcoxon signed-rank test).}",
        "  \\label{tab:exposure-ranking}",
        *start,
        "  \\begin{tabular}{@{}lrrrr@{\\hspace{6pt}}}",
        "    \\toprule",
        "    & R@3 & R@10 & R@100 & R@1000 \\\\",
        "    \\midrule",
        *[ranking_row(n) for n in rows],
        "    \\bottomrule",
        "  \\end{tabular}",
        "\\end{table}",
    ]
    EXPOSURE_RANKING_TABLE.write_text("\n".join(appendix) + "\n", encoding="utf-8", newline="\n")


def write_recall_tables(dev_runs, gold_dev):
    """report/tables/table_coverage.tex, table_combos.tex (write_recall_table), table_exposure.tex and
    table_exposure_ranking.tex (write_exposure_tables)."""
    groups = {group: (ref, names) for group, ref, names in DEV_GROUPS}
    ref, names = groups["Increasing retrieval coverage"]
    write_recall_table(
        COVERAGE_TABLE,
        "tab:coverage",
        "Increasing retrieval coverage on the dev set (400 questions). Top: entity recall (\\%) of the merged "
        "ranking of all searches (R@$k$) and accumulated recall (\\%) of all intermediate retrieval steps, i.e.\\ "
        "of the passages shown to the model (Accum.). Bottom: end-to-end performance. $^{*}$~$p<0.05$ against "
        "the baseline (paired Wilcoxon signed-rank test).",
        ref,
        names,
        dev_runs,
        gold_dev,
        DEV_LABELS,
    )
    ref, names = groups["Improving entity exposure"]
    write_exposure_tables(
        ref,
        names,
        dev_runs,
        gold_dev,
        {
            **DEV_LABELS,
            "rerank": "+ rerank",
            "topk5": "+ top-5",
            "topk10": "+ top-10",
            "skip_passage": "+ skip seen passages",
            "skip_document": "+ skip seen documents",
        },
    )
    ref, names = groups["Combining modifications"]
    write_recall_table(
        COMBOS_TABLE,
        "tab:combos",
        "Combining modifications on top of reranking, dev set (400 questions). Top: entity recall (\\%) of the "
        "merged ranking of all searches (R@$k$) and accumulated recall (\\%) of all intermediate retrieval steps "
        "(Accum.). Bottom: end-to-end performance. $^{*}$~$p<0.05$ against ReAct + rerank (paired Wilcoxon "
        "signed-rank test).",
        ref,
        names,
        dev_runs,
        gold_dev,
        {**DEV_LABELS, "rerank": "ReAct + rerank"},
    )


def main():
    test_runs = load_runs(TEST_RUNS)
    dev_files = dev_paths()
    dev_runs = load_runs(dev_files)
    for _group, _ref, names in DEV_GROUPS:
        missing.extend(f"dev: {n}" for n in names if n not in dev_files)
    gold_test = load_qrels(QRELS_TEST)
    gold_dev = load_qrels(QRELS_DEV)

    out = ["# Report data (generated by report/scripts/report_data.py; do not edit by hand)\n"]
    section_phase1(out, test_runs)
    section_bottleneck(out, test_runs, gold_test)
    section_oracle(out, dev_runs, test_runs)
    section_test_phase2(out, test_runs, gold_test)
    section_dev(out, dev_runs, dev_files)
    write_dev_table(dev_runs, dev_files)
    write_behaviour_table(dev_runs, gold_dev)
    write_recall_tables(dev_runs, gold_dev)
    out.append("\n## Missing (not in the repository yet)\n")
    out.append("\n".join(f"- {m}" for m in missing) or "- none")
    OUT.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    print(f"written {rel(OUT)}; missing: {len(missing)}")


if __name__ == "__main__":
    main()
