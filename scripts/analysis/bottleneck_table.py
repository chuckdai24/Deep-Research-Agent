"""
Where the relevant entities end up in a ReAct run: not retrieved / retrieved but never shown / shown. Reads only
the per-question results file of script 05 and the qrels, so every number can be traced back to those two files.
ReAct 运行里相关实体落在哪里：没检索到 / 检索到但没展示 / 展示了。只读脚本 05 的逐题结果文件和 qrels，
所以每个数字都能追溯到这两个文件。

Per question, averaged over the questions of the run (as the official entity recall; a question without a Search
or without qrels counts as 0):
每道题算一次，再对运行里的题目取平均（与官方 entity recall 相同；没有 Search 或没有 qrels 的题按 0 算）：
    retrieved   the official entity recall of the merged ranking, whole list ("entity_recall" of the record,
                written by script 05): relevant entities in the top 1000 of at least one Search
                官方合并排序的实体召回，整个列表（记录里的 "entity_recall"，脚本 05 写的）：至少在一次 Search 的
                前 1000 里出现过的相关实体
    shown       the same recall on the passages shown to the model: the doc_ids of every Search step of
                reasoning_path (scripts/analysis/analysis_tables.py, table C, computes the same)
                同样的召回，但只算展示给模型的段落：reasoning_path 里每个 Search 步骤的 doc_ids
                （scripts/analysis/analysis_tables.py 的 C 表算的是同一个数）
    not retrieved = 100 - retrieved;  retrieved, not shown = retrieved - shown
A run without a merged ranking (oracle_react: the passages are given, not searched) has no "entity_recall"; there
retrieved = shown. In other runs the shown passages are always part of the merged ranking, so taking the larger of
the two per question changes nothing.
没有合并排序的运行（oracle_react：段落是直接给的，不是检索的）没有 "entity_recall"；这时 retrieved = shown。其他运行
里展示的段落一定在合并排序里，所以每题取两者中较大的那个不会改变任何结果。
Also printed: the official entity recall of the merged ranking at 3 / 10 / 100 / 1000 and all (record fields
written by script 05, averaged over the questions, missing = 0; "-" for a run that has none, such as oracle_react).
另外输出：官方合并排序的实体召回 @3 / 10 / 100 / 1000 和全部（脚本 05 写的记录字段，对题目取平均，缺失按 0；
完全没有这些字段的运行，例如 oracle_react，显示 "-"）。
Also: relevant entities per question (qrels), relevant entities shown per question, precision of the shown
passages (relevant shown passages / shown passages, over all questions) and precision of the shown entities
(relevant entities shown / distinct entities shown, over all questions; the gold / distractor split of TRQA
Figure 4b).
另外：每题相关实体数（qrels）、每题看到的相关实体数、展示段落的精确度（所有题合起来：相关的展示段落 / 展示段落）、
展示实体的精确度（所有题合起来：看到的相关实体 / 看到的不同实体；即 TRQA Figure 4b 的 gold / 干扰实体划分）。

Usage / 用法：
    python scripts/analysis/bottleneck_table.py \\
        --qrels external/total-recall-qa/dataset/TRQA/wiki2/test/trec_qrels_wiki2_test.txt \\
        baseline=results/cluster_test1258/baseline/test_baseline.jsonl \\
        rerank=results/cluster_test1258/phase2_rerank/test_rerank.jsonl
"""

import argparse
import json
from collections import defaultdict
from pathlib import Path

from dra.evaluation import entity_id

RECALL_KEYS = ["entity_recall@3", "entity_recall@10", "entity_recall@100", "entity_recall@1000", "entity_recall"]


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--qrels", type=Path, required=True, help="TREC qrels of the question set / 题集的 qrels")
    parser.add_argument("runs", nargs="+", help="name=path of a results .jsonl / 结果文件，写成 名字=路径")
    return parser.parse_args()


def load_qrels(path):
    gold = defaultdict(set)
    for line in path.open(encoding="utf-8"):
        parts = line.split()
        if len(parts) >= 4 and int(parts[3]) > 0:
            gold[parts[0]].add(parts[2])
    return gold


def shown_ids(record):
    """Distinct passage ids shown at Search steps.   Search 步骤展示过的不同段落 id。"""
    return {
        d
        for step in record.get("reasoning_path", [])
        if step.get("action_type") == "search"
        for d in (step.get("doc_ids") or [])
    }


def bottleneck(records, gold):
    n = len(records)
    retrieved = shown = 0.0
    n_entities = n_shown_entities = n_shown = n_shown_relevant = n_seen_entities = 0
    for r in records:
        g = gold.get(r["query_id"], set())
        gold_entities = {entity_id(p) for p in g}
        ids = shown_ids(r)
        shown_entities = {entity_id(p) for p in ids} & gold_entities
        n_entities += len(gold_entities)
        n_shown_entities += len(shown_entities)
        n_shown += len(ids)
        n_shown_relevant += len(ids & g)
        n_seen_entities += len({entity_id(p) for p in ids})
        shown_q = len(shown_entities) / len(gold_entities) if gold_entities else 0.0
        shown += shown_q
        retrieved += max(r.get("entity_recall", 0.0), shown_q)
    retrieved, shown = 100 * retrieved / n, 100 * shown / n
    has_recall = any("entity_recall" in r for r in records)
    official = {
        f"official {key} %": (100 * sum(r.get(key, 0.0) for r in records) / n if has_recall else None)
        for key in RECALL_KEYS
    }
    return {
        **official,
        "questions": n,
        "not retrieved %": 100 - retrieved,
        "retrieved, not shown %": retrieved - shown,
        "shown %": shown,
        "relevant entities/q": n_entities / n,
        "relevant entities shown/q": n_shown_entities / n,
        "precision of shown passages %": 100 * n_shown_relevant / max(n_shown, 1),
        "precision of shown entities %": 100 * n_shown_entities / max(n_seen_entities, 1),
    }


def main():
    args = parse_args()
    gold = load_qrels(args.qrels)
    results = {}
    for spec in args.runs:
        name, _, path = spec.partition("=")
        with open(path, encoding="utf-8") as f:
            results[name] = bottleneck([json.loads(line) for line in f if line.strip()], gold)
    keys = list(next(iter(results.values())))
    print("| | " + " | ".join(results) + " |")
    print("|---|" + "---|" * len(results))
    for key in keys:
        cells = [
            str(v[key]) if key == "questions" else ("-" if v[key] is None else f"{v[key]:.2f}")
            for v in results.values()
        ]
        print(f"| {key} | " + " | ".join(cells) + " |")


if __name__ == "__main__":
    main()
