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
    "rerank_topk10_compress_cumulative": TEST
    / "phase2_rerank_topk10_compress_cumulative/test_rerank_topk10_compress_cumulative.jsonl",
    "oracle_react": TEST / "oracle_react/test_oracle_react.jsonl",
}
# Phase 2 test table: the configurations in order, and the comparisons (configuration, reference) with their
# mark in table_test.tex.
# 第二阶段 test 表：按顺序列出的配置，以及比较（配置, 参照）和它们在 table_test.tex 里的标记。
TEST_PHASE2 = ["baseline", "rerank", "rerank_topk10", "rerank_topk10_compress_cumulative"]
TEST_EXTRA = []
TEST_COMPARISONS = [
    ("rerank", "baseline", "*"),
    ("rerank_topk10", "rerank", "\\dagger"),
    ("rerank_topk10", "baseline", "*"),
    ("rerank_topk10_compress_cumulative", "rerank", "\\dagger"),
    ("rerank_topk10_compress_cumulative", "rerank_topk10", "\\ddagger"),
    ("rerank_topk10_compress_cumulative", "baseline", "*"),
]
TEST_LABELS = {
    "baseline": "ReAct baseline",
    "rerank": "+ rerank",
    "rerank_topk10": "+ rerank, top-10",
    "rerank_topk10_compress_cumulative": "+ rerank, top-10, cumulative compression",
}
# Row labels of table_test.tex, short as in table_aggregation.tex so the table fits one column; the final
# configuration is "+ cumul. compression" under "Rerank, top-10".
# table_test.tex 的行名，与 table_aggregation.tex 一样用短名，让表格放得进单栏；最终配置写成
# "Rerank, top-10" 下面的 "+ cumul. compression"。
TEST_TABLE_LABELS = {
    "baseline": "ReAct baseline",
    "rerank": "Rerank",
    "rerank_topk10": "Rerank, top-10",
    "rerank_topk10_compress_cumulative": "+ cumul. compression",
}

# Dev groups (the three bottlenecks of the report, plus the combinations) and the reference each group is
# compared with.   dev 分组（报告里的三个瓶颈，加上组合）以及每组比较的参照。
DEV_GROUPS = [
    ("Increasing retrieval coverage", "baseline", ["memory_v2", "controller", "fusion"]),
    ("Improving entity exposure", "baseline", ["rerank", "topk5", "topk10", "skip_passage"]),
    # skip_document was run on dev (results/autodl_dev400/3_exposure/skip_document/) but is not reported.
    # skip_document 在 dev 上跑过，但报告不用。
    # The summary variants (compress_step, compress_cumulative) are not reported: the report's step / cumulative
    # compression are the facts variants.   不报告 summary 版本：报告里的逐步 / 累计压缩就是 facts 版本。
    ("Supporting evidence aggregation", "baseline", ["compress_step_facts", "compress_cumulative_facts"]),
    ("Combining modifications", "rerank", ["rerank_skip", "rerank_topk5", "rerank_topk5_skip", "rerank_topk10",
                                           "rerank_topk10_compress", "rerank_topk10_compress_cumulative",
                                           "rerank_fusion", "rerank_fusion_topk10",
                                           "rerank_topk10_compress_cumulative_fusion"]),
]  # fmt: skip
# Groups in the appendix dev table: the combinations are left out (the report discusses rerank + top-10 and its
# compression in the main tables).   附录 dev 表的分组：不列组合（报告正文表格已讨论 rerank + top-10 及其压缩）。
DEV_TABLE_GROUPS = [g for g in DEV_GROUPS if g[0] != "Combining modifications"]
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
AGGREGATION_TABLE = ROOT / "report" / "tables" / "table_aggregation.tex"
COMBOS_TABLE = ROOT / "report" / "tables" / "table_combos.tex"
TEST_TABLE = ROOT / "report" / "tables" / "table_test.tex"
ORACLE_TABLE = ROOT / "report" / "tables" / "table_oracle.tex"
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


def accum_values(recs, gold):
    """Per-question accumulated recall, in query-id order.   每题的累计召回，按题号排序。"""
    by_id = {r["query_id"]: r for r in recs}
    return [accumulated_recall(by_id[q], gold) for q in sorted(by_id)]


