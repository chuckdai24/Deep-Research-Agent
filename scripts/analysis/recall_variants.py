"""
Recall@k of one retrieval run under three definitions, to check which one the TRQA paper (Table 4) reports.
Only reads the run file and the qrels; prints a Markdown table.
在三种定义下计算同一个检索结果的 Recall@k，用来核对 TRQA 论文（Table 4）报告的是哪一种。只读 run 文件和
qrels，打印一张 Markdown 表。

Definitions (per question, averaged over the questions that have qrels) / 定义（每题算，再对有 qrels 的题取平均）:
    entity (official)   gold entities = entities of the qrels passages; an entity is covered if ANY of its
                        passages is in the top k (official entity_recall_at_k, dra.evaluation.entity_recall_at_k)
                        gold 实体 = qrels 段落所属的实体；top k 里有该实体的任意一个段落就算覆盖（官方定义）
    entity (strict)     an entity is covered only if one of its qrels passages (a passage that contains the
                        required information) is in the top k
                        只有 top k 里出现该实体在 qrels 里的段落（含所需信息的段落），才算覆盖
    passage             qrels passages in the top k / qrels passages
                        top k 里的 qrels 段落数 / qrels 段落数

Usage (cluster, where the run file is) / 用法（在有 run 文件的集群上）:
    python scripts/analysis/recall_variants.py \\
        --run runs/contriever_wiki2_test_official.trec \\
        --qrels external/total-recall-qa/dataset/TRQA/wiki2/test/trec_qrels_wiki2_test.txt
"""

import argparse
from pathlib import Path

from dra.data import load_qrels, read_trec_run
from dra.evaluation import entity_id

KS = [3, 10, 100, 1000]
# TRQA paper, Table 4, Contriever, TRQA-Wiki2 (full corpus) / TRQA 论文 Table 4，Contriever，Wiki2（完整语料）
PAPER = {3: 0.80, 10: 2.32, 100: 8.65, 1000: 26.82}


def recalls(retrieved, gold, k):
    top = retrieved[:k]
    gold_entities = {entity_id(p) for p in gold}
    loose = len(gold_entities & {entity_id(p) for p in top}) / len(gold_entities)
    strict = len({entity_id(p) for p in set(top) & gold}) / len(gold_entities)
    passage = len(set(top) & gold) / len(gold)
    return loose, strict, passage


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run", type=Path, required=True, help="TREC run file / TREC run 文件")
    parser.add_argument("--qrels", type=Path, required=True, help="TREC qrels / TREC qrels")
    args = parser.parse_args()

    run = read_trec_run(args.run)
    qrels = load_qrels(args.qrels)
    qids = [q for q in qrels if qrels[q]]
    sums = {k: [0.0, 0.0, 0.0] for k in KS}
    for q in qids:
        for k in KS:
            for i, v in enumerate(recalls(run.get(q, []), qrels[q], k)):
                sums[k][i] += v

    n = len(qids)
    print(f"{n} questions with qrels, {sum(q in run for q in qids)} in the run\n")
    print("| | " + " | ".join(f"R@{k}" for k in KS) + " |")
    print("|---|" + "---:|" * len(KS))
    print("| TRQA paper, Table 4 (full corpus) | " + " | ".join(f"{PAPER[k]:.2f}" for k in KS) + " |")
    for i, name in enumerate(["entity (official, any passage)", "entity (strict, qrels passage)", "passage"]):
        print(f"| {name} | " + " | ".join(f"{100 * sums[k][i] / n:.2f}" for k in KS) + " |")


if __name__ == "__main__":
    main()
