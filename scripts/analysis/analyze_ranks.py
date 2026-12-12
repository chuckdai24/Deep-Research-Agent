"""
Where do the relevant passages and entities rank in a ReAct run? Reads the run files written by script 05
(runs/<stem>.trec and runs/<stem>_steps.jsonl, on the cluster) and the qrels, and reports:
    A. recall of the merged ranking (the official one), at passage and at entity level
    B. recall if every Search step had shown its top k (union over the steps of a question, same queries);
       k = 3 is what the model saw in a run without --skip_seen
    C. the best rank of each relevant entity / passage over all steps of its question (distribution)
ReAct 运行里，相关段落和相关实体排在第几名？读取脚本 05 写出的排序文件（集群上的 runs/<stem>.trec 和
runs/<stem>_steps.jsonl）以及 qrels，报告：
    A. 合并排序（官方用的）上的召回，段落级和实体级
    B. 如果每次 Search 都展示前 k 个时的召回（同一道题各步前 k 个的并集，查询不变）；
       k = 3 就是不加 --skip_seen 的运行里模型看到的
    C. 每个相关实体 / 段落在其题目所有步骤里的最好排名（分布）

Usage (cluster) / 用法（集群）:
    python scripts/analysis/analyze_ranks.py runs/react_qwen7b_fp16_vllm
    python scripts/analysis/analyze_ranks.py runs/test_memory_skip --qrels dev/trec_qrels_wiki2_dev400.txt

Outputs / 输出:
    results/analysis/ranks_<stem>.md    the tables above (small, can be committed) / 上面的表格（小文件，可提交）
    runs/<stem>_gold_ranks.jsonl        per question: best rank and step of every relevant passage / entity
                                        每题：每个相关段落 / 实体的最好排名和所在步骤
All questions in the qrels are counted, so use the qrels of the split the run covers (a full run). Questions
without any Search step have no lines in the run files; they count as recall 0 (as in the official summary).
qrels 里的所有题都计入，所以要用运行所覆盖数据集的 qrels（完整运行）。没有 Search 的题在排序文件里没有行，
按召回 0 计（与官方汇总一致）。
"""

import argparse
import json
from collections import defaultdict
from pathlib import Path

from dra import config
from dra.data import load_qrels, read_trec_run
from dra.evaluation import entity_id

KS = [1, 3, 5, 10, 20, 50, 100, 1000]


def passage_recall(retrieved, gold):
    return len(set(retrieved) & gold) / len(gold)


def entity_recall(retrieved, gold):
    gold_entities = {entity_id(p) for p in gold}
    return len({entity_id(p) for p in retrieved} & gold_entities) / len(gold_entities)


