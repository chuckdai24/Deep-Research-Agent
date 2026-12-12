"""
Print the per-configuration analysis tables of the results log (docs/results_log.md, sections 4.2-4.5b) as
Markdown, for any number of ReAct results files of the same question set. Numbers only, no conclusions.
把结果汇总文档（docs/results_log.md 第 4.2-4.5b 节）里按配置的分析表格打印成 Markdown；可以同时给任意多个
同一题集的 ReAct 结果文件。只有数字，不含结论。

Tables / 表格:
    A  behaviour (from <file>_summary.json, written by 05)       行为（来自 05 写的 <文件>_summary.json）
    B  merged-ranking entity recall (summary)                       合并列表的 entity recall（summary）
    C  what the model was shown: passage ids of every Search observation (reasoning_path entries with
       action_type "search"), compared with the qrels
       模型实际看到的内容：每次 Search 的 observation 里的段落 id（reasoning_path 里 action_type 为 "search"
       的条目），与 qrels 对比
    D  final answer types (keyword rules, see answer_type) and abstain+broken share by final prompt length
       最终答案类型（关键词规则，见 answer_type），以及按最后一次 prompt 长度分组的弃答+格式坏比例
    E  accuracy among each configuration's own numeric answers   各配置自己的数字答案中的准确率
    F  questions where the reference and the configuration both gave a numeric answer (correct questions,
       reference / configuration)
       参照和该配置都给出数字答案的题（答对的题数，参照 / 该配置）

The first run named is the reference for table F. Files without a summary (or without some fields) get "–".
第一个给出的运行是表 F 的参照。没有 summary（或缺某些字段）的地方写 "–"。

Usage / 用法:
    python scripts/analysis/analysis_tables.py --qrels dev/trec_qrels_wiki2_dev400.txt \\
        baseline=results/generation/phase2_r2_autodl/dev_baseline.jsonl \\
        rerank=results/generation/phase2_r2_autodl/dev_rerank.jsonl
"""

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from dra.evaluation import entity_id

# Keyword rules for table D (rough; e.g. "0" counts as numeric).   表 D 的关键词规则（粗略，例如 "0" 算数字）。
# broken: ReAct syntax copied into the answer ("Action 2:", "Search[...]"); case-sensitive, so that words such as
# "action film" in an answer do not count.
# broken：答案里混进了 ReAct 的格式（"Action 2:"、"Search[...]"）；区分大小写，答案里的 "action film" 之类不算。
BROKEN = re.compile(r"\b(?:Thought|Action|Observation)\s*\d*\s*:|\b(?:Search|Lookup|Finish)\[")
# abstain: the answer says that it cannot be determined.   abstain：答案说无法确定。
ABSTAIN = re.compile(
    r"insufficient|not enough|incomplete|cannot|can't|could not|couldn't|unable|unknown|unclear"
    r"|not (?:provided|available|specified|mentioned|found|possible|clear|determin)"
    r"|no (?:specific )?(?:information|data)|it seems|impossible to|n/a",
    re.IGNORECASE,
)
PROMPT_BINS = [(0, 3000), (3000, 5000), (5000, 8000), (8000, None)]
SM_SHOWN = ["10", "50", "90"]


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


def answer_type(prediction):
    """numeric / abstain / broken / other / none (no answer).   数字 / 弃答 / 格式坏 / 其他 / 无答案。"""
    if prediction is None or not str(prediction).strip():
        return "none"
    text = str(prediction)
    if BROKEN.search(text):
        return "broken"
    if ABSTAIN.search(text):
        return "abstain"
    if re.search(r"\d", text):
        return "numeric"
    return "other"


def soft(record, pct):
    """The soft match at one tolerance (JSON keys such as "90.0").   某个容差的 soft match（JSON 里的键如 "90.0"）。"""
    matches = record.get("soft_matches") or {}
    return any(bool(v) for k, v in matches.items() if float(k) == float(pct))


def shown_ids(record):
    """Distinct passage ids shown at Search steps.   Search 步骤展示过的不同段落 id。"""
    return {
        d
        for step in record.get("reasoning_path", [])
        if step.get("action_type") == "search"
        for d in (step.get("doc_ids") or [])
    }


def final_prompt_tokens(record):
    per_call = record.get("prompt_tokens_per_call")
    return per_call[-1] if per_call else record.get("prompt_tokens", 0)


def fmt(value, digits=2):
    if value is None:
        return "–"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def table(header, rows):
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(fmt(v) for v in row) + " |" for row in rows]
    return "\n".join(lines)


