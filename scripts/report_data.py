"""
Every number the report uses, computed only from the results kept in the repository:
    results/cluster_test1258/   test set (1258 questions), cluster runs
    results/autodl_dev400/      dev set (400 questions), AutoDL runs
plus the qrels and the numbers copied from the TRQA paper (PAPER below). Writes results/report_data.md, one
section per table of the report, each with the files it was computed from. A run that is not in the repository
yet is listed as missing and left out, so the script can be run at any time.
报告用到的每个数字，只从仓库里保存的结果计算（上面两个文件夹），再加上 qrels 和从 TRQA 论文抄来的数字（下面的
PAPER）。写出 results/report_data.md，报告里每张表一节，每节写明数字来自哪些文件。还不在仓库里的运行会列为缺失并
跳过，所以随时都可以运行。

Sections / 各节：
    1  Phase 1 retrieval: R@k of Contriever (test) vs the paper
    2  Phase 1 end-to-end: single retrieval and ReAct (test) vs the paper (Table 8)
    3  Bottleneck: where the relevant entities end up (test; scripts/bottleneck_table.py)
    4  Oracle: accuracy with all relevant passages given (dev, and test when run)
    5  Phase 2 on test: accuracy, McNemar vs baseline, Holm over the tests of this table
    6  Phase 2 on test, mechanism: what the model was shown, answer types (scripts/analysis_tables.py)
    7  Phase 2 on dev: every configuration by group, McNemar vs its reference (uncorrected)
    1  第一阶段检索：Contriever 的 R@k（test）与论文对比
    2  第一阶段端到端：单次检索和 ReAct（test）与论文 Table 8 对比
    3  瓶颈：相关实体落在哪里（test；scripts/bottleneck_table.py）
    4  Oracle：给出全部相关段落时的准确率（dev，test 跑完后也有）
    5  第二阶段 test：准确率、与 baseline 的 McNemar 检验、本表内的 Holm 校正
    6  第二阶段 test 的机制：模型看到了什么、答案类型（scripts/analysis_tables.py）
    7  第二阶段 dev：按组列出每个配置，与其参照比的 McNemar（未校正）

Usage / 用法：
    python scripts/report_data.py
"""

import json
from collections import Counter
from pathlib import Path

from analysis_tables import answer_type
from bottleneck_table import bottleneck, load_qrels
from compare_runs import mcnemar_exact

from dra.evaluation import entity_id

ROOT = Path(__file__).resolve().parent.parent
TEST = ROOT / "results" / "cluster_test1258"
DEV = ROOT / "results" / "autodl_dev400"
QRELS_TEST = ROOT / "external/total-recall-qa/dataset/TRQA/wiki2/test/trec_qrels_wiki2_test.txt"
QRELS_DEV = ROOT / "dev" / "trec_qrels_wiki2_dev400.txt"
OUT = ROOT / "results" / "report_data.md"

SM = ["1.0", "5.0", "10.0", "20.0", "50.0", "90.0"]
METRICS = ["EM"] + [f"SM{t[:-2]}" for t in SM]

# Numbers from the TRQA paper (Wiki2, partial corpus for Table 8; full corpus for Table 4).
# 从 TRQA 论文抄来的数字（Table 8 是 Wiki2 partial 语料；Table 4 是完整语料）。
PAPER = {
    "retrieval (Table 4, Contriever, full corpus)": {"R@3": 0.80, "R@10": 2.32, "R@100": 8.65, "R@1000": 26.82},
    "single retrieval (Table 8, E5, K=50)": {"EM": 3.42, "SM10": 7.00, "SM20": 8.82, "SM50": 14.47, "SM90": 24.32},
    "ReAct (Table 8, E5)": {"EM": 4.53, "SM10": 15.58, "SM20": 17.01, "SM50": 24.32, "SM90": 38.79},
}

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

# Dev groups (docs/results_log.md 5a) and the reference each group is compared with.
# dev 分组（docs/results_log.md 5a 节）以及每组比较的参照。
DEV_GROUPS = [
    ("0 diagnosis", "baseline", ["baseline", "oracle_react"]),
    ("A change queries", "baseline", ["controller", "memory_v2"]),
    ("B1 show more", "baseline", ["topk5", "topk10", "skip_passage", "skip_document"]),
    ("B2 rerank", "baseline", ["rerank"]),
    ("B3 fusion", "baseline", ["fusion"]),
    ("C change context", "baseline", ["compress_step", "compress_cumulative", "compress_step_facts",
                                      "compress_cumulative_facts"]),
    ("D on top of rerank", "rerank", ["rerank_skip", "rerank_topk5", "rerank_topk5_skip", "rerank_topk10",
                                      "rerank_topk10_compress", "rerank_fusion"]),
]  # fmt: skip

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


def mcnemar(a, b, metric):
    """p of the exact McNemar test on the questions both runs answered (matched by query_id)."""
    b_of = {r["query_id"]: r for r in b}
    pairs = [(correct(r, metric), correct(b_of[r["query_id"]], metric)) for r in a if r["query_id"] in b_of]
    return mcnemar_exact(sum(x and not y for x, y in pairs), sum(y and not x for x, y in pairs))