def load_steps(path):
    """{qid: [[passage ids of step 1 in rank order], [step 2], ...]}"""
    steps = defaultdict(list)
    with open(path, encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            steps[row["query_id"]].append((row["step"], [pid for pid, _score in row["ranked"]]))
    return {qid: [ids for _step, ids in sorted(rows)] for qid, rows in steps.items()}


def best_ranks(step_lists, gold):
    """
    Best rank (1 = top) and its step of every relevant passage and entity over all steps; None if never in
    the top 1000.   每个相关段落和实体在所有步骤里的最好排名（1 = 第一名）和所在步骤；不在前 1000 则为 None。
    """
    passages = {pid: None for pid in gold}
    entities = {entity_id(pid): None for pid in gold}
    for step, ids in enumerate(step_lists, start=1):
        for rank, pid in enumerate(ids, start=1):
            if pid in passages and (passages[pid] is None or rank < passages[pid][0]):
                passages[pid] = (rank, step)
            ent = entity_id(pid)
            if ent in entities and (entities[ent] is None or rank < entities[ent][0]):
                entities[ent] = (rank, step)
    return passages, entities


def mean_pct(values):
    return 100 * sum(values) / max(len(values), 1)


def table(header, rows):
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("stem", help="run files without extension, e.g. runs/react_qwen7b_fp16_vllm")
    parser.add_argument("--qrels", default=str(config.QRELS_PATH), help="qrels file (default: test qrels)")
    parser.add_argument("--out_dir", default=str(config.REPO_ROOT / "results" / "analysis"))
    args = parser.parse_args()

    stem = Path(args.stem)
    qrels = load_qrels(args.qrels)
    merged = read_trec_run(stem.with_suffix(".trec"))
    steps = load_steps(stem.parent / f"{stem.name}_steps.jsonl")
    # All questions of the qrels (the run must cover the whole split): a question without any Search has no
    # lines in the run files and counts with recall 0.
    # qrels 里的全部题目（运行必须覆盖整个数据集）：一次都没搜的题在排序文件里没有行，按召回 0 计。
    questions = sorted(q for q in qrels if qrels[q])
    no_search = [qid for qid in questions if qid not in steps]

    # A. merged ranking
    rows_a = []
    for k in KS:
        p = [passage_recall(merged.get(q, [])[:k], qrels[q]) for q in questions]
        e = [entity_recall(merged.get(q, [])[:k], qrels[q]) for q in questions]
        rows_a.append([f"@{k}", f"{mean_pct(p):.2f}", f"{mean_pct(e):.2f}"])
    p_all = [passage_recall(merged.get(q, []), qrels[q]) for q in questions]
    e_all = [entity_recall(merged.get(q, []), qrels[q]) for q in questions]
    rows_a.append(["all", f"{mean_pct(p_all):.2f}", f"{mean_pct(e_all):.2f}"])

    # B. union of the top k of every step
    rows_b = []
    for k in KS:
        p, e, n_ids = [], [], []
        for q in questions:
            union = {pid for ids in steps.get(q, []) for pid in ids[:k]}
            p.append(passage_recall(union, qrels[q]))
            e.append(entity_recall(union, qrels[q]))
            n_ids.append(len(union))
        rows_b.append([k, f"{sum(n_ids) / len(n_ids):.1f}", f"{mean_pct(p):.2f}", f"{mean_pct(e):.2f}"])

    # C. best ranks of relevant passages / entities
    bins = [(1, 3), (4, 5), (6, 10), (11, 20), (21, 50), (51, 100), (101, 1000)]
    count_p, count_e = defaultdict(int), defaultdict(int)
    total_p = total_e = 0
    out_rows = []
    for q in questions:
        passages, entities = best_ranks(steps.get(q, []), qrels[q])
        out_rows.append(
            {
                "query_id": q,
                "num_steps": len(steps.get(q, [])),
                "passages": {pid: list(v) if v else None for pid, v in sorted(passages.items())},
                "entities": {ent: list(v) if v else None for ent, v in sorted(entities.items())},
            }
        )
        for store, counts in ((passages, count_p), (entities, count_e)):
            for v in store.values():
                label = "not in top 1000"
                if v is not None:
                    label = next(f"{lo}-{hi}" for lo, hi in bins if lo <= v[0] <= hi)
                counts[label] += 1
        total_p += len(passages)
        total_e += len(entities)
    labels = [f"{lo}-{hi}" for lo, hi in bins] + ["not in top 1000"]
    rows_c = [
        [lab, count_e[lab], f"{100 * count_e[lab] / total_e:.1f}", count_p[lab], f"{100 * count_p[lab] / total_p:.1f}"]
        for lab in labels
    ]

    report = f"""# Ranks of relevant passages and entities: {stem.name}

Questions: {len(questions)} (without any Search: {len(no_search)}, counted as recall 0).
Relevant entities: {total_e}; relevant passages: {total_p}. Recall values are means over questions, in %.

## A. Merged ranking (runs/{stem.name}.trec, the official merge of all steps)

{table(["k", "passage recall", "entity recall"], rows_a)}

## B. If every Search step showed its top k (union over the steps of a question, same queries)

k = 3 is what the model saw in a run without --skip_seen. Larger k assumes the model would have issued the
same queries, which is not guaranteed.

{table(["top k per step", "distinct passages per question", "passage recall", "entity recall"], rows_b)}

## C. Best rank over all steps of a question

{table(["best rank", "entities", "% entities", "passages", "% passages"], rows_c)}
"""
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    report_path = out_dir / f"ranks_{stem.name}.md"
    report_path.write_text(report, encoding="utf-8")
    ranks_path = stem.parent / f"{stem.name}_gold_ranks.jsonl"
    with open(ranks_path, "w", encoding="utf-8") as f:
        for row in out_rows:
            f.write(json.dumps(row) + "\n")
    print(report)
    print(f"Wrote {report_path} and {ranks_path}")


if __name__ == "__main__":
    main()
