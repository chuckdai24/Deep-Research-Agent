"""
Export the passages needed to inspect ReAct results without the full corpus: every passage shown to the model
in the given results files, plus the relevant passages (qrels) of their questions. The output is a small corpus
file in the same format as the original, so scripts/analysis/show_question.py can read it locally.
导出查看 ReAct 结果所需的段落，这样不需要完整语料：给定结果文件里展示给模型的所有段落，加上这些题目的相关段落
（qrels）。输出是一个小的语料文件，格式与原始语料相同，所以 scripts/analysis/show_question.py 可以在本地读取。

Run on the cluster (the corpus is there), then download the output file to the same path locally:
在集群上运行（语料在集群上），然后把输出文件下载到本地相同的路径：
    source cluster/env.sh
    python scripts/analysis/export_passages.py --corpus "$TRQA_CORPUS" \\
        results/generation/react_qwen7b_fp16_vllm.jsonl results/generation/phase2/test_*.jsonl

Default output: runs/passages_for_results.jsonl (runs/ is not tracked by git). show_question.py uses this file
automatically when it exists.
默认输出：runs/passages_for_results.jsonl（runs/ 不进 git）。这个文件存在时 show_question.py 会自动使用。
"""

import argparse
import json
from pathlib import Path

from dra import config
from dra.data import load_passages

DEFAULT_OUTPUT = config.RUNS_DIR / "passages_for_results.jsonl"


def load_qrels(path):
    qrels = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            parts = line.split()
            if len(parts) >= 4 and int(parts[3]) > 0:
                qrels.setdefault(parts[0], set()).add(parts[2])
    return qrels


def needed_ids(result_files, qrels):
    """Passage ids shown in the results + qrels of their questions.   结果里展示的段落 id + 这些题目的 qrels。"""
    shown, relevant, questions = set(), set(), set()
    for path in result_files:
        with open(path, encoding="utf-8") as f:
            for line in f:
                record = json.loads(line)
                questions.add(record["query_id"])
                for step in record["reasoning_path"]:
                    shown.update(step.get("doc_ids") or [])
    for qid in questions:
        relevant.update(qrels.get(qid, ()))
    return shown, relevant, questions


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("results", nargs="+", help="ReAct results .jsonl files / ReAct 结果文件")
    parser.add_argument("--corpus", required=True, help="full corpus .jsonl / 完整语料")
    parser.add_argument(
        "--qrels",
        nargs="+",
        default=[str(config.QRELS_PATH), str(config.DEV_QRELS_PATH)],
        help="qrels files (default: test + dev400) / qrels 文件（默认：测试集 + dev400）",
    )
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT), help=f"output file (default {DEFAULT_OUTPUT})")
    args = parser.parse_args()

    qrels = {}
    for path in args.qrels:
        for qid, ids in load_qrels(path).items():
            qrels.setdefault(qid, set()).update(ids)

    shown, relevant, questions = needed_ids(args.results, qrels)
    wanted = shown | relevant
    print(
        f"{len(args.results)} result files, {len(questions)} questions: {len(shown)} shown passages, "
        f"{len(relevant)} relevant passages, {len(wanted)} in total"
    )

    passages = load_passages(args.corpus, wanted_ids=wanted)
    missing = wanted - passages.keys()

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with open(output, "w", encoding="utf-8") as f:
        for pid in sorted(passages):
            f.write(json.dumps(passages[pid], ensure_ascii=False) + "\n")
    size_mb = output.stat().st_size / 1e6
    print(f"Wrote {len(passages)} passages to {output} ({size_mb:.1f} MB); not found in the corpus: {len(missing)}")


if __name__ == "__main__":
    main()