def section_test_phase2(out, test_runs, gold_test):
    names = [n for n in [*TEST_PHASE2, *TEST_EXTRA] if n in test_runs]
    out.append("## 5. Phase 2 on test: accuracy, accumulated recall and paired Wilcoxon\n")
    rows = [
        [n, *[f2(accuracy(test_runs[n])[m]) for m in METRICS], f2(100 * np.mean(accum_values(test_runs[n], gold_test)))]
        for n in names
    ]
    out.append(table(["config", *METRICS, "Accum."], rows))
    out.append(
        "\nPaired Wilcoxon signed-rank p (two-sided; official significance_test.py, no correction) and the 95% "
        "bootstrap CI of the difference in points, for the planned comparisons (TEST_COMPARISONS):\n"
    )
    rows = []
    for n, ref, _mark in TEST_COMPARISONS:
        if n not in test_runs or ref not in test_runs:
            continue
        for m in METRICS:
            p = wilcoxon(test_runs[ref], test_runs[n], m)
            lo, hi = bootstrap_ci(test_runs[ref], test_runs[n], m)
            rows.append([f"{n} vs {ref}", m, f"{p:.4f}", "yes" if p < 0.05 else "no", f"[{lo:+.2f}, {hi:+.2f}]"])
        p = wilcoxon_values(accum_values(test_runs[ref], gold_test), accum_values(test_runs[n], gold_test))
        rows.append([f"{n} vs {ref}", "Accum.", f"{p:.4f}", "yes" if p < 0.05 else "no", ""])
    out.append(table(["comparison", "metric", "p", "significant (0.05)", "95% CI of diff"], rows))

    out.append("\n## 6. Phase 2 on test: mechanism\n")
    rows = []
    for n in names:
        # No answer types (abstain etc.): they come from keyword rules, not manual labels, so they are not used.
        # 不放答案类型（弃答等）：它们来自关键词规则而不是人工标注，所以不使用。
        b = bottleneck(test_runs[n], gold_test)
        prec = mean_per_question(test_runs[n], gold_test, shown_precision)
        rows.append([n, f2(b["relevant entities shown/q"]), f2(prec)])
    out.append(table(["config", "relevant entities shown/q", "passage precision % (per question)"], rows))
    out.append("\nSources: " + ", ".join(f"`{rel(TEST_RUNS[n])}`" for n in names) + ".\n")


