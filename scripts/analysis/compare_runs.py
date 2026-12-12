"""
Compare two ReAct results files question by question and write a report with counts and examples (no conclusions).
逐题比较两个 ReAct 结果文件，写出一份只有统计数字和例子的报告（不含结论）。

Everything is computed from the per-question records in the same way for both files, so it also works for
Phase 1 files that have no Phase 2 fields (search_log, finish_reason): repeats and new entities are recomputed
from reasoning_path (the passage ids shown at each Search).
两个文件用同样的方式、只从逐题记录计算，所以没有 Phase 2 字段（search_log、finish_reason）的 Phase 1 文件也能用：
重复和新实体是根据 reasoning_path（每次 Search 展示的段落 id）重新算的。

Definitions / 定义：
    shown passages      the passage ids of each Search observation (top-k after skipping, if skip_seen is on)
                        每次 Search 的 observation 里的段落 id（开了 skip_seen 时是跳过之后的 top-k）
    repeated passage    a shown passage id already shown earlier in the same question / 同一题里之前已展示过的段落
    new entity          an entity (passage id prefix) not shown earlier in the same question
                        同一题里之前没有展示过的实体（段落 id 的前缀）
    repeated query      a Search query equal to an earlier one of the same question (case and spaces ignored)
                        与同一题之前某次 Search 查询相同（忽略大小写和首尾空格）

Outputs / 输出：
    <out>.md    the report / 报告
    <out>.csv   one row per question with both runs side by side / 每题一行，两次运行并排

Usage / 用法：
    python scripts/analysis/compare_runs.py \\
        --a results/generation/react_qwen7b_fp16_vllm.jsonl --name_a baseline \\
        --b results/generation/phase2/test_memory.jsonl --name_b memory \\
        --out results/analysis/baseline_vs_memory
"""

import argparse
import csv
import json
import math
from collections import Counter
from fractions import Fraction
from pathlib import Path

from dra import config
from dra.evaluation import entity_id


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--a", type=Path, required=True, help="first results file (e.g. the baseline) / 第一个结果文件")
    parser.add_argument("--b", type=Path, required=True, help="second results file / 第二个结果文件")
    parser.add_argument("--name_a", default="A")
    parser.add_argument("--name_b", default="B")
    parser.add_argument(
        "--out", type=Path, required=True, help="output path without extension / 输出路径（不含扩展名）"
    )
    parser.add_argument(
        "--examples",
        type=int,
        default=15,
        help="questions shown in full per group, in file order / 每组完整列出的题数（按文件顺序）",
    )
    return parser.parse_args()


# ---------------------------------------------------------------------------
# Per-question facts / 每题的事实
# ---------------------------------------------------------------------------


def norm_query(q):
    return " ".join(str(q).lower().split())


def question_stats(record):
    """
    Facts of one question computed from its record (same for every results file).
    根据一道题的记录算出的事实（所有结果文件算法相同）。
    """
    path = record.get("reasoning_path", [])
    searches = [s for s in path if s.get("action_type") == "search"]
    steps = []
    shown, entities, queries = set(), set(), set()
    for s in searches:
        ids = s.get("doc_ids") or []
        q = norm_query(s.get("search_query", ""))
        new_entities = {entity_id(i) for i in ids} - entities
        steps.append(
            {
                "query": s.get("search_query", ""),
                "think": s.get("think", ""),
                "doc_ids": ids,
                "repeated_passages": sum(i in shown for i in ids),
                "new_entities": len(new_entities),
                "repeated_query": q in queries,
            }
        )
        shown.update(ids)
        entities.update(entity_id(i) for i in ids)
        queries.add(q)
    return {
        "num_searches": len(searches),
        "num_lookups": sum(s.get("action_type") == "lookup" for s in path),
        "num_rounds": len(path),
        "steps": steps,
        "shown_passages": sum(len(s["doc_ids"]) for s in steps),
        "distinct_passages": len(shown),
        "distinct_entities": len(entities),
    }


