"""
Offline fusion simulation: for every Search step of a ReAct run, search the same query with BM25 as well, fuse
the BM25 and Contriever rankings with Reciprocal Rank Fusion (RRF), and compare recall, without running the LLM.
The agent's queries stay the same (the real agent might search differently after seeing other passages), so this
estimates what fusion does to the passages the agent would see. Same set-up and recall definition as
scripts/analysis/simulate_rerank.py, so the numbers can be compared directly.
离线融合模拟：对 ReAct 运行里的每次 Search，用同一个查询再做一次 BM25 检索，用倒数排名融合（RRF）把 BM25 和
Contriever 的排序合并，比较召回，不需要运行 LLM。智能体的查询保持不变（真实运行中，看到不同段落后智能体可能
搜得不一样），所以这是在估计融合对智能体能看到的段落有什么影响。设置和召回定义与 scripts/analysis/simulate_rerank.py
相同，数字可以直接对比。

Rankings compared per step / 每步比较的排序:
    contriever          the saved top 1000 of the run / 运行里保存的前 1000
    bm25                BM25 (k1 0.9, b 0.4, as the official BM25Retriever), top 1000
    rrf                 RRF of the two, score = sum 1 / (rrf_k + rank), rrf_k = 60 (Cormack et al., SIGIR 2009)
    contriever+rerank   with --rerank: the cross-encoder re-ranks the top <depth> of contriever
    rrf+rerank          with --rerank: the cross-encoder re-ranks the top <depth> of rrf

BM25 runs in Java (Anserini fat jar, Lucene 10.4.0, the version the official BM25 index was built with), called
from this script; its run is kept and reused when the script is run again.
BM25 用 Java 运行（Anserini fat jar，Lucene 10.4.0，与官方 BM25 索引建索引时的版本相同），由本脚本调用；
它的结果文件会保留，再次运行时直接复用。

Inputs: runs/<stem>_steps.jsonl (script 05), the qrels, the official BM25 index, and for --rerank the corpus.
输入：runs/<stem>_steps.jsonl（脚本 05 写出）、qrels、官方 BM25 索引；--rerank 时还需要语料。

Usage (cluster; see cluster/fusion_sim.sbatch) / 用法（集群；见 cluster/fusion_sim.sbatch）:
    python scripts/analysis/simulate_fusion.py runs/react_qwen7b_fp16_vllm --limit 400 \\
        --anserini_jar "$ANSERINI_JAR" --bm25_index "$BM25_INDEX" --rerank --corpus "$TRQA_CORPUS"

Outputs / 输出:
    results/analysis/fusion_<stem>[_limitN].md   recall tables and the overlap of BM25 and Contriever
                                                 召回表，以及 BM25 和 Contriever 找到的相关段落的重叠
    runs/<stem>_bm25[_limitN]_topics.tsv         BM25 queries, one per step / BM25 查询，每步一行
    runs/<stem>_bm25[_limitN].trec               BM25 top 1000 per step (topic id "<qid>@@<step>")
                                                 每步 BM25 前 1000（topic id 为 "<qid>@@<step>"）
"""

import argparse
import os
import subprocess
import time
from collections import defaultdict
from pathlib import Path

from simulate_rerank import load_steps, load_texts, recall_tables, short_name

from dra import config
from dra.data import load_qrels, read_trec_run
from dra.evaluation import entity_id

KS = [1, 3, 5, 10, 20, 100, 1000]
OVERLAP_KS = [3, 1000]
SEP = "@@"  # topic id = <qid>@@<step>; neither part contains it / 两部分都不含这个串


def clean_query(query):
    """One line, single spaces: the topic file is tab-separated.   变成一行、单个空格：topic 文件用制表符分隔。"""
    return " ".join((query or "").split())


def write_topics(steps, path):
    """
    One "<qid>@@<step>\\t<query>" line per step; empty queries are left out (Anserini cannot read them) and get
    an empty BM25 ranking. Returns the number left out.
    每步一行 "<qid>@@<step>\\t<查询>"；空查询不写（Anserini 读不了），其 BM25 排序为空。返回不写的个数。
    """
    empty = 0
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for qid, step, query, _ids in steps:
            text = clean_query(query)
            if not text:
                empty += 1
                continue
            f.write(f"{qid}{SEP}{step}\t{text}\n")
    return empty


def run_bm25(jar, index, topics, output, hits, threads, heap):
    cmd = [
        "java",
        f"-Xmx{heap}",
        "-cp",
        str(jar),
        "io.anserini.search.SearchCollection",
        "-index",
        str(index),
        "-topics",
        str(topics),
        "-topicReader",
        "TsvString",
        "-output",
        str(output),
        "-bm25",
        "-bm25.k1",
        "0.9",
        "-bm25.b",
        "0.4",
        "-hits",
        str(hits),
        "-threads",
        str(threads),
    ]
    print("Running BM25: " + " ".join(cmd), flush=True)
    start = time.perf_counter()
    subprocess.run(cmd, check=True)
    return time.perf_counter() - start