def write_test_table(test_runs, gold_test):
    """
    report/tables/table_test.tex: the Phase 2 configurations on the test set (TEST_PHASE2), with the accumulated
    recall and the end-to-end performance. Marks: paired Wilcoxon p < 0.05 for the comparisons in
    TEST_COMPARISONS (* against the baseline, \\dagger against rerank, \\ddagger against rerank_topk10), no
    correction.
    report/tables/table_test.tex：第二阶段配置在 test 集上的结果（TEST_PHASE2），包括累计召回和端到端表现。标记：
    TEST_COMPARISONS 里各比较的配对 Wilcoxon p < 0.05（* 对 baseline，\\dagger 对 rerank，
    \\ddagger 对 rerank_topk10），不做校正。
    """
    names = [n for n in TEST_PHASE2 if n in test_runs]
    if "baseline" not in names:
        return
    width = max(len(TEST_TABLE_LABELS[n]) for n in names)

    def marks(name, metric):
        found = []
        for n, ref, mark in TEST_COMPARISONS:
            if n != name or ref not in test_runs:
                continue
            if metric == "Accum.":
                p = wilcoxon_values(accum_values(test_runs[ref], gold_test), accum_values(test_runs[name], gold_test))
            else:
                p = wilcoxon(test_runs[ref], test_runs[name], metric)
            if p < 0.05:
                found.append(mark)
        # Order: * , \\dagger, \\ddagger / 顺序：*、\\dagger、\\ddagger
        found = sorted(set(found), key=["*", "\\dagger", "\\ddagger"].index)
        return f"\\rlap{{$^{{{''.join(found)}}}$}}" if found else ""

    def row(name):
        acc = accuracy(test_runs[name])
        # Prompt: mean tokens of the last agent prompt (the baseline, a Phase 1 run, has only prompt_tokens)
        # Prompt：最后一次 agent prompt 的平均 token 数（baseline 是第一阶段的运行，只有 prompt_tokens）
        recs = test_runs[name]
        last = [r["prompt_tokens_per_call"][-1] if r.get("prompt_tokens_per_call") else r.get("prompt_tokens", 0)
                for r in recs]  # fmt: skip
        cells = [f"{sum(last) / len(recs):,.0f}".replace(",", "{,}")]
        cells += [f"{100 * np.mean(accum_values(recs, gold_test)):.2f}" + marks(name, "Accum.")]
        cells += [f"{acc[m]:.2f}" + marks(name, m) for m in TABLE_METRICS]
        return f"    {TEST_TABLE_LABELS[name]:<{width}} & " + " & ".join(f"{c:<20}" for c in cells) + " \\\\"

    lines = [
        "% Generated by report/scripts/report_data.py from results/cluster_test1258/; do not edit by hand.",
        "% Test set (1258 questions); paired Wilcoxon signed-rank test (official significance_test.py), no",
        "% correction: * against the baseline, \\dagger against rerank, \\ddagger against rerank_topk10.",
        "% Accum.: accumulated recall (%) of all intermediate retrieval steps, i.e. entity recall of the passages",
        "% shown at all Search steps.",
        "% \\rlap keeps the significance marks out of the column width, so the numbers stay aligned.",
        "\\begin{table}[t]",
        "  \\caption{Results on the test set (1258 questions). Prompt: mean tokens of the final prompt. "
        "$^{*}$, $^{\\dagger}$, $^{\\ddagger}$~$p<0.05$ against the baseline, re-ranking, and re-ranking with "
        "top-10, respectively.}",
        "  \\label{tab:test}",
        "  \\footnotesize",
        # Same layout as table_aggregation.tex   与 table_aggregation.tex 相同的版式
        "  \\setlength{\\tabcolsep}{3pt}",
        "  \\begin{tabular}{@{}lrrrrrrr@{\\hspace{10pt}}}",
        "    \\toprule",
        "    & Prompt & \\shortstack{Accum.\\\\recall} & EM & SM$_{10\\%}$ & SM$_{20\\%}$ & SM$_{50\\%}$ "
        "& SM$_{90\\%}$ \\\\",
        "    \\midrule",
        *[row(n) for n in names],
        "    \\bottomrule",
        "  \\end{tabular}",
        "\\end{table}",
    ]
    TEST_TABLE.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def write_oracle_table(test_runs, gold_test):
    """
    report/tables/table_oracle.tex (appendix): the oracle diagnosis on the test set (all relevant passages, at
    most 50, given in Observation 1), next to the ReAct baseline. No significance marks: the oracle is an upper
    reference, not a configuration.
    report/tables/table_oracle.tex（附录）：test 集上的 oracle 诊断（Observation 1 里给出全部相关段落，最多 50 个），
    与 ReAct baseline 并列。不标显著性：oracle 是上限参照，不是一个配置。
    """
    names = [n for n in ["baseline", "oracle_react"] if n in test_runs]
    if names != ["baseline", "oracle_react"]:
        return
    labels = {"baseline": "ReAct baseline", "oracle_react": "Oracle"}

    def row(name):
        recs = test_runs[name]
        acc = accuracy(recs)
        last = [r["prompt_tokens_per_call"][-1] if r.get("prompt_tokens_per_call") else r.get("prompt_tokens", 0)
                for r in recs]  # fmt: skip
        cells = [f"{sum(last) / len(recs):,.0f}".replace(",", "{,}")]
        cells += [f"{100 * np.mean(accum_values(recs, gold_test)):.2f}"]
        cells += [f"{acc[m]:.2f}" for m in TABLE_METRICS]
        return f"    {labels[name]:<14} & " + " & ".join(cells) + " \\\\"

    lines = [
        "% Generated by report/scripts/report_data.py from results/cluster_test1258/; do not edit by hand.",
        "% Oracle: all relevant passages (at most 50) given in Observation 1 (appendix_prompts.tex, Oracle).",
        "\\begin{table}[tbp]",
        "  \\caption{Oracle diagnosis on the test set (1258 questions): all relevant passages (at most 50) are "
        "given to the model in the first observation (Appendix~\\ref{app:oracle}). Prompt: mean tokens of the "
        "final prompt.}",
        "  \\label{tab:oracle}",
        "  \\footnotesize",
        "  \\setlength{\\tabcolsep}{3pt}",
        "  \\begin{tabular}{@{}lrrrrrrr@{}}",
        "    \\toprule",
        "    & Prompt & \\shortstack{Accum.\\\\recall} & EM & SM$_{10\\%}$ & SM$_{20\\%}$ & SM$_{50\\%}$ "
        "& SM$_{90\\%}$ \\\\",
        "    \\midrule",
        *[row(n) for n in names],
        "    \\bottomrule",
        "  \\end{tabular}",
        "\\end{table}",
    ]
    ORACLE_TABLE.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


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
    report/tables/table_dev.tex: EM and SM 10/20/50/90 of the dev configurations, by group (DEV_TABLE_GROUPS,
    without the combinations). Mark: * paired Wilcoxon p < 0.05 against the baseline (no correction, as the
    official code). Configurations not in the repository yet are left out and named in a comment.
    report/tables/table_dev.tex：按组（DEV_TABLE_GROUPS，不含组合）列出 dev 配置的 EM 和 SM 10/20/50/90。
    标记：* 与 baseline 比的配对 Wilcoxon p < 0.05（与官方一致，不做校正）。还不在仓库里的配置不列出，在注释里写明。
    """
    tests = []  # (config, metric, p)
    for _group, ref, names in DEV_TABLE_GROUPS:
        if ref in dev_runs:
            tests += [(n, m, wilcoxon(dev_runs[ref], dev_runs[n], m)) for n in names if n in dev_runs
                      for m in TABLE_METRICS]  # fmt: skip
    mark = {(n, m): "$^{*}$" for n, m, p in tests if p < 0.05}

    def row(name, label, marks=True):
        acc = accuracy(dev_runs[name])
        cells = [f"{acc[m]:.2f}{mark.get((name, m), '') if marks else ''}" for m in TABLE_METRICS]
        return f"    {label} & " + " & ".join(cells) + " \\\\"

    absent = [n for _g, _r, names in DEV_TABLE_GROUPS for n in names if n not in dev_runs]
    lines = [
        "% Generated by report/scripts/report_data.py from results/autodl_dev400/; do not edit by hand.",
        "% Dev set (400 questions). Each configuration is compared with the ReAct baseline by the paired",
        "% Wilcoxon signed-rank test (official significance_test.py), no correction.",
        f"% Not in the repository yet (left out): {', '.join(absent) or 'none'}.",
        # Full width (table*): the long configuration names do not fit one column
        # 通栏（table*）：配置名较长，单栏放不下
        "\\begin{table*}[t]",
        "  \\caption{End-to-end performance of the Phase~2 configurations on the dev set (400 questions). "
        "$^{*}$~$p<0.05$ against the ReAct baseline (paired Wilcoxon signed-rank test).}",
        "  \\label{tab:dev}",
        "  \\setlength{\\tabcolsep}{6pt}",
        "  \\begin{tabular}{@{}lrrrrr@{}}",
        "    \\toprule",
        "    & EM & SM$_{10\\%}$ & SM$_{20\\%}$ & SM$_{50\\%}$ & SM$_{90\\%}$ \\\\",
        "    \\midrule",
        row("baseline", DEV_LABELS["baseline"]),
    ]
    for group, ref, names in DEV_TABLE_GROUPS:
        present = [n for n in names if n in dev_runs]
        if not present or ref not in dev_runs:
            continue
        lines += ["    \\midrule", f"    \\multicolumn{{6}}{{@{{}}l}}{{\\textit{{{group}}}}} \\\\"]
        if ref != "baseline":
            lines.append(row(ref, f"{DEV_LABELS[ref]} (reference)", marks=False))
        lines += [row(n, DEV_LABELS[n]) for n in present]
    lines += ["    \\bottomrule", "  \\end{tabular}", "\\end{table*}"]
    DEV_TABLE.parent.mkdir(parents=True, exist_ok=True)
    DEV_TABLE.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def write_behaviour_table(dev_runs, gold_dev):
    """
    report/tables/table_behaviour.tex (appendix): how each dev configuration behaves, per question: searches, LLM
    calls (record field llm_calls plus the compression calls of compress_log), questions stopped by the iteration
    limit or the prompt-length limit, accumulated recall of the shown passages, relevant entities shown,
    passage precision of the shown passages (shown_precision), and the length of the last prompt
    (tokens). Same configurations and order as table_dev.tex. No answer-type column: the abstention counts come
    from keyword rules, not from manual labels, so they are not reported.
    report/tables/table_behaviour.tex（附录）：每个 dev 配置的行为（每题平均搜索次数、LLM 调用次数（含压缩调用）、
    因迭代上限或 prompt 长度上限停止的题数、展示段落的累计召回、展示的相关实体数、
    展示段落的精确率（shown_precision）、最后一次 prompt 的长度（token））。配置和顺序与 table_dev.tex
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
            f"{mean_per_question(recs, gold_dev, shown_precision):.2f}",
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
        "(\\%) of all intermediate retrieval steps; Rel.: relevant entities shown; Prec.: precision (\\%) of the "
        "shown passages, i.e.\\ share of the distinct passages shown that are relevant; Prompt: tokens in the "
        "last prompt of the agent, from which the answer is given.}",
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