def soft(record, tol):
    return bool({float(k): v for k, v in record["soft_matches"].items()}[float(tol)])


def load(path):
    with open(path, encoding="utf-8") as f:
        return {r["query_id"]: r for r in (json.loads(line) for line in f if line.strip())}


# ---------------------------------------------------------------------------
# Report / 报告
# ---------------------------------------------------------------------------


def pct(x, n):
    return f"{100 * x / n:.2f}" if n else "-"


def table(header, rows):
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(lines) + "\n"


def cell(text, limit=200):
    text = " ".join(str(text).split()).replace("|", "\\|")
    return text if len(text) <= limit else text[: limit - 3] + "..."


def overall_rows(runs, tolerances):
    """runs: [(name, records, stats)] -> rows of the overall table."""
    rows = []

    def add(label, fn):
        rows.append([label] + [fn(recs, st) for _, recs, st in runs])

    def mean(values):
        values = list(values)
        return f"{sum(values) / len(values):.2f}" if values else "-"

    add("questions", lambda r, s: len(r))
    add("EM %", lambda r, s: pct(sum(x["exact_match"] for x in r), len(r)))
    for t in tolerances:
        add(f"SM {t:g} %", lambda r, s, t=t: pct(sum(soft(x, t) for x in r), len(r)))
    add("mean searches", lambda r, s: mean(x["num_searches"] for x in s))
    add("mean lookups", lambda r, s: mean(x["num_lookups"] for x in s))
    add("mean valid rounds", lambda r, s: mean(x["num_rounds"] for x in s))
    add("mean LLM calls", lambda r, s: mean(x.get("llm_calls", 0) for x in r))
    add("questions without search", lambda r, s: sum(x["num_searches"] == 0 for x in s))
    add("forced finish", lambda r, s: sum(bool(x.get("forced_finish")) for x in r))
    add("mean distinct passages shown", lambda r, s: mean(x["distinct_passages"] for x in s))
    add("mean distinct entities shown", lambda r, s: mean(x["distinct_entities"] for x in s))

    def all_steps(s):
        return [st for x in s for st in x["steps"]]

    add(
        "searches with no new entity %",
        lambda r, s: pct(sum(st["new_entities"] == 0 for st in all_steps(s)), len(all_steps(s))),
    )
    add(
        "searches with a repeated query %",
        lambda r, s: pct(sum(st["repeated_query"] for st in all_steps(s)), len(all_steps(s))),
    )
    add(
        "shown passages already shown before %",
        lambda r, s: pct(sum(st["repeated_passages"] for st in all_steps(s)), sum(x["shown_passages"] for x in s)),
    )
    # Missing recall counts as 0, as in the official code.   没有的按 0 算，与官方一致。
    for key in [f"entity_recall@{k}" for k in config.RECALL_KS] + ["entity_recall"]:
        add(f"{key} %", lambda r, s, key=key: f"{100 * sum(x.get(key, 0.0) for x in r) / len(r):.2f}")
    add("mean seconds/question", lambda r, s: mean(x.get("seconds", 0) for x in r))
    return rows


def mcnemar_exact(b, c):
    """
    Exact two-sided McNemar test. b, c: questions correct only in the first / only in the second run.
    Under "no difference" each of the b + c questions is equally likely to fall on either side, so
    min(b, c) ~ Binomial(b + c, 0.5); p = 2 * P(X <= min(b, c)), capped at 1 (1 when b + c = 0).
    Exact integer arithmetic, so it also works for large b + c.
    精确双侧 McNemar 检验。b、c：只有第一次 / 只有第二次运行答对的题数。若两者没有差别，这 b + c 道题
    落在哪一边的机会相等，所以 min(b, c) ~ 二项分布(b + c, 0.5)；p = 2 * P(X <= min(b, c))，最大为 1
    （b + c = 0 时为 1）。用整数精确计算，b + c 很大时也不会溢出。
    """
    n = b + c
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, i) for i in range(min(b, c) + 1))
    return min(1.0, float(Fraction(2 * tail, 2**n)))


