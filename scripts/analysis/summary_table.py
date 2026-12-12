"""
Table of answer scores from several _summary.json files (script 05), official and lenient side by side.
把几个 _summary.json（脚本 05 写出）的答案分数列成一张表，官方规则和宽松规则并排。

Used by cluster/oracle_vs_single.sbatch to compare single retrieval with oracle_single on the same questions:
each row is one run, and within each rule both runs are scored the same way (official: only the <answer> tag;
lenient: llm.parse_answer_lenient).
由 cluster/oracle_vs_single.sbatch 用来在同一批题上比较单次检索和 oracle_single：每行一个运行，同一规则下两个
运行的判分方式相同（官方：只认 <answer> 标签；宽松：llm.parse_answer_lenient）。

Usage / 用法：
    python scripts/analysis/summary_table.py results/generation/phase2_r2/dev_single_retrieval_summary.json \\
        results/generation/phase2_r2/dev_oracle_single_summary.json --output results/analysis/x.md
"""

import argparse
import json
from pathlib import Path

TOLERANCES = ("10.0", "20.0", "50.0", "90.0")


def row(name, scores, no_answer):
    """One table row: EM and SM 10/20/50/90 in %, and the questions without an answer.   表格的一行。"""
    soft = {str(float(k)): v for k, v in scores["soft_match"].items()}
    cells = [f"{scores['exact_match']:.2f}"] + [f"{soft[t]:.2f}" for t in TOLERANCES] + [str(no_answer)]
    return f"| {name} | " + " | ".join(cells) + " |"


def make_table(paths):
    lines = []
    for rule in ("official", "lenient"):
        lines += [
            "",
            f"**{rule}**" + (" (only the `<answer>` tag)" if rule == "official" else " (`llm.parse_answer_lenient`)"),
            "",
            "| run | EM | SM10 | SM20 | SM50 | SM90 | no answer |",
            "|---|---|---|---|---|---|---|",
        ]
        for path in paths:
            s = json.loads(Path(path).read_text(encoding="utf-8"))
            name = Path(path).name.removesuffix("_summary.json")
            if rule == "official":
                lines.append(row(name, s, s.get("no_answer_tag", "-")))
            elif "lenient" in s:
                lines.append(row(name, s["lenient"], s["lenient"]["no_answer"]))
            else:
                lines.append(f"| {name} | (no lenient scores) |")
    questions = {json.loads(Path(p).read_text(encoding="utf-8"))["num_queries"] for p in paths}
    return f"Questions per run: {', '.join(map(str, sorted(questions)))}\n" + "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("summaries", nargs="+", help="_summary.json files of script 05")
    parser.add_argument("--output", type=Path, help="also write the table to this .md file / 同时写到这个 .md 文件")
    args = parser.parse_args()
    table = make_table(args.summaries)
    print(table)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(table, encoding="utf-8")


if __name__ == "__main__":
    main()