def shown_precision(record, gold):
    """
    Passage precision of one question: distinct passages shown at all Search steps that are in the qrels (contain
    the required information) / distinct passages shown; 0 if no passage was shown. Averaged over the questions,
    so it can be tested per question like the recall values.
    一道题的段落精确率：所有 Search 步骤展示过的不同段落中在 qrels 里（含所需信息）的 / 展示过的不同段落；
    没展示段落时为 0。对题目取平均，所以能像召回一样逐题检验。
    """
    ids = shown_ids(record)
    if not ids:
        return 0.0
    return len(ids & gold.get(record["query_id"], set())) / len(ids)


def mean_per_question(recs, gold, fn):
    """Mean of fn over the questions, in %.   fn 对题目的平均值（%）。"""
    return 100 * float(np.mean([fn(r, gold) for r in recs]))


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


def write_exposure_tables(ref, names, dev_runs, gold_dev, labels, second_ref=None, second_rows=()):
    """
    The exposure group. Top-k and skipping do not change the ranking, so the main table (table_exposure.tex) has
    one panel: accumulated recall of the shown passages and end-to-end performance. The R@k of the merged ranking
    of all configurations goes to the appendix (table_exposure_ranking.tex). Mark: * paired Wilcoxon p < 0.05
    against ref, on per-question recall values and 0/1 correctness; the rows in second_rows also get a dagger for
    p < 0.05 against second_ref (rerank + top-10 against rerank).
    曝光组。top-k 和跳过不改变排序，所以正文表（table_exposure.tex）只有一层：展示段落的累计召回和端到端表现。
    所有配置的合并排序 R@k 放到附录（table_exposure_ranking.tex）。标记：* 与 ref 比的配对 Wilcoxon p < 0.05，
    用每题的召回值和每题 0/1 是否答对；second_rows 里的行另外标 †：与 second_ref 比 p < 0.05
    （rerank + top-10 对 rerank）。
    """
    rows = [n for n in [ref, *names] if n in dev_runs]
    if ref not in dev_runs:
        return
    width = max(len(labels[n]) for n in rows)

    def per_question(name, fn):
        by_id = {r["query_id"]: r for r in dev_runs[name]}
        return [fn(by_id[q], gold_dev) for q in sorted(by_id)]

    def refs(name):
        """(reference, mark) pairs the row is tested against.   这一行要比较的（参照, 标记）。"""
        if name == ref:
            return []
        pairs = [(ref, "*")]
        if name in second_rows and second_ref in dev_runs:
            pairs.append((second_ref, "\\dagger"))
        return pairs

    def cell(value, marks):
        return f"{value:.2f}" + (f"\\rlap{{$^{{{''.join(marks)}}}$}}" if marks else "")

    def recall_cell(name, fn):
        values = per_question(name, fn)
        marks = [m for r, m in refs(name) if wilcoxon_values(per_question(r, fn), values) < 0.05]
        return cell(100 * float(np.mean(values)), marks)

    def end_cell(name, metric):
        marks = [m for r, m in refs(name) if wilcoxon(dev_runs[r], dev_runs[name], metric) < 0.05]
        return cell(accuracy(dev_runs[name])[metric], marks)

    def line(name, cells):
        return f"    {labels[name]:<{width}} & " + " & ".join(f"{c:<25}" for c in cells) + " \\\\"

    def exposure_row(name):
        ends = [end_cell(name, m) for m in TABLE_METRICS]
        return line(name, [recall_cell(name, accumulated_recall), recall_cell(name, shown_precision), *ends])

    def ranking_row(name):
        return line(name, [recall_cell(name, fn) for col, fn in RECALL_COLUMNS if col != "Accum."])

    head = [
        "% Generated by report/scripts/report_data.py from results/autodl_dev400/; do not edit by hand.",
        f"% Dev set (400 questions); paired Wilcoxon signed-rank test against {ref} (official significance_test.py),",
        "% on per-question recall values and 0/1 correctness, no correction.",
        "% \\rlap keeps the significance mark out of the column width, so the numbers stay aligned.",
        f"% Dagger: p < 0.05 against {second_ref}, only for: {', '.join(second_rows) or '-'}.",
    ]
    # Caption sentence for the dagger, only when a row has one   † 的标题说明，只在有行要标 † 时加
    dagger = " $^{\\dagger}$~$p<0.05$ against re-ranking alone." if second_rows else ""
    start = [
        # Smaller font and column gaps, so the table fits the column width (\columnwidth)
        # 缩小字号和列间距，让表格不超出单栏宽度
        "  \\footnotesize",
        "  \\setlength{\\tabcolsep}{4pt}",
    ]
    main = [
        *head,
        "% Accum.: accumulated recall (%) of all intermediate retrieval steps, i.e. entity recall of the passages",
        "% shown at all Search steps. Prec.: per-question passage precision of the shown passages (shown_precision),",
        "% averaged. R@k of the merged ranking: table_exposure_ranking.tex (appendix).",
        "\\begin{table}[t]",
        "  \\caption{Improving entity exposure on the dev set (400 questions). $^{*}$~$p<0.05$ against the "
        "baseline." + dagger + "}",
        "  \\label{tab:exposure}",
        *start,
        "  \\begin{tabular}{@{}lrrrrrrr@{\\hspace{8pt}}}",
        "    \\toprule",
        "    & \\multicolumn{2}{c}{Exposure} & \\multicolumn{5}{c}{End-to-end} \\\\",
        "    \\cmidrule(lr){2-3} \\cmidrule(l){4-8}",
        # Two-line headers, so the wider names do not widen the columns   两行表头，名字变长但列不变宽
        "    & \\shortstack{Accum.\\\\recall} & \\shortstack{Passage\\\\prec.} & EM & SM$_{10\\%}$ & SM$_{20\\%}$ "
        "& SM$_{50\\%}$ & SM$_{90\\%}$ \\\\",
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
        "(paired Wilcoxon signed-rank test)." + dagger + "}",
        "  \\label{tab:exposure-ranking}",
        *start,
        "  \\begin{tabular}{@{}lrrrr@{\\hspace{8pt}}}",
        "    \\toprule",
        "    & R@3 & R@10 & R@100 & R@1000 \\\\",
        "    \\midrule",
        *[ranking_row(n) for n in rows],
        "    \\bottomrule",
        "  \\end{tabular}",
        "\\end{table}",
    ]
    EXPOSURE_RANKING_TABLE.write_text("\n".join(appendix) + "\n", encoding="utf-8", newline="\n")