def holm(pvalues):
    """Holm-adjusted p values, same order as given.   Holm 校正后的 p 值，顺序与输入相同。"""
    order = sorted(range(len(pvalues)), key=lambda i: pvalues[i])
    adjusted, running = [0.0] * len(pvalues), 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (len(pvalues) - rank) * pvalues[i]))
        adjusted[i] = running
    return adjusted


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
    out.append("## 3. Bottleneck analysis of the ReAct baseline: where the relevant entities end up (test)\n")
    # Property of the question set, not of a run: distinct entities (passage id before the last "-") of the
    # relevant passages of each test question in the qrels.
    # 题集本身的属性，与运行无关：qrels 里每道 test 题相关段落的不同实体数（段落 id 最后一个 "-" 之前的部分）。
    entities = [len({entity_id(p) for p in ids}) for ids in gold_test.values()]
    out.append(
        f"Test qrels: {len(entities)} questions, {sum(entities)} relevant entities, "
        f"{sum(entities) / len(entities):.2f} per question (min {min(entities)}, max {max(entities)}).\n"
    )
    names = [n for n in ["baseline", "oracle_react"] if n in test_runs]
    results = {n: bottleneck(test_runs[n], gold_test) for n in names}
    keys = [k for k in results[names[0]] if k != "relevant entities/q"]
    rows = [[k, *[str(results[n][k]) if k == "questions" else f2(results[n][k]) for n in names]] for k in keys]
    out.append(table(["", *names], rows))
    out.append(
        "\nEntity recall averaged over questions (official definition). retrieved = official entity_recall "
        "(all) of the merged ranking; shown = the same recall on the passages of the Search observations; "
        "oracle_react has no merged ranking, so retrieved = shown. Code: `scripts/bottleneck_table.py`.\n"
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
    out.append(table(["split", "run", *METRICS], rows))
    out.append(
        "\noracle_react: all relevant passages (at most 50) in ReAct's Observation 1, answer with Finish. "
        f"oracle_single lenient: answer taken without the `<answer>` tag. Source of oracle_single: "
        f"`{rel(single)}`.\n"
    )


def section_test_phase2(out, test_runs, gold_test):
    names = [n for n in TEST_PHASE2 if n in test_runs]
    out.append("## 5. Phase 2 on test: accuracy and McNemar vs baseline\n")
    rows = [[n, *[f2(accuracy(test_runs[n])[m]) for m in METRICS]] for n in names]
    out.append(table(["config", *METRICS], rows))
    tests = [(n, m, mcnemar(test_runs["baseline"], test_runs[n], m)) for n in names[1:] for m in METRICS]
    adjusted = holm([p for *_, p in tests])
    out.append(f"\nExact McNemar p (vs baseline) and Holm-adjusted p over the {len(tests)} tests of this table:\n")
    rows = [
        [n, m, f"{p:.4f}", f"{a:.4f}", "yes" if a < 0.05 else "no"]
        for (n, m, p), a in zip(tests, adjusted, strict=True)
    ]
    out.append(table(["config", "metric", "p", "Holm p", "significant (0.05)"], rows))

    out.append("\n## 6. Phase 2 on test: mechanism\n")
    rows = []
    for n in names:
        b = bottleneck(test_runs[n], gold_test)
        types = Counter(answer_type(r.get("prediction")) for r in test_runs[n])
        rows.append([n, f2(b["relevant entities shown/q"]), f2(b["precision of shown passages %"]),
                     types["numeric"], types["abstain"], types["broken"], types["other"], types["none"]])  # fmt: skip
    out.append(table(["config", "relevant entities shown/q", "precision %", "numeric", "abstain", "broken",
                      "other", "no answer"], rows))  # fmt: skip
    out.append("\nAnswer types: keyword rules of `scripts/analysis_tables.py` (table D). Sources: " +
               ", ".join(f"`{rel(TEST_RUNS[n])}`" for n in names) + ".\n")  # fmt: skip


def section_dev(out, dev_runs, dev_files):
    out.append("## 7. Phase 2 on dev: all configurations by group\n")
    out.append("McNemar p vs the group's reference, uncorrected (dev is for choosing configurations).\n")
    for group, ref, names in DEV_GROUPS:
        present = [n for n in names if n in dev_runs and n != ref]
        if not present or ref not in dev_runs:
            continue
        rows = [[f"{ref} (reference)", *[f2(accuracy(dev_runs[ref])[m]) for m in METRICS], ""]]
        for n in present:
            acc = accuracy(dev_runs[n])
            ps = {m: mcnemar(dev_runs[ref], dev_runs[n], m) for m in METRICS}
            sig = ", ".join(m for m in METRICS if ps[m] < 0.05) or "none"
            rows.append([n, *[f2(acc[m]) for m in METRICS], sig])
        out.append(f"\n### {group} (vs {ref})\n")
        out.append(table(["config", *METRICS, "p < 0.05 (uncorrected)"], rows))
    out.append("\nSources: " + ", ".join(f"`{rel(p)}`" for p in dev_files.values()) + ".\n")


def main():
    test_runs = load_runs(TEST_RUNS)
    dev_files = dev_paths()
    dev_runs = load_runs(dev_files)
    for _group, _ref, names in DEV_GROUPS:
        missing.extend(f"dev: {n}" for n in names if n not in dev_files)
    gold_test = load_qrels(QRELS_TEST)
    load_qrels(QRELS_DEV)  # fails early if the dev qrels are missing / dev qrels 不在时尽早报错

    out = ["# Report data (generated by scripts/report_data.py; do not edit by hand)\n"]
    section_phase1(out, test_runs)
    section_bottleneck(out, test_runs, gold_test)
    section_oracle(out, dev_runs, test_runs)
    section_test_phase2(out, test_runs, gold_test)
    section_dev(out, dev_runs, dev_files)
    out.append("\n## Missing (not in the repository yet)\n")
    out.append("\n".join(f"- {m}" for m in missing) or "- none")
    OUT.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    print(f"written {rel(OUT)}; missing: {len(missing)}")


if __name__ == "__main__":
    main()
