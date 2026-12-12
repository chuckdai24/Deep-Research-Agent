"""
Show one ReAct question from a results file in five parts:
    1. the question (and the gold answer)
    2. the passages needed to answer it (qrels), grouped by entity, marked if the model saw them
    3. the passages the model retrieved (shown to it), per Search step, marked against the qrels
    4. the model's reasoning path (Thought / Action per step)
    5. the model's result (prediction, EM / SM, how it finished)
把结果文件里的一道 ReAct 题目分五部分显示：
    1. 问题（和标准答案）
    2. 回答问题需要的段落（qrels），按实体分组，标出模型有没有看到
    3. 模型检索到（展示给它）的段落，按每次 Search 列出，并按 qrels 标出是否相关
    4. 模型的思考路径（每一步的 Thought / Action）
    5. 模型的结果（预测、EM / SM、怎么结束的）

Passage titles and text are shown when a corpus is available: --corpus <file>, or by default
runs/passages_for_results.jsonl (the small file written by scripts/analysis/export_passages.py; download it from the
cluster to use it locally). Without either, only passage ids are shown (no corpus, index or GPU needed).
On the cluster the full corpus also works (--corpus "$TRQA_CORPUS"; scanning takes up to a few minutes).
有语料时显示段落标题和正文：--corpus <文件>，或者默认使用 runs/passages_for_results.jsonl（由
scripts/analysis/export_passages.py 写出的小文件；从集群下载后本地即可使用）。两者都没有时只显示段落 id（不需要语料、
索引或 GPU）。在集群上也可以直接用完整语料（--corpus "$TRQA_CORPUS"；扫描最多几分钟）。

Usage / 用法:
    python scripts/analysis/show_question.py results/generation/phase2/test_memory_skip.jsonl --qid 54_p1082
    python scripts/analysis/show_question.py results/generation/phase2/test_memory_skip.jsonl --find "Pearl River"
    python scripts/analysis/show_question.py results/generation/phase2/test_memory_skip.jsonl --qid 54_p1082 \\
        --corpus "$TRQA_CORPUS" --text_chars 400
    add --raw to also print the raw LLM outputs / 加 --raw 同时打印 LLM 原始输出
    add --prompt [N] to print the full prompt of LLM call N (default: the last call), rebuilt by replaying the
    recorded LLM outputs and shown passages through methods/react.py; switches come from the file name
    (or --config) / 加 --prompt [N] 打印第 N 次 LLM 调用的完整 prompt（默认最后一次）：把记录的 LLM 输出和
    展示的段落重放给 methods/react.py 还原；开关按文件名推断（或用 --config 指定）

Marks / 标记:  [R] relevant passage / 相关段落   [e] other passage of a relevant entity / 相关实体的其他段落
               [ ] not relevant / 不相关          (seen) shown before in this question / 本题之前展示过
"""

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

from dra import config
from dra.evaluation import entity_id

LINE = "=" * 100
EXPORTED_PASSAGES = config.RUNS_DIR / "passages_for_results.jsonl"  # written by scripts/analysis/export_passages.py


def load_qrels(path):
    qrels = defaultdict(set)
    with open(path, encoding="utf-8") as f:
        for line in f:
            parts = line.split()
            if len(parts) >= 4 and int(parts[3]) > 0:
                qrels[parts[0]].add(parts[2])
    return qrels


def find_record(path, qid=None, text=None):
    matches = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            record = json.loads(line)
            if qid is not None and record["query_id"] == qid:
                return [record]
            if text is not None and text.lower() in record["question"].lower():
                matches.append(record)
    return matches


def passage_order(pid):
    """Sort key: entity id, then passage number.   排序键：实体 id，再按段落编号。"""
    ent, _, num = pid.partition("-")
    return (ent, int(num) if num.isdigit() else num)


def shown_ids(record):
    """All passage ids shown to the model, in the order first shown.   展示给模型的全部段落 id，按首次展示顺序。"""
    ids = []
    for step in record["reasoning_path"]:
        for pid in step.get("doc_ids") or []:
            if pid not in ids:
                ids.append(pid)
    return ids


def describe(pid, passages, text_chars):
    """
    '  Title: text...' for a passage if the corpus was loaded, else ''.
    读了语料时返回 '  标题: 正文...'，否则返回 ''。
    """
    doc = passages.get(pid)
    if doc is None:
        return ""
    if "title" in doc:
        title, text = doc["title"], doc["contents"]
    else:
        title, _, text = doc["contents"].partition("\n")
    text = " ".join(text.split())
    if len(text) > text_chars:
        text = text[:text_chars] + "..."
    return f"  {title}: {text}"


# ---------------------------------------------------------------------------
# Rebuilding the prompts (--prompt): replay the recorded LLM outputs and shown passages through the same ReAct
# code. The prompts are not stored in the results, but they follow exactly from these two.
# 还原 prompt（--prompt）：把记录下来的 LLM 输出和展示过的段落按顺序"重放"给同一份 ReAct 代码。
# 结果文件里没有存 prompt，但 prompt 完全由这两样决定。
# ---------------------------------------------------------------------------