def write_aggregation_table(dev_runs, gold_dev):
    """
    report/tables/table_aggregation.tex: compression in two panels. Top: on the baseline (three passages per
    search), against the baseline. Bottom: on rerank + top-10, against rerank + top-10 (the same passages are shown,
    only the compression differs). Columns: tokens of the last agent prompt (the context the answer is given from),
    accumulated recall of the shown passages, EM and SM. Mark: paired Wilcoxon p < 0.05 against the panel's first
    row, on per-question recall values and 0/1 correctness; no test for the prompt length.
    report/tables/table_aggregation.tex：压缩，分上下两部分。上：在 baseline 上（每次搜索 3 个段落），与 baseline 比。
    下：在 rerank + top-10 上，与 rerank + top-10 比（展示的段落相同，只有压缩不同）。列：最后一次智能体 prompt 的
    token 数（作答时的上下文）、展示段落的累计召回、EM 和 SM。标记：与本部分第一行比的配对 Wilcoxon p < 0.05，
    用每题的召回值和每题 0/1 是否答对；prompt 长度不做检验。
    """
    panels = [
        (
            "On the baseline",
            "baseline",
            [
                ("baseline", "ReAct baseline"),
                ("compress_step_facts", "+ step compression"),
                ("compress_cumulative_facts", "+ cumul. compression"),
            ],
        ),
        (
            "On re-ranking with ten passages",
            "rerank_topk10",
            [
                ("rerank_topk10", "Rerank, top-10"),
                ("rerank_topk10_compress", "+ step compression"),
                ("rerank_topk10_compress_cumulative", "+ cumul. compression"),
            ],
        ),
    ]

    def per_question(name):
        by_id = {r["query_id"]: r for r in dev_runs[name]}
        return [accumulated_recall(by_id[q], gold_dev) for q in sorted(by_id)]

    def mark(p, is_ref):
        return "" if is_ref or p >= 0.05 else "\\rlap{$^{*}$}"

    def row(name, label, ref):
        recs = dev_runs[name]
        is_ref = name == ref
        prompt = f"{sum(r['prompt_tokens_per_call'][-1] for r in recs) / len(recs):,.0f}".replace(",", "{,}")
        values = per_question(name)
        accum = f"{100 * float(np.mean(values)):.2f}" + mark(wilcoxon_values(per_question(ref), values), is_ref)
        acc = accuracy(recs)
        ends = [f"{acc[m]:.2f}" + mark(wilcoxon(dev_runs[ref], recs, m), is_ref) for m in TABLE_METRICS]
        return f"    {label} & " + " & ".join([prompt, accum, *ends]) + " \\\\"

    lines = [
        "% Generated by report/scripts/report_data.py from results/autodl_dev400/; do not edit by hand.",
        "% Dev set (400 questions); paired Wilcoxon signed-rank test against the first row of each panel",
        "% (official significance_test.py), no correction. Prompt: mean tokens of the last agent prompt.",
        "\\begin{table}[t]",
        "  \\caption{Supporting evidence aggregation on the dev set (400 questions). Prompt: mean tokens of the "
        "final prompt. $^{*}$~$p<0.05$ against the first row of the panel.}",
        "  \\label{tab:aggregation}",
        "  \\footnotesize",
        "  \\setlength{\\tabcolsep}{3pt}",
        "  \\begin{tabular}{@{}lrrrrrrr@{\\hspace{6pt}}}",
        "    \\toprule",
        "    & Prompt & \\shortstack{Accum.\\\\recall} & EM & SM$_{10\\%}$ & SM$_{20\\%}$ & SM$_{50\\%}$ "
        "& SM$_{90\\%}$ \\\\",
    ]
    for _title, ref, rows in panels:
        if any(n not in dev_runs for n, _ in rows):
            continue
        # No panel titles (too wide); the \\midrule separates the panels   不加分组标题（太宽），用 \\midrule 分隔
        lines.append("    \\midrule")
        lines += [row(n, label, ref) for n, label in rows]
    lines += ["    \\bottomrule", "  \\end{tabular}", "\\end{table}"]
    AGGREGATION_TABLE.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def write_recall_tables(dev_runs, gold_dev):
    """report/tables/table_coverage.tex, table_combos.tex (write_recall_table), table_exposure.tex and
    table_exposure_ranking.tex (write_exposure_tables)."""
    groups = {group: (ref, names) for group, ref, names in DEV_GROUPS}
    ref, names = groups["Increasing retrieval coverage"]
    write_recall_table(
        COVERAGE_TABLE,
        "tab:coverage",
        "Increasing retrieval coverage on the dev set (400 questions). $^{*}$~$p<0.05$ against the baseline.",
        ref,
        names,
        dev_runs,
        gold_dev,
        DEV_LABELS,
    )
    ref, _ = groups["Improving entity exposure"]
    # Order of the report text; rerank + top-10 last, also tested against rerank alone (dagger)
    # 与报告正文的顺序一致；rerank + top-10 放最后，另外和单独的 rerank 比较（†）
    write_exposure_tables(
        ref,
        ["topk5", "topk10", "skip_passage", "rerank", "rerank_topk10"],
        dev_runs,
        gold_dev,
        {
            **DEV_LABELS,
            "rerank": "+ rerank",
            "topk5": "+ top-5",
            "topk10": "+ top-10",
            "skip_passage": "+ skip seen passages",
            "skip_document": "+ skip seen documents",
            "rerank_topk10": "+ rerank, top-10",
        },
        second_ref="rerank",
        second_rows=("rerank_topk10",),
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
    write_aggregation_table(dev_runs, gold_dev)
    write_test_table(test_runs, gold_test)
    write_oracle_table(test_runs, gold_test)
    out.append("\n## Missing (not in the repository yet)\n")
    out.append("\n".join(f"- {m}" for m in missing) or "- none")
    OUT.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    print(f"written {rel(OUT)}; missing: {len(missing)}")


if __name__ == "__main__":
    main()
