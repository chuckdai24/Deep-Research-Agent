"""
Offline re-ranking simulation: re-score the saved top-1000 ranking of every Search step of a ReAct run with a
cross-encoder, and compare recall before and after, without running the LLM. The agent's queries stay the same
(the real agent might search differently after seeing other passages), so this estimates what re-ranking does to
the passages the agent would see.
离线重排模拟：用交叉编码器给 ReAct 运行里每次 Search 保存下来的前 1000 个结果重新打分，比较重排前后的召回，
不需要运行 LLM。智能体的查询保持不变（真实运行中，看到不同段落后智能体可能搜得不一样），所以这是在估计
重排对智能体能看到的段落有什么影响。

Input: runs/<stem>_steps.jsonl (written by script 05; on the cluster), the qrels and the corpus.
输入：runs/<stem>_steps.jsonl（脚本 05 写出，在集群上）、qrels 和语料。

Usage (cluster, one GPU; see cluster/rerank_sim.sbatch) / 用法（集群，一块 GPU；见 cluster/rerank_sim.sbatch）:
    python scripts/simulate_rerank.py runs/react_qwen7b_fp16_vllm --corpus "$TRQA_CORPUS" \\
        --model cross-encoder/ms-marco-MiniLM-L-6-v2 --depth 1000
    add --limit 100 for a quick run on the first 100 questions / 加 --limit 100 只跑前 100 题，快速测试

Outputs / 输出:
    results/analysis/rerank_<stem>_<model>_d<depth>.md   recall before / after, time per step
                                                          重排前后的召回、每步用时
    runs/<stem>_rerank_<model>_d<depth>.jsonl            the re-ranked top <depth> of every step (ids and scores)
                                                          每步重排后的前 <depth> 个（id 和分数）

Re-ranking only reorders the top <depth> passages of each step; passages below stay in their original order.
重排只调整每步前 <depth> 个段落的顺序；更靠后的段落保持原来的顺序。
"""

import argparse
import json
import re
import time
from collections import defaultdict
from pathlib import Path

import torch
from tqdm import tqdm
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from dra import config
from dra.data import iter_corpus, load_qrels
from dra.evaluation import entity_id

KS = [1, 3, 5, 10, 20]


def load_steps(path, limit=None, questions=None):
    """[(qid, step, query, [passage ids in rank order]), ...] in file order.   按文件顺序。"""
    steps = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            if questions is not None and row["query_id"] not in questions:
                continue
            steps.append((row["query_id"], row["step"], row["search_query"], [pid for pid, _s in row["ranked"]]))
    if limit:
        keep = []
        for qid, *_ in steps:
            if qid not in keep:
                keep.append(qid)
        keep = set(keep[:limit])
        steps = [s for s in steps if s[0] in keep]
    return steps


def load_texts(corpus_path, wanted):
    """{passage id: "title: text"} for the wanted ids, one scan of the corpus.   扫描一遍语料，取需要的段落文字。"""
    texts = {}
    for doc in iter_corpus(corpus_path, desc="read passages"):
        pid = doc["id"]
        if pid in wanted:
            if "title" in doc:
                title, text = doc["title"], doc["contents"]
            else:
                title, _, text = doc["contents"].partition("\n")
            texts[pid] = f"{title}: {text}"
            if len(texts) == len(wanted):
                break
    return texts


class Reranker:
    """A cross-encoder: one relevance score per (query, passage) pair.   交叉编码器：每对（查询，段落）一个分数。"""

    def __init__(self, model_name, max_length, batch_size, device):
        self.tokenizer = AutoTokenizer.from_pretrained(model_name)
        dtype = torch.float16 if device.startswith("cuda") else torch.float32
        self.model = AutoModelForSequenceClassification.from_pretrained(model_name, dtype=dtype).to(device).eval()
        self.max_length = max_length
        self.batch_size = batch_size
        self.device = device

    @torch.no_grad()
    def score(self, query, passages):
        scores = []
        for i in range(0, len(passages), self.batch_size):
            batch = passages[i : i + self.batch_size]
            enc = self.tokenizer(
                [query] * len(batch),
                batch,
                padding=True,
                truncation="only_second",
                max_length=self.max_length,
                return_tensors="pt",
            ).to(self.device)
            logits = self.model(**enc).logits
            # One output (relevance score), or two (not relevant / relevant): use the last one.
            # 一个输出（相关性分数），或两个（不相关 / 相关）：取最后一个。
            scores.extend(logits[:, -1].float().cpu().tolist())
        return scores


def recall_tables(steps, qrels, questions, ranking_of):
    """
    Passage / entity recall of the union of the top k of every step of a question, mean over questions (%).
    每道题各步前 k 个的并集上的段落 / 实体召回，对题目取平均（%）。
    """
    per_q = defaultdict(list)
    for qid, step, _query, ids in steps:
        per_q[qid].append(ranking_of(qid, step, ids))
    rows = {}
    for k in KS:
        p_sum = e_sum = 0.0
        for qid in questions:
            gold = qrels[qid]
            gold_e = {entity_id(p) for p in gold}
            union = {pid for ids in per_q.get(qid, []) for pid in ids[:k]}
            p_sum += len(union & gold) / len(gold)
            e_sum += len({entity_id(p) for p in union} & gold_e) / len(gold_e)
        rows[k] = (100 * p_sum / len(questions), 100 * e_sum / len(questions))
    return rows


