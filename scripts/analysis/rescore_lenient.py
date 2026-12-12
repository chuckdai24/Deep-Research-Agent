"""
Lenient scores for an existing single-retrieval results file, without running the LLM again.
不重新运行 LLM，给已有的单次检索结果文件计算宽松分数。

Single-retrieval runs written before the lenient answer was added (e.g. Phase 1) have only the official scores.
This script reads their raw outputs, extracts the lenient answer (llm.parse_answer_lenient, the same function
script 05 now uses) and scores it with the official scorer. The results file is not changed; the output is
<results>_lenient_summary.json, with the official and the lenient scores side by side, so a single-retrieval
baseline can be compared with oracle_single under the same rule.
宽松答案加入之前写的单次检索运行（例如 Phase 1）只有官方分数。本脚本读取它们的原始输出，取出宽松答案
（llm.parse_answer_lenient，与脚本 05 现在用的是同一个函数），用官方判分函数打分。结果文件本身不改；输出为
<结果>_lenient_summary.json，官方分数和宽松分数并排，这样单次检索基线和 oracle_single 可以按同一规则比较。

ReAct runs need no lenient score: their answer is the text inside Finish[...], with no <answer> tag.
ReAct 的运行不需要宽松分数：它们的答案是 Finish[...] 里的文字，没有 <answer> 标签。

Usage / 用法：
    python scripts/analysis/rescore_lenient.py results/generation/single_retrieval_qwen7b_fp16_vllm.jsonl
"""

import argparse
import json
from pathlib import Path

from dra import config
from dra.evaluation import load_official_answer_metric, score_answer, summarize_answer_scores
from dra.llm import parse_answer_lenient


def rescore(records, soft_exact_match, tolerances):
    """
    Official and lenient summaries of the records (each needs "raw_output", "gold", "exact_match", "soft_matches").
    记录的官方汇总和宽松汇总（每条需要 "raw_output"、"gold"、"exact_match"、"soft_matches"）。
    """
    official, lenient, no_answer = [], [], 0
    for r in records:
        official.append(
            {"exact_match": r["exact_match"], "soft_matches": {float(k): v for k, v in r["soft_matches"].items()}}
        )
        pred = parse_answer_lenient(r["raw_output"])
        no_answer += pred is None
        lenient.append(score_answer(soft_exact_match, pred, r["gold"], tolerances, decimals=config.ANSWER_DECIMALS))
    out = {
        "official": summarize_answer_scores(official, tolerances),
        "lenient": summarize_answer_scores(lenient, tolerances),
    }
    out["official"]["no_answer"] = sum(r["prediction"] is None for r in records)
    out["lenient"]["no_answer"] = no_answer
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("results", type=Path, help="single-retrieval results .jsonl / 单次检索结果 .jsonl")
    args = parser.parse_args()

    records = [json.loads(line) for line in args.results.open(encoding="utf-8") if line.strip()]
    if not records or "raw_output" not in records[0]:
        raise SystemExit(f"{args.results}: not a single-retrieval results file (no raw_output)")
    summary = rescore(records, load_official_answer_metric(config.OFFICIAL_GEN_METRICS), config.SOFT_MATCH_TOLERANCES)
    summary["results_file"] = str(args.results)
    summary["rule"] = "llm.parse_answer_lenient"

    out_path = args.results.with_name(args.results.stem + "_lenient_summary.json")
    out_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    for name in ("official", "lenient"):
        s = summary[name]
        print(
            f"{name:8s} EM {s['exact_match']:.2f}  SM20 {s['soft_match'][20.0]:.2f}  "
            f"SM90 {s['soft_match'][90.0]:.2f}  no answer {s['no_answer']}"
        )
    print(f"written: {out_path}")


if __name__ == "__main__":
    main()