def main():
    args = parse_args()
    gold = load_qrels(args.qrels)
    runs = {}
    for spec in args.runs:
        name, path = spec.split("=", 1)
        path = Path(path)
        records = [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]
        summary_path = path.with_name(path.stem + "_summary.json")
        summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.exists() else {}
        runs[name] = (records, summary)

    # A. Behaviour.   行为。
    rows = []
    for name, (recs, s) in runs.items():
        reasons = s.get("finish_reasons")
        rows.append(
            [
                name,
                len(recs),
                s.get("mean_num_searches"),
                s.get("mean_llm_calls"),
                s.get("forced_finish"),
                ", ".join(f"{k} {v}" for k, v in reasons.items()) if reasons else None,
                s.get("searches_without_new_entity"),
                s.get("max_prompt_tokens_seen"),
                s.get("mean_search_seconds"),
                s.get("mean_llm_seconds"),
                s.get("seconds_per_question"),
            ]
        )
    print("### A. Behaviour (summary)\n")
    header = ["Config", "n", "searches", "LLM calls", "forced", "finish reasons", "searches w/o new entity %"]
    header += ["max prompt tokens", "search s", "LLM s", "s/q"]
    print(table(header, rows))

    # B. Merged-ranking entity recall.   合并列表的 entity recall。
    keys = ["entity_recall@3", "entity_recall@10", "entity_recall@100", "entity_recall@1000", "entity_recall"]
    print("\n### B. Entity recall %, merged ranking (summary)\n")
    print(
        table(
            ["Config", "R@3", "R@10", "R@100", "R@1000", "all"],
            [[n] + [s.get(k) for k in keys] for n, (_, s) in runs.items()],
        )
    )

    # C. What the model was shown.   模型实际看到的内容。
    rows = []
    for name, (recs, _) in runs.items():
        n = len(recs)
        n_shown = n_rel_pass = n_rel_ent = 0
        passage_recall = entity_recall = 0.0
        for r in recs:
            g = gold.get(r["query_id"], set())
            shown = shown_ids(r)
            relevant = shown & g
            gold_entities = {entity_id(p) for p in g}
            relevant_entities = {entity_id(p) for p in shown} & gold_entities
            n_shown += len(shown)
            n_rel_pass += len(relevant)
            n_rel_ent += len(relevant_entities)
            if g:
                passage_recall += len(relevant) / len(g)
                entity_recall += len(relevant_entities) / len(gold_entities)
        rows.append(
            [
                name,
                n_shown / n,
                100 * passage_recall / n,
                100 * entity_recall / n,
                n_rel_ent / n,
                100 * n_rel_pass / max(n_shown, 1),
            ]
        )
    print("\n### C. What the model was shown (distinct passage ids of all Search observations)\n")
    header = ["Config", "shown passages/q", "passage recall %", "entity recall %", "relevant entities/q"]
    header += ["precision % (relevant / shown passages)"]
    print(table(header, rows))

    # D. Answer types.   答案类型。
    rows = []
    for name, (recs, _) in runs.items():
        types = Counter(answer_type(r.get("prediction")) for r in recs)
        bins = []
        for lo, hi in PROMPT_BINS:
            in_bin = [r for r in recs if final_prompt_tokens(r) >= lo and (hi is None or final_prompt_tokens(r) < hi)]
            bad = sum(answer_type(r.get("prediction")) in ("abstain", "broken") for r in in_bin)
            bins.append(f"{100 * bad / len(in_bin):.1f} (n={len(in_bin)})" if in_bin else "– (n=0)")
        rows.append(
            [name, types["numeric"], types["abstain"], types["broken"], types["other"], types["none"], " / ".join(bins)]
        )
    print("\n### D. Final answer types (keyword rules)\n")
    header = ["Config", "numeric", "abstain", "broken", "other", "no answer"]
    header += ["abstain+broken % by final prompt tokens: 0-3000 / 3000-5000 / 5000-8000 / 8000+"]
    print(table(header, rows))

    # E. Accuracy among each configuration's own numeric answers.   各配置自己的数字答案中的准确率。
    rows = []
    for name, (recs, _) in runs.items():
        numeric = [r for r in recs if answer_type(r.get("prediction")) == "numeric"]
        k = max(len(numeric), 1)
        sm90_all = sum(soft(r, "90") for r in recs)
        sm90_num = sum(soft(r, "90") for r in numeric)
        rows.append(
            [name, len(numeric), 100 * sum(bool(r.get("exact_match")) for r in numeric) / k]
            + [100 * sum(soft(r, p) for r in numeric) / k for p in SM_SHOWN]
            + [f"{sm90_num} / {sm90_all}"]
        )
    print("\n### E. Accuracy among each configuration's own numeric answers (% of those answers)\n")
    header = ["Config", "numeric", "EM %", "SM10 %", "SM50 %", "SM90 %", "SM90 correct: numeric / all"]
    print(table(header, rows))

    # F. Both numeric (reference = first run).   两者都给出数字（参照 = 第一个运行）。
    ref_name, (ref_recs, _) = next(iter(runs.items()))
    ref = {r["query_id"]: r for r in ref_recs}
    rows = []
    for name, (recs, _) in list(runs.items())[1:]:
        both = [
            (ref[r["query_id"]], r)
            for r in recs
            if r["query_id"] in ref
            and answer_type(r.get("prediction")) == "numeric"
            and answer_type(ref[r["query_id"]].get("prediction")) == "numeric"
        ]
        em = f"{sum(bool(a.get('exact_match')) for a, _ in both)} / {sum(bool(b.get('exact_match')) for _, b in both)}"
        sms = [f"{sum(soft(a, p) for a, _ in both)} / {sum(soft(b, p) for _, b in both)}" for p in ("50", "90")]
        rows.append([name, len(both), em] + sms)
    print(f"\n### F. Questions where {ref_name} and the configuration both gave a numeric answer")
    print(f"(correct questions, {ref_name} / configuration)\n")
    print(table(["Config", "both numeric", "EM", "SM50", "SM90"], rows))


if __name__ == "__main__":
    main()
