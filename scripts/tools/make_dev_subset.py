"""
Phase 2 dev subset: 400 random questions of the wiki2 validation set, with their qrels.
Phase 2 的 dev 子集：从 wiki2 验证集里随机抽 400 题，连同它们的 qrels。

Drawn once with a fixed seed (config.DEV_SEED) and committed in dev/, so every dev run uses the same questions
and the test set is not touched while trying settings. Running it again gives the same files.
用固定种子（config.DEV_SEED）抽一次，提交在 dev/ 里，所以每次 dev 运行用的都是同样的题，调设置时不碰测试集。
再运行一次得到的文件完全相同。

Questions that are never drawn / 不会被抽到的题：
    - ids that occur more than once in the validation file (14 ids, each used by two different questions): their
      qrels lines mix both questions, and script 05 identifies finished questions by id;
      在验证集文件里出现不止一次的 id（14 个，每个对应两道不同的题）：它们的 qrels 混着两道题的段落，
      而且脚本 05 按 id 判断哪些题已经做完；
    - questions whose text is also in the test set (1 question). Ids shared with the test set are not a problem
      in themselves: 117 validation ids are also test ids, but for different questions.
      题目文字也出现在测试集里的题（1 道）。与测试集相同的 id 本身不是问题：117 个验证集 id 也是测试集 id，
      但对应的是不同的题。

Outputs / 输出：
    dev/queries_wiki2_dev400.jsonl     the 400 questions, in validation-file order / 400 道题，保持验证集文件里的顺序
    dev/trec_qrels_wiki2_dev400.txt    their qrels lines, unchanged / 它们的 qrels 行，原样保留

Usage / 用法：
    python scripts/tools/make_dev_subset.py
    python scripts/05_generate_answers.py --method react \\
        --queries dev/queries_wiki2_dev400.jsonl --qrels dev/trec_qrels_wiki2_dev400.txt ...
"""

import argparse
import json
import random
from collections import Counter
from pathlib import Path

from dra import config


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--queries", type=Path, default=config.VAL_QUERIES_PATH, help="validation questions")
    parser.add_argument("--qrels", type=Path, default=config.VAL_QRELS_PATH, help="validation qrels")
    parser.add_argument(
        "--test_queries",
        type=Path,
        default=config.QUERIES_PATH,
        help="test questions, to leave out / 要排除的测试集题目",
    )
    parser.add_argument("--size", type=int, default=config.DEV_SIZE, help="questions to draw / 抽多少题")
    parser.add_argument("--seed", type=int, default=config.DEV_SEED, help="random seed / 随机种子")
    parser.add_argument("--out_queries", type=Path, default=config.DEV_QUERIES_PATH)
    parser.add_argument("--out_qrels", type=Path, default=config.DEV_QRELS_PATH)
    return parser.parse_args()


def make_dev_subset(query_lines, qrels_lines, size, seed, test_questions=()):
    """
    query_lines: lines of the queries jsonl; qrels_lines: lines of the TREC qrels file;
    test_questions: question texts of the test set (left out).
    Returns (chosen query lines in file order, their qrels lines in file order). Lines are kept unchanged.
    query_lines：queries jsonl 的各行；qrels_lines：TREC qrels 文件的各行；test_questions：测试集的题目文字（排除）。
    返回（选中的题目行，按文件顺序；它们的 qrels 行，按文件顺序）。各行原样保留。
    """
    records = [json.loads(line) for line in query_lines if line.strip()]
    lines = [line for line in query_lines if line.strip()]
    id_counts = Counter(r["id"] for r in records)
    test_questions = set(test_questions)
    # Candidates in file order, so the draw only depends on the files and the seed.   候选按文件顺序。
    candidates = [r["id"] for r in records if id_counts[r["id"]] == 1 and r["question"] not in test_questions]
    chosen = set(random.Random(seed).sample(candidates, size))
    queries = [line for line, r in zip(lines, records, strict=True) if r["id"] in chosen]
    qrels = [line for line in qrels_lines if line.strip() and line.split()[0] in chosen]
    return queries, qrels


def main():
    args = parse_args()
    query_lines = args.queries.read_text(encoding="utf-8").splitlines(keepends=True)
    qrels_lines = args.qrels.read_text(encoding="utf-8").splitlines(keepends=True)
    test_questions = [
        json.loads(line)["question"] for line in args.test_queries.read_text(encoding="utf-8").splitlines()
    ]
    queries, qrels = make_dev_subset(query_lines, qrels_lines, args.size, args.seed, test_questions)

    args.out_queries.parent.mkdir(parents=True, exist_ok=True)
    args.out_queries.write_text("".join(queries), encoding="utf-8", newline="\n")
    args.out_qrels.write_text("".join(qrels), encoding="utf-8", newline="\n")
    with_qrels = {line.split()[0] for line in qrels}
    print(f"{len(queries)} questions -> {args.out_queries}")
    print(f"{len(qrels)} qrels lines ({len(with_qrels)} questions with qrels) -> {args.out_qrels}")


if __name__ == "__main__":
    main()