def outcome(a_ok, b_ok):
    return {(True, True): "both", (True, False): "a_only", (False, True): "b_only", (False, False): "neither"}[
        (bool(a_ok), bool(b_ok))
    ]


def compare(a_name, b_name, a_recs, b_recs, tolerances, examples):
    ids = [qid for qid in a_recs if qid in b_recs]
    only_a = [qid for qid in a_recs if qid not in b_recs]
    only_b = [qid for qid in b_recs if qid not in a_recs]
    A = [a_recs[q] for q in ids]
    B = [b_recs[q] for q in ids]
    sa = [question_stats(r) for r in A]
    sb = [question_stats(r) for r in B]
    n = len(ids)
    md = [f"# {a_name} vs {b_name}\n"]
    md.append(
        f"Questions in both files: {n}; only in {a_name}: {len(only_a)}; only in {b_name}: {len(only_b)}. "
        "All numbers below are over the questions in both files.\n"
    )

    md.append("## 1. Overall\n")
    md.append(table(["", a_name, b_name], overall_rows([(a_name, A, sa), (b_name, B, sb)], tolerances)))

    md.append("## 2. Per-question outcome\n")
    md.append(
        f"Counts of questions: correct in both / only in {a_name} / only in {b_name} / in neither. "
        f"McNemar p: exact two-sided McNemar test on the questions correct in only one run "
        f"(binomial test of 'only {a_name}' vs 'only {b_name}' with p = 0.5), not corrected for multiple tests.\n"
    )
    rows = []
    for label, fn in [("EM", lambda r: r["exact_match"])] + [
        (f"SM {t:g}", lambda r, t=t: soft(r, t)) for t in tolerances
    ]:
        c = Counter(outcome(fn(x), fn(y)) for x, y in zip(A, B, strict=True))
        p = mcnemar_exact(c["a_only"], c["b_only"])
        rows.append([label, c["both"], c["a_only"], c["b_only"], c["neither"], f"{p:.4f}"])
    md.append(table(["metric", "both", f"only {a_name}", f"only {b_name}", "neither", "McNemar p"], rows))
    same_pred = sum(norm_query(x["prediction"]) == norm_query(y["prediction"]) for x, y in zip(A, B, strict=True))
    md.append(f"Same prediction (case and spaces ignored): {same_pred} of {n}.\n")

    md.append("## 3. Number of searches per question\n")
    buckets = [str(i) for i in range(10)] + [">=10"]

    def bucket(k):
        return str(k) if k < 10 else ">=10"

    ca = Counter(bucket(x["num_searches"]) for x in sa)
    cb = Counter(bucket(x["num_searches"]) for x in sb)
    md.append(table(["searches", a_name, b_name], [[b_, ca[b_], cb[b_]] for b_ in buckets]))
    diff = Counter(
        "fewer"
        if y["num_searches"] < x["num_searches"]
        else "more"
        if y["num_searches"] > x["num_searches"]
        else "same"
        for x, y in zip(sa, sb, strict=True)
    )
    md.append(
        f"Per question, {b_name} has fewer searches than {a_name}: {diff['fewer']}, the same: {diff['same']}, "
        f"more: {diff['more']}.\n"
    )

    md.append("## 4. EM outcome by change in number of searches\n")
    cross = Counter(
        (
            outcome(x["exact_match"], y["exact_match"]),
            "fewer"
            if tb["num_searches"] < ta["num_searches"]
            else "more"
            if tb["num_searches"] > ta["num_searches"]
            else "same",
        )
        for x, y, ta, tb in zip(A, B, sa, sb, strict=True)
    )
    md.append(
        table(
            [f"searches in {b_name} vs {a_name}", "both", f"only {a_name}", f"only {b_name}", "neither"],
            [[d] + [cross[(o, d)] for o in ("both", "a_only", "b_only", "neither")] for d in ("fewer", "same", "more")],
        )
    )

    md.append("## 5. Entity recall (all) per question\n")
    rec = Counter(
        "higher"
        if y.get("entity_recall", 0.0) > x.get("entity_recall", 0.0)
        else "lower"
        if y.get("entity_recall", 0.0) < x.get("entity_recall", 0.0)
        else "same"
        for x, y in zip(A, B, strict=True)
    )
    md.append(f"{b_name} compared with {a_name}: higher {rec['higher']}, same {rec['same']}, lower {rec['lower']}.\n")

    md.append("## 6. Examples\n")
    md.append(
        f"Questions where EM differs, the first {examples} of each group in file order. Per Search: query, "
        "shown passage ids, number of repeated passages, number of new entities, whether the query repeats an "
        "earlier one.\n"
    )
    groups = [
        (f"EM correct only in {a_name}", "a_only"),
        (f"EM correct only in {b_name}", "b_only"),
    ]
    for title, key in groups:
        chosen = [i for i in range(n) if outcome(A[i]["exact_match"], B[i]["exact_match"]) == key]
        md.append(f"### {title} ({len(chosen)} questions)\n")
        for i in chosen[:examples]:
            md.append(f"#### {ids[i]}\n")
            md.append(f"- question: {cell(A[i]['question'], 1000)}\n- gold: {cell(A[i]['gold'])}\n")
            for name, r, s in ((a_name, A[i], sa[i]), (b_name, B[i], sb[i])):
                md.append(
                    f"\n**{name}**: prediction `{cell(r['prediction'])}`, searches {s['num_searches']}, "
                    f"lookups {s['num_lookups']}, forced finish {bool(r.get('forced_finish'))}\n"
                )
                if s["steps"]:
                    md.append(
                        table(
                            ["#", "think", "query", "doc ids", "repeated", "new entities", "repeated query"],
                            [
                                [
                                    j,
                                    cell(st["think"], 150),
                                    cell(st["query"]),
                                    " ".join(st["doc_ids"]),
                                    st["repeated_passages"],
                                    st["new_entities"],
                                    "yes" if st["repeated_query"] else "",
                                ]
                                for j, st in enumerate(s["steps"], start=1)
                            ],
                        )
                    )
            md.append("")

    csv_rows = []
    for qid, x, y, ta, tb in zip(ids, A, B, sa, sb, strict=True):
        row = {"query_id": qid, "question": x["question"], "gold": x["gold"]}
        for name, r, s in ((a_name, x, ta), (b_name, y, tb)):
            row.update(
                {
                    f"{name}_prediction": r["prediction"],
                    f"{name}_em": int(bool(r["exact_match"])),
                    **{f"{name}_sm{t:g}": int(soft(r, t)) for t in tolerances},
                    f"{name}_searches": s["num_searches"],
                    f"{name}_lookups": s["num_lookups"],
                    f"{name}_forced_finish": int(bool(r.get("forced_finish"))),
                    f"{name}_distinct_entities": s["distinct_entities"],
                    f"{name}_searches_no_new_entity": sum(st["new_entities"] == 0 for st in s["steps"]),
                    f"{name}_repeated_queries": sum(st["repeated_query"] for st in s["steps"]),
                    f"{name}_entity_recall": r.get("entity_recall", 0.0),
                    f"{name}_queries": " || ".join(st["query"] for st in s["steps"]),
                }
            )
        csv_rows.append(row)
    return "\n".join(md), csv_rows


def main():
    args = parse_args()
    a_recs, b_recs = load(args.a), load(args.b)
    report, rows = compare(args.name_a, args.name_b, a_recs, b_recs, config.SOFT_MATCH_TOLERANCES, args.examples)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    title, rest = report.split("\n", 1)
    files = f"Files: {args.name_a} = `{args.a}`, {args.name_b} = `{args.b}`\n"
    md_path = args.out.with_suffix(".md")
    md_path.write_text(f"{title}\n\n{files}{rest}", encoding="utf-8")
    csv_path = args.out.with_suffix(".csv")
    with open(csv_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["query_id"])
        writer.writeheader()
        writer.writerows(rows)
    print(f"report -> {md_path}\nper question -> {csv_path}")


if __name__ == "__main__":
    main()