def read_bm25(path):
    """{(qid, step as str): [passage ids in rank order]}"""
    out = {}
    for topic, ids in read_trec_run(path).items():
        qid, step = topic.rsplit(SEP, 1)
        out[(qid, step)] = ids
    return out


def rrf(rankings, rrf_k, depth):
    """Reciprocal Rank Fusion of the top <depth> of each ranking; ties broken by passage id (deterministic).
    各排序前 <depth> 个的倒数排名融合；分数相同时按段落 id 排（结果确定）。"""
    score = defaultdict(float)
    for ids in rankings:
        for rank, pid in enumerate(ids[:depth], start=1):
            score[pid] += 1.0 / (rrf_k + rank)
    return sorted(score, key=lambda pid: (-score[pid], pid))


def overlap_table(steps, qrels, questions, bm25_of, k):
    """
    Relevant passages / entities of the evaluated questions, split by which retriever has them in the top k of
    any step of their question (counts summed over questions).
    被评估题目的相关段落 / 实体，按哪个检索器在该题某一步的前 k 里找到了它来分类（对题目求和）。
    """
    union_c, union_b = defaultdict(set), defaultdict(set)
    for qid, step, _query, ids in steps:
        union_c[qid].update(ids[:k])
        union_b[qid].update(bm25_of(qid, step)[:k])
    counts = {"passage": defaultdict(int), "entity": defaultdict(int)}
    for qid in questions:
        gold = qrels[qid]
        c, b = union_c.get(qid, set()), union_b.get(qid, set())
        for level, items, in_c, in_b in (
            ("passage", gold, c, b),
            ("entity", {entity_id(p) for p in gold}, {entity_id(p) for p in c}, {entity_id(p) for p in b}),
        ):
            for item in items:
                if item in in_c and item in in_b:
                    key = "both"
                elif item in in_c:
                    key = "contriever only"
                elif item in in_b:
                    key = "bm25 only"
                else:
                    key = "neither"
                counts[level][key] += 1
    lines = []
    for key in ["both", "contriever only", "bm25 only", "neither"]:
        cells = []
        for level in ("passage", "entity"):
            total = sum(counts[level].values())
            cells.append(f"{counts[level][key]} ({100 * counts[level][key] / max(total, 1):.1f}%)")
        lines.append(f"| {key} | {cells[0]} | {cells[1]} |")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("stem", help="run files without extension, e.g. runs/react_qwen7b_fp16_vllm")
    parser.add_argument("--qrels", default=str(config.QRELS_PATH), help="qrels of the split (default: test)")
    parser.add_argument("--limit", type=int, help="only the first N questions / 只用前 N 题")
    parser.add_argument("--anserini_jar", help="Anserini 2.0.0 fat jar (needed unless the BM25 run exists)")
    parser.add_argument("--bm25_index", help="official BM25 index folder (bm25_partial) / 官方 BM25 索引文件夹")
    parser.add_argument("--threads", type=int, default=int(os.environ.get("SLURM_CPUS_PER_TASK", "4")))
    parser.add_argument("--java_heap", default="8g", help="JVM heap for BM25 (default 8g)")
    parser.add_argument("--depth", type=int, default=1000, help="top N of each ranking to fuse / re-rank")
    parser.add_argument("--rrf_k", type=int, default=60, help="RRF constant (default 60, as Cormack et al.)")
    parser.add_argument("--rerank", action="store_true", help="also re-rank with the cross-encoder (GPU)")
    parser.add_argument("--corpus", help="corpus .jsonl, needed for --rerank / 语料，--rerank 时需要")
    parser.add_argument("--model", default=config.RERANKER_MODEL, help="cross-encoder for --rerank")
    parser.add_argument("--max_length", type=int, default=config.RERANK_MAX_LENGTH)
    parser.add_argument("--batch_size", type=int, default=config.RERANK_BATCH_SIZE)
    parser.add_argument("--out_dir", default=str(config.REPO_ROOT / "results" / "analysis"))
    args = parser.parse_args()
    if args.rerank and not args.corpus:
        parser.error("--rerank needs --corpus")

    stem = Path(args.stem)
    suffix = f"_limit{args.limit}" if args.limit else ""
    qrels = load_qrels(args.qrels)
    steps = load_steps(stem.parent / f"{stem.name}_steps.jsonl", limit=args.limit, questions=set(qrels))
    # Same question set as simulate_rerank.py: no Search = recall 0.   与 simulate_rerank.py 相同的题目集合。
    questions = sorted({s[0] for s in steps}) if args.limit else sorted(q for q in qrels if qrels[q])
    print(f"{len(questions)} questions, {len(steps)} Search steps", flush=True)

    # --- BM25 (reused if the run file exists) / BM25（结果文件已存在则复用）
    topics_path = stem.parent / f"{stem.name}_bm25{suffix}_topics.tsv"
    bm25_path = stem.parent / f"{stem.name}_bm25{suffix}.trec"
    empty = write_topics(steps, topics_path)
    bm25_seconds = None
    if bm25_path.exists():
        print(f"Reusing {bm25_path}")
    else:
        if not (args.anserini_jar and args.bm25_index):
            parser.error(f"{bm25_path} does not exist: give --anserini_jar and --bm25_index")
        tmp = bm25_path.with_suffix(".trec.tmp")
        bm25_seconds = run_bm25(
            args.anserini_jar, args.bm25_index, topics_path, tmp, args.depth, args.threads, args.java_heap
        )
        tmp.replace(bm25_path)
    bm25 = read_bm25(bm25_path)

    def bm25_of(qid, step):
        return bm25.get((qid, str(step)), [])

    missing = sum(1 for qid, step, *_ in steps if not bm25_of(qid, step))
    shared = sum(1 for qid, step, _q, ids in steps if set(ids) & set(bm25_of(qid, step)))
    print(f"BM25: {len(steps) - missing} steps with results, {missing} without ({empty} empty queries)")
    # Sanity check that both use the same passage ids / 检查两者的段落 id 是否一致
    print(f"Steps where BM25 and Contriever share at least one passage in the top {args.depth}: {shared}")

    fused = {(qid, step): rrf([ids, bm25_of(qid, step)], args.rrf_k, args.depth) for qid, step, _q, ids in steps}

    tables = {
        "contriever": recall_tables(steps, qrels, questions, lambda q, s, ids: ids, KS),
        "bm25": recall_tables(steps, qrels, questions, lambda q, s, ids: bm25_of(q, s), KS),
        "rrf": recall_tables(steps, qrels, questions, lambda q, s, ids: fused[(q, s)], KS),
    }

    rerank_note = ""
    if args.rerank:
        import torch
        from tqdm import tqdm

        from dra.retrieval.reranker import Reranker

        device = "cuda" if torch.cuda.is_available() else "cpu"
        wanted = {pid for qid, step, _q, ids in steps for pid in ids[: args.depth] + fused[(qid, step)][: args.depth]}
        texts = load_texts(args.corpus, wanted)
        print(f"{len(texts)} of {len(wanted)} passages found in the corpus", flush=True)
        reranker = Reranker(args.model, args.max_length, args.batch_size, device)

        def rerank(query, ids):
            top = [pid for pid in ids[: args.depth] if pid in texts]
            scores = reranker.score(query, [texts[pid] for pid in top])
            order = [pid for _s, pid in sorted(zip(scores, top, strict=True), key=lambda x: -x[0])]
            moved = set(order)
            return order + [pid for pid in ids if pid not in moved]

        start = time.perf_counter()
        re_c, re_f = {}, {}
        for qid, step, query, ids in tqdm(steps, desc="re-rank"):
            re_c[(qid, step)] = rerank(query, ids)
            re_f[(qid, step)] = rerank(query, fused[(qid, step)])
        minutes = (time.perf_counter() - start) / 60
        tables["contriever+rerank"] = recall_tables(steps, qrels, questions, lambda q, s, ids: re_c[(q, s)], KS)
        tables["rrf+rerank"] = recall_tables(steps, qrels, questions, lambda q, s, ids: re_f[(q, s)], KS)
        rerank_note = (
            f"Re-ranking: {args.model}, top {args.depth} of each ranking, max_length {args.max_length}, "
            f"{device}; {minutes:.1f} min for both re-ranked rankings.\n"
        )

    names = list(tables)
    header = "| top k per step | " + " | ".join(names) + " |\n|---|" + "---|" * len(names)
    passage_rows = [f"| {k} | " + " | ".join(f"{tables[n][k][0]:.2f}" for n in names) + " |" for k in KS]
    entity_rows = [f"| {k} | " + " | ".join(f"{tables[n][k][1]:.2f}" for n in names) + " |" for k in KS]
    overlap = "\n\n".join(
        f"Top {k} of any step of the question:\n\n| found by | passages | entities |\n|---|---|---|\n"
        + overlap_table(steps, qrels, questions, bm25_of, k)
        for k in OVERLAP_KS
    )
    bm25_time = f"{bm25_seconds / 60:.1f} min" if bm25_seconds is not None else "reused"
    report = f"""# Offline fusion: {stem.name}, BM25 + Contriever (RRF k = {args.rrf_k})

Questions: {len(questions)}{" (first " + str(args.limit) + ")" if args.limit else ""}; Search steps: {len(steps)} \
({missing} without BM25 results, {empty} of them with an empty query).
The agent's queries are unchanged. BM25: official index, k1 0.9, b 0.4, top {args.depth} ({bm25_time}).
RRF fuses the top {args.depth} of Contriever and BM25. Recall of the union over the steps of a question of each
step's top k (k = 3 is what the agent saw), mean over questions, in %.
{rerank_note}
## Passage recall

{header}
{chr(10).join(passage_rows)}

## Entity recall

{header}
{chr(10).join(entity_rows)}

## Relevant items found by each retriever (counts over the questions)

{overlap}
"""
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tag = f"{stem.name}{suffix}" + (f"_{short_name(args.model)}" if args.rerank else "")
    report_path = out_dir / f"fusion_{tag}.md"
    report_path.write_text(report, encoding="utf-8")
    print(report)
    print(f"Wrote {report_path}")


if __name__ == "__main__":
    main()