# phase2-v1 runs. The reminder text has since been reworded ("documents"), so a replayed redirect prompt shows the
# new wording; round-2 runs save their last prompt instead (05 --save_prompts, field final_prompt).
# phase2-v1 的运行。提醒文字之后改了措辞（"documents"），所以重放出的 redirect prompt 显示的是新措辞；
# 第二轮的运行改为直接保存最后一次的 prompt（05 --save_prompts，字段 final_prompt）。
CONFIGS = {
    "baseline": {},
    "memory": {"memory": True},
    "memory_skip": {"memory": True, "skip_seen": "passage"},
    "memory_skip_redirect": {"memory": True, "skip_seen": "passage", "controller": "redirect", "redirect_stop": True},
}


def config_from_filename(path):
    """Switches from the results file name (e.g. test_memory_skip.jsonl).   从结果文件名推断开关。"""
    name = Path(path).stem
    for cfg in ("memory_skip_redirect", "memory_skip", "memory"):
        if name.endswith(cfg) or f"_{cfg}_" in name:
            return cfg
    return "baseline"


class ReplayLLM:
    """Returns the recorded outputs in order and keeps every prompt.   按顺序返回记录的输出，并保存每个 prompt。"""

    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.prompts = []

    def generate(self, messages, stop_sequences=None, **kwargs):
        self.prompts.append(messages[-1]["content"])
        if not self.outputs:
            raise RuntimeError("more LLM calls than recorded outputs")
        return self.outputs.pop(0)


class ReplayRetriever:
    """Returns the recorded shown passages of every Search in order.   按顺序返回每次 Search 记录的展示段落。"""

    def __init__(self, record, passages):
        self.queue = [step["doc_ids"] for step in record["reasoning_path"] if step.get("action_type") == "search"]
        self.passages = passages

    def search_for_step(self, query, exclude=None):
        ids = self.queue.pop(0)
        missing = {"title": "[passage text not available]", "contents": ""}
        docs = [self.passages.get(pid, {"id": pid, **missing}) for pid in ids]
        return docs, [(pid, 0.0) for pid in ids]


def rebuild_prompts(record, passages, cfg):
    """
    All prompts of the question, in call order, and whether the replay matches the record.
    这道题按调用顺序的全部 prompt，以及重放结果是否与记录一致。
    """
    from dra.methods.react import ReAct

    llm = ReplayLLM(record["llm_outputs"])
    react = ReAct(llm, ReplayRetriever(record, passages), **CONFIGS[cfg])
    path, prediction = react.inference(record["question"])
    queries = [s.get("search_query") for s in path]
    expected = [s.get("search_query") for s in record["reasoning_path"]]
    ok = queries == expected and str(prediction) == str(record["prediction"]) and not llm.outputs
    return llm.prompts, ok