def short_name(model_name):
    return re.sub(r"[^A-Za-z0-9]+", "-", model_name.split("/")[-1]).strip("-")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("stem", help="run files without extension, e.g. runs/react_qwen7b_fp16_vllm")
    parser.add_argument("--corpus", required=True, help="corpus .jsonl / 语料")
    parser.add_argument("--qrels", default=str(config.QRELS_PATH), help="qrels of the split (default: test)")
    parser.add_argument("--model", default="cross-encoder/ms-marco-MiniLM-L-6-v2", help="cross-encoder / 交叉编码器")
    parser.add_argument("--depth", type=int, default=1000, help="re-rank the top N of each step (default 1000)")
    parser.add_argument("--max_length", type=int, default=256, help="tokens per (query, passage) pair")
    parser.add_argument("--batch_size", type=int, default=128)
    parser.add_argument("--limit", type=int, help="only the first N questions (quick test) / 只跑前 N 题")
    parser.add_argument("--out_dir", default=str(config.REPO_ROOT / "results" / "analysis"))
    args = parser.parse_args()

    stem = Path(args.stem)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    qrels = load_qrels(args.qrels)
    steps = load_steps(stem.parent / f"{stem.name}_steps.jsonl", limit=args.limit, questions=set(qrels))
    # All questions of the qrels (or the first --limit questions with steps): no Search = recall 0.
    # qrels 里的全部题（或用 --limit 时有 Search 的前 N 题）：没有 Search 的题召回为 0。
    questions = sorted({s[0] for s in steps}) if args.limit else sorted(q for q in qrels if qrels[q])
    print(f"{len(questions)} questions, {len(steps)} Search steps, device {device}, model {args.model}")

    wanted = {pid for *_, ids in steps for pid in ids[: args.depth]}
    texts = load_texts(args.corpus, wanted)
    print(f"{len(texts)} of {len(wanted)} passages found in the corpus")

    reranker = Reranker(args.model, args.max_length, args.batch_size, device)
    reranked, seconds = {}, []
    for qid, step, query, ids in tqdm(steps, desc="re-rank"):
        top = [pid for pid in ids[: args.depth] if pid in texts]
        start = time.perf_counter()
        scores = reranker.score(query, [texts[pid] for pid in top])
        if device == "cuda":
            torch.cuda.synchronize()
        seconds.append(time.perf_counter() - start)
        order = [pid for _s, pid in sorted(zip(scores, top, strict=True), key=lambda x: -x[0])]
        reranked[(qid, step)] = (order, dict(zip(top, scores, strict=True)))

    before = recall_tables(steps, qrels, questions, lambda q, s, ids: ids)

    def after_ranking(qid, step, ids):
        order = reranked[(qid, step)][0]
        moved = set(order)
        return order + [pid for pid in ids if pid not in moved]

    after = recall_tables(steps, qrels, questions, after_ranking)

    rows = [f"| {k} | {before[k][0]:.2f} | {after[k][0]:.2f} | {before[k][1]:.2f} | {after[k][1]:.2f} |" for k in KS]
    mean_s = sum(seconds) / len(seconds)
    report = f"""# Offline re-ranking: {stem.name}, {args.model}, depth {args.depth}

Questions: {len(questions)}{" (first " + str(args.limit) + ")" if args.limit else ""}; Search steps: {len(steps)}.
The agent's queries are unchanged; each step's top {args.depth} passages are re-scored by the cross-encoder.
Recall of the union over the steps of a question of each step's top k (k = 3 is what the agent saw), mean over
questions, in %.

| top k per step | passage recall before | passage recall after | entity recall before | entity recall after |
|---|---|---|---|---|
{chr(10).join(rows)}

Re-ranking time: {mean_s:.2f} s per step ({args.depth} passages, batch {args.batch_size}, max_length \
{args.max_length}, {device}); {sum(seconds) / 60:.1f} min in total.
"""
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tag = f"{stem.name}_{short_name(args.model)}_d{args.depth}" + (f"_limit{args.limit}" if args.limit else "")
    report_path = out_dir / f"rerank_{tag}.md"
    report_path.write_text(report, encoding="utf-8")
    ranks_path = stem.parent / f"{stem.name}_rerank_{tag[len(stem.name) + 1 :]}.jsonl"
    with open(ranks_path, "w", encoding="utf-8") as f:
        for (qid, step), (order, score_of) in reranked.items():
            ranked = [[pid, round(score_of[pid], 4)] for pid in order]
            f.write(json.dumps({"query_id": qid, "step": step, "ranked": ranked}) + "\n")
    print(report)
    print(f"Wrote {report_path} and {ranks_path}")


if __name__ == "__main__":
    main()