def show(record, gold_ids, passages, text_chars, raw=False):
    gold_entities = {entity_id(p) for p in gold_ids}
    seen_all = set(shown_ids(record))
    seen_entities = {entity_id(p) for p in seen_all}

    # 1. Question
    print(LINE)
    print("1. QUESTION")
    print(LINE)
    print(f"[{record['query_id']}] {record['question']}")
    print(f"Gold answer: {record['gold']}")

    # 2. Passages needed to answer (qrels), grouped by entity
    print("\n" + LINE)
    print(f"2. PASSAGES NEEDED (qrels): {len(gold_entities)} entities, {len(gold_ids)} passages")
    print("   'seen' = shown to the model in this question")
    print(LINE)
    by_entity = defaultdict(list)
    for pid in sorted(gold_ids, key=passage_order):
        by_entity[entity_id(pid)].append(pid)
    for ent, pids in by_entity.items():
        ent_mark = "entity seen" if ent in seen_entities else "entity not seen"
        print(f"Entity {ent} ({ent_mark})")
        for pid in pids:
            mark = "seen" if pid in seen_all else "    "
            print(f"    [{mark}] {pid}{describe(pid, passages, text_chars)}")

    # 3. Passages retrieved (shown to the model), per Search step
    print("\n" + LINE)
    print("3. PASSAGES RETRIEVED (shown to the model)")
    print(LINE)
    new_entities = {s["step"]: s["new_entities"] for s in record.get("search_log", [])}
    seen = set()
    any_search = False
    for i, step in enumerate(record["reasoning_path"], start=1):
        ids = step.get("doc_ids") or []
        if not ids:
            continue
        any_search = True
        extra = f"   (new entities: {new_entities[i]})" if i in new_entities else ""
        print(f"Step {i}: Search[{step.get('search_query', '')}]{extra}")
        for pid in ids:
            mark = "R" if pid in gold_ids else "e" if entity_id(pid) in gold_entities else " "
            again = "  (seen)" if pid in seen else ""
            print(f"    [{mark}] {pid}{again}{describe(pid, passages, text_chars)}")
        seen.update(ids)
    if not any_search:
        print("(no Search step)")
    print(
        f"\nTotal: {len(seen_all)} distinct passages, {len(seen_entities)} entities; "
        f"relevant entities seen: {len(seen_entities & gold_entities)}/{len(gold_entities)}; "
        f"relevant passages seen: {len(seen_all & gold_ids)}/{len(gold_ids)}"
    )

    # 4. Reasoning path
    print("\n" + LINE)
    print("4. REASONING PATH")
    print(LINE)
    for i, step in enumerate(record["reasoning_path"], start=1):
        print(f"Thought {i}: {step.get('think', '').strip()}")
        if "prediction" in step:
            print(f"Action {i}: Finish[{step['prediction']}]\n")
            continue
        kind = step.get("action_type")
        query = step.get("search_query") or step.get("entity", "")
        print(f"Action {i}: {kind}[{query}]")
        if step.get("doc_ids"):
            print(f"Observation {i}: {len(step['doc_ids'])} passages (see part 3)\n")
        elif "observation" in step:
            print(f"Observation {i}: {str(step['observation']).strip()[:200]}\n")
        else:
            print()

    # 5. Result
    print(LINE)
    print("5. RESULT")
    print(LINE)
    print(f"Prediction: {record['prediction']}   Gold: {record['gold']}")
    soft = record.get("soft_matches", {})
    soft_text = "  ".join(f"SM{float(t):g}: {'Y' if ok else 'N'}" for t, ok in soft.items())
    print(f"EM: {'Y' if record['exact_match'] else 'N'}  {soft_text}")
    finish = record.get("finish_reason", "forced" if record.get("forced_finish") else "model")
    print(
        f"Finished by: {finish}   Searches: {record.get('num_searches', '?')}   "
        f"LLM calls: {record.get('llm_calls')}   Redirects: {record.get('num_redirects', 0)}"
    )

    if raw:
        print("\nRaw LLM outputs:")
        for n, text in enumerate(record.get("llm_outputs", []), start=1):
            print(f"--- call {n} ---\n{text}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", help="ReAct results .jsonl / ReAct 结果文件")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--qid", help="query id, e.g. 54_p1082")
    group.add_argument("--find", help="part of the question text (case ignored) / 题目文字的一部分")
    parser.add_argument("--qrels", default=str(config.QRELS_PATH), help="qrels file (default: test qrels)")
    parser.add_argument("--corpus", help="corpus .jsonl to show passage titles and text / 语料文件，用于显示段落内容")
    parser.add_argument("--text_chars", type=int, default=200, help="characters of passage text to show (default 200)")
    parser.add_argument("--raw", action="store_true", help="also print the raw LLM outputs / 同时打印 LLM 原始输出")
    parser.add_argument(
        "--prompt",
        nargs="?",
        const=-1,
        type=int,
        help="print the full prompt of LLM call N instead (1 = first; no N = the last call) "
        "/ 改为打印第 N 次 LLM 调用的完整 prompt（不写 N = 最后一次）",
    )
    parser.add_argument(
        "--config",
        choices=sorted(CONFIGS),
        help="switches of the run, for --prompt (default: from the file name) / 运行用的开关（默认按文件名推断）",
    )
    args = parser.parse_args()

    records = find_record(args.file, qid=args.qid, text=args.find)
    if not records:
        sys.exit("No matching question.")
    if len(records) > 1:
        print(f"{len(records)} questions match; showing the first. Others:")
        for r in records[1:]:
            print(f"  {r['query_id']}: {r['question'][:90]}")
        print()
    record = records[0]
    gold_ids = load_qrels(args.qrels)[record["query_id"]]

    # Without --corpus, use the exported passages (scripts/analysis/export_passages.py) if they are there.
    # 没有 --corpus 时，如果有导出的段落文件（scripts/analysis/export_passages.py），就用它。
    corpus = args.corpus
    if corpus is None and EXPORTED_PASSAGES.exists():
        corpus = str(EXPORTED_PASSAGES)
    passages = {}
    if corpus:
        from dra.data import load_passages  # only needed with a corpus / 只有用语料时才需要

        passages = load_passages(corpus, wanted_ids=gold_ids | set(shown_ids(record)))

    if args.prompt is not None:
        cfg = args.config or config_from_filename(args.file)
        prompts, ok = rebuild_prompts(record, passages, cfg)
        n = len(prompts) if args.prompt == -1 else args.prompt
        if not 1 <= n <= len(prompts):
            sys.exit(f"Call {n} does not exist; this question has {len(prompts)} LLM calls.")
        print(f"[{record['query_id']}] config: {cfg}; prompt of LLM call {n} of {len(prompts)}")
        if not ok:
            print("WARNING: the replay does not match the record (wrong --config?); the prompt may differ.")
        if not passages:
            print("NOTE: no passage texts loaded (see runs/passages_for_results.jsonl); passages show as placeholders.")
        print("=" * 100)
        print(prompts[n - 1])
        return
    show(record, gold_ids, passages, args.text_chars, raw=args.raw)


if __name__ == "__main__":
    main()
