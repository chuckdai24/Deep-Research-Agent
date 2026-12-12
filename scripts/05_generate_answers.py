"""
Step 5: generate answers and score them (Table 8).
步骤 5：生成答案并判分（Table 8）。

Two methods (--method) / 两种方法（--method）：
    single_retrieval  Table 8 "Single Step Retriever": the top-k passages retrieved in step 3 and the question
                      go to the LLM once; the answer is taken from <answer>...</answer>.
                      单次检索：步骤 3 检索到的前 k 个段落和问题一次性交给 LLM；答案从 <answer>...</answer> 取出。
    react             Table 8 "ReAct": the LLM searches by itself during the run (methods/react.py), so the
                      Contriever index (18 GB) is loaded here; the answer is taken from Finish[...].
                      ReAct：LLM 在运行中自己检索（methods/react.py），所以这里要加载 Contriever 索引（18 GB）；
                      答案从 Finish[...] 取出。

Scoring is the same as the official run_evalution.py: exact match, plus soft match at 1/5/10/20/50/90%
tolerance (Table 8 reports EM and SM 10/20/50/90).
判分与官方 run_evalution.py 相同：exact match，加上 1/5/10/20/50/90% 容差的 soft match
（Table 8 报告 EM 和 SM 10/20/50/90）。

Resuming (as in the official run_evalution.py): if <output> already exists, the questions in it are skipped
and new results are appended, so a job that stopped (time limit, error) can simply be submitted again.
For a fresh run, use a new --output or delete the old file. Note: the random seed is set again at every
start, so a resumed run does not continue the exact random sequence of the first one.
断点续跑（与官方 run_evalution.py 一样）：如果 <output> 已经存在，里面已有的题会被跳过，新结果追加在后面，
所以作业中途停止（超时、报错）后直接重新提交即可。想从头跑，就换一个 --output 或删掉旧文件。
注意：每次启动都会重新设置随机种子，所以续跑不会接着第一次的随机序列。

Outputs / 输出：
    <output>                    jsonl, one line per question: question, gold answer, prediction, scores, and
                                for analysis: single_retrieval -> raw output, has_answer_tag, num_passages,
                                token counts; react -> reasoning_path (passage ids of every Search),
                                llm_outputs, num_searches, forced_finish, token counts, entity_recall@k.
                                每题一行：问题、标准答案、预测、判分，以及分析用的字段（见上）。
    <output>_summary.json       EM and SM in % over all questions in <output>, plus method-specific counts
                                <output> 里所有题的 EM 和 SM（%），以及各方法自己的统计
    react only / 仅 react（in --runs_dir, not tracked by git / 不进 git）:
    <stem>.trec                 per question, the rankings of all Search steps merged as in the official code
                                (rank 1 of every step, then rank 2, ...), top 1000; run name contriever_sqN_rankR
                                每题把所有 Search 步骤的排序按官方方式合并（先取每步第 1 名，再取第 2 名……），前 1000 个
    <stem>_steps.jsonl          the full top-1000 ranking of every Search step, for analysing single steps
                                每一个 Search 步骤各自完整的前 1000 名，用于逐步分析

Phase 2 switches for react (all off = official ReAct; see methods/react.py):
ReAct 的 Phase 2 开关（全部关闭 = 官方 ReAct；见 methods/react.py）：
    --memory [--memory_format v1|v2]   memory block at the end of the prompt / prompt 末尾的记忆块
    --skip_seen passage|document       never show a passage twice / a passage of a document already shown
                                       同一段落不展示两次 / 不展示已出现过的文档的段落
    --controller redirect              a reminder after --stagnation_k searches without a new document
                                       (--redirect_stop: then stop, as in phase2-v1)
                                       连续 --stagnation_k 次检索没有新文档就提醒
                                       （--redirect_stop：之后停止，同 phase2-v1）
    --compress step|step_facts|cumulative
                                       LLM summaries / fact lists instead of the passages
                                       用 LLM 摘要或事实列表代替段落
    --max_prompt_tokens N              force the answer when a prompt is longer (round 2: 11000)
                                       prompt 超过 N 个 token 时强制作答（第二轮：11000）
    --save_prompts                     also write each question's last prompt (field final_prompt)
                                       同时写出每题最后一次的 prompt（字段 final_prompt）
    Dev subset (400 validation questions, scripts/tools/make_dev_subset.py) / dev 子集（400 道验证集题目）：
    --queries dev/queries_wiki2_dev400.jsonl --qrels dev/trec_qrels_wiki2_dev400.txt

Oracle (diagnostic): all relevant passages (qrels, file order, at most --oracle_max_passages) are given to the
model. Both need --qrels and the corpus, no index.
    --method oracle_single   the single-retrieval prompt (as the paper's Oracle retriever with single retrieval)
    --method oracle_react    the ReAct prompt, passages in round 1 (methods/react.py, ReAct.oracle_inference)
Single retrieval and oracle_single also record a lenient answer (llm.parse_answer_lenient: a bare short answer
without the <answer> tag also counts), next to the official one, as extra fields and summary["lenient"].
Oracle（诊断）：把全部相关段落（qrels，文件顺序，最多 --oracle_max_passages 个）交给模型。两者都需要 --qrels
和语料，不需要索引。
    --method oracle_single   单次检索的 prompt（与论文中 Oracle 检索器配合单次检索相同）
    --method oracle_react    ReAct 的 prompt，段落在第 1 轮（methods/react.py，ReAct.oracle_inference）
单次检索和 oracle_single 在官方答案之外还记录一个宽松答案（llm.parse_answer_lenient：没有 <answer> 标签的短裸
答案也算），作为额外字段和 summary["lenient"]。

Backend (--backend) / 后端（--backend）：
    hf     HuggingFace transformers (llm.py), one question at a time; used for all Phase 1 results.
           HuggingFace transformers（llm.py），一次一题；Phase 1 的结果都用它。
    vllm   vLLM (llm_vllm.py), needs the vLLM venv (cluster/setup_vllm.sh). Single retrieval hands
           --vllm_batch_size questions to vLLM at once; ReAct still runs one question at a time. Outputs differ
           from hf (other sampling), so write them to another --output.
           vLLM（llm_vllm.py），需要 vLLM 的 venv（cluster/setup_vllm.sh）。单次检索一次交给 vLLM
           --vllm_batch_size 道题；ReAct 仍然一次一题。输出和 hf 不同（采样不同），所以要写到另一个 --output。

Usage / 用法：
    python scripts/05_generate_answers.py --limit 5                                # single retrieval, 5 questions
    python scripts/05_generate_answers.py --method react --limit 2 \\
        --index_path ... --corpus_path ... --passage_ids_cache ... --offsets_cache ...
    python scripts/05_generate_answers.py --dtype float16           # GPU without bf16 / 不支持 bf16 的 GPU
    python scripts/05_generate_answers.py --backend vllm --dtype float16 --output results/generation/x_vllm.jsonl
"""

import argparse
import json
import os
import time
from collections import Counter
from pathlib import Path

from tqdm import tqdm

from dra import config
from dra.data import load_passages, load_qrels, load_queries, read_trec_run
from dra.evaluation import entity_recall_at_k, load_official_answer_metric, score_answer, summarize_answer_scores
from dra.llm import DTYPES, LLM, extract_tag, parse_answer, parse_answer_lenient, resolve_dtype
from dra.logging_utils import log_args, setup_logging
from dra.methods.react import COMPRESS, CONTROLLERS, MEMORY_FORMATS, SKIP_SEEN
from dra.utils import set_seed

METHODS = ("single_retrieval", "react", "oracle_single", "oracle_react")


def parse_args():
    # Read command-line arguments; anything not given falls back to the defaults in config.py.
    # 读取命令行参数；没有指定的参数使用 config.py 里的默认值。
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--method", choices=METHODS, default="single_retrieval", help="how to answer / 答题方法")
    # --- Inputs / 输入 ---
    parser.add_argument(
        "--queries",
        type=Path,
        default=config.QUERIES_PATH,
        help="questions with gold answers / 题目及标准答案",
    )
    parser.add_argument(
        "--corpus_path",
        type=Path,
        default=config.CORPUS_PATH,
        help="corpus, to look up passage texts / 语料，用来取回段落原文",
    )
    # --- single_retrieval only / 仅单次检索 ---
    parser.add_argument(
        "--run_file",
        type=Path,
        default=config.DEFAULT_RUN_FILE,
        help="single_retrieval: retrieval results written by step 3 / 单次检索：步骤 3 写出的检索结果",
    )
    # --- react only / 仅 ReAct ---
    parser.add_argument(
        "--index_path",
        type=Path,
        default=config.INDEX_PATH,
        help="react: Contriever FAISS index / ReAct：Contriever 的 FAISS 索引",
    )
    parser.add_argument(
        "--passage_ids_cache",
        type=Path,
        default=config.PASSAGE_IDS_CACHE,
        help="react: cached position -> passage id table / ReAct：位置 -> 段落 id 映射表的缓存",
    )
    parser.add_argument(
        "--offsets_cache",
        type=Path,
        default=config.LINE_OFFSETS_CACHE,
        help="react: cached byte position of every corpus line / ReAct：语料每一行字节位置的缓存",
    )
    parser.add_argument(
        "--corpus_in_memory",
        action="store_true",
        help="react: read the whole corpus into memory (+3.8 GB) instead of jumping in the file for every passage "
        "(use with --reranker: 1000 reads per Search are slow on a network disk) "
        "/ ReAct：把整个语料读进内存（多占 3.8 GB），而不是每个段落都在文件里跳着读（和 --reranker 一起用："
        "每次 Search 读 1000 行，在网络盘上很慢）",
    )
    parser.add_argument(
        "--retriever_model",
        default=config.RETRIEVER_MODEL,
        help="react: query encoder, the model the index was built with / ReAct：问题编码模型，与建索引时一致",
    )
    parser.add_argument(
        "--qrels",
        type=Path,
        default=config.QRELS_PATH,
        help="react: relevant passages, for the retrieval metrics; oracle_*: the passages given "
        "/ ReAct：相关段落标注，用于检索指标；Oracle：交给模型的段落",
    )
    parser.add_argument(
        "--max_iter",
        type=int,
        default=config.REACT_MAX_ITER,
        help="react: max rounds (official: 20) / ReAct：最多轮数（官方：20）",
    )
    parser.add_argument(
        "--eval_k",
        type=int,
        default=config.RETRIEVAL_K,
        help="react: passages retrieved per Search for evaluation (official: 1000) "
        "/ ReAct：每次 Search 为评估检索多少个（官方：1000）",
    )
    parser.add_argument(
        "--reranker",
        default=None,
        help=f"react: cross-encoder that re-ranks every Search's top --rerank_depth dense results (Phase 2 "
        f"experiment 1; round 2: {config.RERANKER_MODEL}); default: none (official) "
        "/ ReAct：给每次 Search 稠密检索的前 --rerank_depth 个结果重排的交叉编码器（Phase 2 实验 1）；"
        "默认不重排（官方）",
    )
    parser.add_argument(
        "--rerank_depth",
        type=int,
        default=config.RERANK_DEPTH,
        help="react with --reranker: dense results re-ranked per Search (at most --eval_k) "
        "/ ReAct 用 --reranker 时：每次 Search 重排多少个稠密检索结果（最多 --eval_k）",
    )
    parser.add_argument(
        "--bm25_index",
        default=None,
        help="react: official BM25 Lucene index; every Search fuses the BM25 and dense top --eval_k with RRF "
        "(Phase 2 rank fusion; needs --anserini_jar, pyjnius and Java 21); default: dense only (official) "
        "/ ReAct：官方 BM25 Lucene 索引；每次 Search 用 RRF 合并 BM25 和稠密检索的前 --eval_k 个（Phase 2 排名融合；"
        "需要 --anserini_jar、pyjnius 和 Java 21）；默认只用稠密检索（官方）",
    )
    parser.add_argument(
        "--anserini_jar",
        default=None,
        help="react with --bm25_index: Anserini 2.0.0 fat jar / ReAct 用 --bm25_index 时：Anserini 2.0.0 fat jar",
    )
    parser.add_argument(
        "--rrf_k",
        type=int,
        default=60,
        help="react with --bm25_index: RRF constant / ReAct 用 --bm25_index 时：RRF 常数",
    )
    parser.add_argument(
        "--faiss_threads",
        type=int,
        default=None,
        help="react: CPU threads for FAISS search (default: all CPUs of the job) "
        "/ ReAct：FAISS 检索用的 CPU 线程数（默认：作业的全部 CPU）",
    )
    # --- react, Phase 2 switches (all off = official ReAct) / ReAct 的 Phase 2 开关（全部关闭 = 官方 ReAct）---
    parser.add_argument(
        "--memory",
        action="store_true",
        help="react: memory block (passages shown so far, by entity) at the end of the prompt "
        "/ ReAct：在 prompt 末尾加记忆块（按实体列出已展示的段落）",
    )
    parser.add_argument(
        "--skip_seen",
        choices=SKIP_SEEN,
        default="none",
        help="react: 'passage' = never show a passage twice; 'document' = never show a passage of a document "
        "shown in an earlier Search; the next-ranked ones are shown instead / ReAct：'passage' = 同一段落不展示两次；"
        "'document' = 不展示之前的 Search 里出现过的文档的段落；改为展示排名靠后的",
    )
    parser.add_argument(
        "--controller",
        choices=CONTROLLERS,
        default="none",
        help="react: 'redirect' = a reminder after --stagnation_k searches in a row without a new document (see "
        "--redirect_stop) / ReAct：'redirect' = 连续 --stagnation_k 次检索没有新文档就提醒（见 --redirect_stop）",
    )
    parser.add_argument(
        "--stagnation_k",
        type=int,
        default=config.REACT_STAGNATION_K,
        help="react: searches in a row without a new entity before a redirect / ReAct：触发 redirect 的连续次数",
    )
    parser.add_argument(
        "--memory_format",
        choices=MEMORY_FORMATS,
        default="v1",
        help="react, with --memory: 'v1' = titles with passage ids (phase2-v1); 'v2' = question, document titles "
        "and a hint (round 2) / ReAct，配合 --memory：'v1' = 标题加段落 id（phase2-v1）；"
        "'v2' = 问题、文档标题和提示（第二轮）",
    )
    parser.add_argument(
        "--redirect_stop",
        action="store_true",
        help="react, with --controller redirect: force the answer if the search after a reminder finds no new "
        "document either (phase2-v1) / ReAct，配合 --controller redirect：提醒后的检索仍没有新文档就强制作答"
        "（phase2-v1）",
    )
    parser.add_argument(
        "--compress",
        choices=COMPRESS,
        default="none",
        help="react: 'step' = each Search's passages replaced by an LLM summary; 'cumulative' = merged into one "
        "knowledge text at the end of the prompt; 'step_facts' = like step, but a list of facts instead of a "
        "summary / ReAct：'step' = 每次 Search 的段落换成 LLM 摘要；'cumulative' = 合并成一份知识放在 prompt 末尾；"
        "'step_facts' = 和 step 一样，但换成事实列表",
    )
    parser.add_argument(
        "--compress_max_new_tokens",
        type=int,
        default=config.COMPRESS_MAX_NEW_TOKENS,
        help="react, --compress: max tokens of a summary / ReAct，--compress：摘要最多多少 token",
    )
    parser.add_argument(
        "--max_prompt_tokens",
        type=int,
        default=None,
        help="react / oracle_react: force the answer when a prompt is longer than this (round 2: 11000; default: no "
        "check, official) / ReAct / Oracle：prompt 超过这么多 token 时强制作答"
        "（第二轮：11000；默认不检查，与官方一致）",
    )
    parser.add_argument(
        "--oracle_max_passages",
        type=int,
        default=config.ORACLE_MAX_PASSAGES,
        help="oracle_*: relevant passages given at most, in qrels order (official Oracle retriever: top-k) "
        "/ Oracle：最多给多少个相关段落，按 qrels 顺序（官方 Oracle 检索器：前 k 个）",
    )
    parser.add_argument(
        "--save_prompts",
        action="store_true",
        help="react: also write the prompt of each question's last LLM call (field final_prompt; about 10-50 KB "
        "per question) / ReAct：同时写出每题最后一次 LLM 调用的 prompt（字段 final_prompt；每题约 10-50 KB）",
    )
    parser.add_argument(
        "--runs_dir",
        type=Path,
        default=config.RUNS_DIR,
        help="react: where the retrieval rankings go (not tracked by git) / ReAct：检索排序的存放位置（不进 git）",
    )
    # --- Reader / 阅读器 ---
    parser.add_argument(
        "--model",
        default=config.READER_MODEL,
        help="LLM that reads the passages and writes the answer / 读段落、写答案的大模型",
    )
    parser.add_argument(
        "--dtype",
        choices=sorted(DTYPES),
        default=config.READER_DTYPE,
        help="number format of the reader (official: bfloat16; RTX 2080 Ti: float16) "
        "/ 阅读器的数值格式（官方：bfloat16；RTX 2080 Ti：float16）",
    )
    parser.add_argument(
        "--topk",
        type=int,
        default=None,
        help=f"passages put into the prompt (single_retrieval: {config.READER_TOPK} as in Table 8; "
        f"react: {config.REACT_TOPK} per Search, official default) "
        f"/ 放进 prompt 的段落数（单次检索：{config.READER_TOPK}，同 Table 8；"
        f"ReAct：每次 Search {config.REACT_TOPK} 个，官方默认）",
    )
    parser.add_argument(
        "--backend",
        choices=("hf", "vllm"),
        default="hf",
        help="run the reader with HuggingFace transformers or with vLLM (see above) "
        "/ 用 HuggingFace transformers 还是 vLLM 运行阅读器（见上）",
    )
    # --- vLLM only / 仅 vLLM ---
    parser.add_argument(
        "--tensor_parallel_size",
        type=int,
        default=None,
        help="vllm: GPUs to split the model over (default: all visible) / vllm：模型分到几块 GPU（默认：全部可见的）",
    )
    parser.add_argument(
        "--vllm_batch_size",
        type=int,
        default=config.VLLM_BATCH_SIZE,
        help="vllm, single_retrieval: questions per vLLM call / vllm 单次检索：每次交给 vLLM 的题数",
    )
    parser.add_argument("--max_model_len", type=int, default=config.VLLM_MAX_MODEL_LEN, help="vllm: prompt + output")
    parser.add_argument(
        "--gpu_memory_utilization",
        type=float,
        default=config.VLLM_GPU_MEMORY_UTILIZATION,
        help="vllm: share of each GPU's memory / vllm：每块 GPU 显存的占用比例",
    )
    parser.add_argument(
        "--enforce_eager", action="store_true", help="vllm: no CUDA graphs (less memory) / vllm：不用 CUDA graph"
    )
    parser.add_argument(
        "--vllm_swap_space",
        type=float,
        default=4,
        help="vllm: CPU swap space per GPU in GiB (vLLM default 4; ReAct does not need it) / "
        "vllm：每块 GPU 的 CPU swap 空间（GiB，vLLM 默认 4；ReAct 用不到）",
    )
    parser.add_argument(
        "--prefix_caching",
        action="store_true",
        help="vllm: reuse shared prompt starts; fails on RTX 2080 Ti / vllm：复用相同的 prompt 开头；2080 Ti 上失败",
    )
    # --- Generation / 生成 ---
    parser.add_argument(
        "--max_new_tokens",
        type=int,
        default=config.MAX_NEW_TOKENS,
        help="max tokens the LLM may write per call (1024 = official) / 模型每次最多写多少 token（1024 与官方一致）",
    )
    parser.add_argument(
        "--temperature",
        type=float,
        default=config.TEMPERATURE,
        help="randomness of sampling; 0 = always the most likely token / 采样随机性，0 = 总取概率最高的",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=config.SEED,
        help="random seed, makes sampling reproducible / 随机种子，使采样结果可复现",
    )
    # --- Run control / 运行控制 ---
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="only the next N unfinished questions, for debugging / 只跑接下来 N 道还没做的题（调试用）",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=config.OUTPUT_DIR / "generation" / "predictions.jsonl",
        help="per-question results; finished questions in it are skipped / 逐题结果文件；里面已有的题会被跳过",
    )
    parser.add_argument(
        "--log_every",
        type=int,
        default=50,
        help="log progress every N questions / 每完成 N 题在日志里记一次进度",
    )
    args = parser.parse_args()
    if args.topk is None:
        args.topk = config.READER_TOPK if args.method in ("single_retrieval", "oracle_single") else config.REACT_TOPK
    if args.reranker and args.method != "react":
        parser.error("--reranker is only used by --method react")
    if args.bm25_index and args.method != "react":
        parser.error("--bm25_index is only used by --method react")
    if args.bm25_index and not args.anserini_jar:
        parser.error("--bm25_index needs --anserini_jar")
    return args


# ---------------------------------------------------------------------------
# Resuming / 断点续跑
# ---------------------------------------------------------------------------


def load_finished(output_path, logger):
    """
    Records already in the results file (empty list if there is none).
    If the last line is incomplete (the job was killed while writing it), it is removed from the file.
    结果文件里已有的记录（没有文件时为空列表）。
    如果最后一行不完整（作业在写这一行时被终止），把它从文件里删掉。
    """
    if not output_path.exists():
        return []
    lines = output_path.read_text(encoding="utf-8").splitlines()
    records = []
    for i, line in enumerate(lines):
        if not line.strip():
            continue
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            if i != len(lines) - 1:
                raise  # broken line in the middle: something else is wrong / 中间有坏行：说明有别的问题
            logger.warning("Removing incomplete last line of %s", output_path)
            output_path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
    return records


def keep_finished_lines(path, finished_ids, query_id_of):
    """
    Remove lines of questions that are not in the results file from a react run file. A job can stop after a
    question's rankings were written but before its result line; that question is redone, so its old lines must go.
    从 ReAct 的检索排序文件里删掉不在结果文件里的题。作业可能在某题的排序已写出、结果行还没写出时停止；
    这道题会重做，所以旧的行要删掉。
    """
    if not path.exists():
        return
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    kept = [line for line in lines if query_id_of(line) in finished_ids]
    if len(kept) != len(lines):
        path.write_text("".join(kept), encoding="utf-8")


# ---------------------------------------------------------------------------
# Methods: each returns (answer_batch, batch_size). answer_batch(questions) -> one dict per question:
# 方法：每个都返回 (answer_batch, batch_size)。answer_batch(题目列表) -> 每题一个字典：
#   "prediction"  the answer to score (None = no answer)   用来判分的答案（None = 没有答案）
#   "fields"      extra fields for the results line          结果行里的其他字段
#   "trec_lines", "step_lines"  react only: lines for the run files   仅 ReAct：检索排序文件的行
# batch_size is 1 (one question at a time) except for single retrieval with vLLM.
# batch_size 为 1（一次一题），只有 vLLM 的单次检索例外。
# ---------------------------------------------------------------------------


def make_single_retrieval(args, llm, queries, logger, run=None):
    """
    Single retrieval: the top --topk passages of each question in the official prompt, one LLM call.
    run: {query id: [passage ids]}; default: the retrieval results of step 3 (--run_file). The oracle passes the
    relevant passages instead (make_oracle_single).
    单次检索：每题前 --topk 个段落放进官方 prompt，调用一次 LLM。run：{题目 id: [段落 id]}；默认是步骤 3 的检索
    结果（--run_file）。Oracle 改为传入相关段落（make_oracle_single）。
    """
    from dra.methods.single_retrieval import SingleRetrieval, build_messages

    # Retrieval results of step 3, and the passage texts they point to.
    # Lookup table: passage id -> passage record. First list every passage id any question needs
    # (top-k of each question, duplicates removed by the set), then scan the corpus once and keep only those.
    # 步骤 3 的检索结果，以及它们对应的段落原文。映射表：段落 id -> 段落记录。
    # 先列出所有题目需要的段落 id（每题前 k 个，集合自动去重），再扫描一遍语料，只保留这些。
    if run is None:
        run = read_trec_run(args.run_file)
    needed = {doc_id for q in queries for doc_id in run.get(q["id"], [])[: args.topk]}
    id_to_passage = load_passages(args.corpus_path, wanted_ids=needed)
    logger.info("Passages needed: %d", len(needed))
    method = SingleRetrieval(llm)

    # With vLLM a prompt longer than max_model_len - max_new_tokens is an error. Retrieved top-50 prompts always
    # fit (longest 11,515 tokens); relevant passages may be longer, so passages are dropped from the end until the
    # prompt fits, and counted. HF: no limit (None).
    # 用 vLLM 时，prompt 超过 max_model_len - max_new_tokens 会报错。检索得到的前 50 个段落总是放得下（最长 11,515
    # token）；相关段落可能更长，所以从末尾去掉段落直到放得下，并记录去掉了几个。HF：不限制（None）。
    fit = args.max_model_len - args.max_new_tokens if args.backend == "vllm" else None

    def passages_of(q):
        # Top-k passages (ids missing from the corpus are skipped, normally none).
        # 前 k 个段落（语料里找不到的 id 跳过，正常没有）。
        doc_ids = run.get(q["id"], [])[: args.topk]
        passages = [id_to_passage[d] for d in doc_ids if d in id_to_passage]
        dropped = 0
        while fit is not None and passages and llm.count_tokens(build_messages(q["question"], passages)) > fit:
            passages.pop()
            dropped += 1
        dropped_for_length[q["id"]] = dropped
        return passages

    dropped_for_length = {}

    def result(q, raw, passages, usage):
        # Raw output -> the text inside <answer>...</answer>, None if there is no tag. The lenient answer is
        # scored separately (main loop) and does not change the official scores.
        # 原始输出 -> 取 <answer>...</answer>，没有标签时为 None。宽松答案单独判分（主循环），不改变官方分数。
        return {
            "prediction": parse_answer(raw),
            "prediction_lenient": parse_answer_lenient(raw),
            "fields": {
                "raw_output": raw,
                "passages_dropped_for_length": dropped_for_length.get(q["id"], 0),
                # For analysis: whether the official <answer> tag is there, how many passages went into the
                # prompt, token counts (llm.last_usage).
                # 分析用：有没有官方要求的 <answer> 标签、prompt 里放了几个段落、token 数（llm.last_usage）。
                "has_answer_tag": extract_tag(raw, "answer") is not None,
                "num_passages": len(passages),
                **usage,
            },
        }

    if args.backend == "vllm":
        # vLLM: all questions of a batch in one call (same prompts as SingleRetrieval builds).
        # vLLM：一批题一次调用（prompt 与 SingleRetrieval 构造的相同）。
        def answer_batch(qs):
            passages = [passages_of(q) for q in qs]
            outputs = llm.generate_batch(
                [build_messages(q["question"], p) for q, p in zip(qs, passages, strict=True)],
                max_new_tokens=args.max_new_tokens,
                temperature=args.temperature,
            )
            return [result(q, raw, p, usage) for q, (raw, usage), p in zip(qs, outputs, passages, strict=True)]

        return answer_batch, args.vllm_batch_size

    def answer(q):
        # One LLM call per question.   每题调用一次 LLM。
        passages = passages_of(q)
        raw = method.answer(q["question"], passages, max_new_tokens=args.max_new_tokens, temperature=args.temperature)
        return result(q, raw, passages, llm.last_usage)

    return one_at_a_time(answer), 1


def one_at_a_time(answer):
    """
    Turn answer(question) into answer_batch(questions), so the main loop handles every method the same way.
    把 answer(题目) 变成 answer_batch(题目列表)，这样主循环对所有方法的处理方式相同。
    """
    return lambda qs: [answer(q) for q in qs]


def make_react(args, llm, logger):
    from dra.data import CorpusReader, load_passage_ids
    from dra.methods.react import interleave_rankings, reasoning_path_for_output
    from dra.retrieval import ContrieverEncoder, DenseRetriever, StepRetriever

    # Retriever, set up as in step 3 (official query settings: 64 tokens, fp16), plus the line positions of
    # the corpus, so the text of the passages the LLM should read can be fetched at once.
    # 检索器，和步骤 3 的设置一样（官方的问题编码设置：64 token、fp16），再加上语料的行位置表，
    # 以便马上取出要给 LLM 读的段落原文。
    passage_ids = load_passage_ids(args.corpus_path, cache_path=args.passage_ids_cache)
    encoder = ContrieverEncoder(
        args.retriever_model, max_length=config.QUERY_MAX_LENGTH, use_fp16=config.QUERY_USE_FP16
    )
    # FAISS threads = CPUs this job may use (on SLURM: --cpus-per-task). Set explicitly because vLLM lowers
    # them to 1 (see DenseRetriever).
    # FAISS 线程数 = 本作业能用的 CPU 数（SLURM 上即 --cpus-per-task）。要明确设置，因为 vLLM 会把它降到 1
    # （见 DenseRetriever）。
    # With vLLM, using all CPUs made each search ~12x slower than with HF (jobs 12640782 vs 12640783, 16 s vs
    # 1.3 s), probably because vLLM's processes also use CPU; --faiss_threads leaves some for them.
    # 用 vLLM 时，用满全部 CPU 让每次检索比 HF 慢约 12 倍（作业 12640782 与 12640783，16 秒对 1.3 秒），
    # 可能是因为 vLLM 的进程也在占用 CPU；--faiss_threads 可以给它们留一些。
    num_threads = args.faiss_threads or (
        len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count()
    )
    logger.info("Loading index %s (FAISS threads: %d)", args.index_path, num_threads)
    dense = DenseRetriever(args.index_path, passage_ids, encoder, num_threads=num_threads)
    logger.info("Index vectors: %d", dense.index.ntotal)
    corpus = CorpusReader(args.corpus_path, offsets_cache=args.offsets_cache, in_memory=args.corpus_in_memory)
    reranker = None
    if args.reranker:
        # Phase 2 experiment 1. On the GPU next to the reader (with vLLM: the share left by
        # --gpu_memory_utilization on the first GPU), like the Contriever query encoder.
        # Phase 2 实验 1。和阅读器放在同一块 GPU 上（用 vLLM 时：第一块 GPU 上 --gpu_memory_utilization 留下的部分），
        # 与 Contriever 问题编码器一样。
        from dra.retrieval.reranker import Reranker

        reranker = Reranker(args.reranker)
        logger.info(
            "Reranker %s on %s: depth %d, max_length %d, batch %d",
            args.reranker,
            reranker.device,
            args.rerank_depth,
            reranker.max_length,
            reranker.batch_size,
        )
    sparse = None
    if args.bm25_index:
        # Phase 2 rank fusion: BM25 with Anserini (Java, in this process, through pyjnius).
        # Phase 2 排名融合：用 Anserini 做 BM25（Java，通过 pyjnius 在本进程里运行）。
        from dra.retrieval.bm25 import BM25Retriever

        sparse = BM25Retriever(args.bm25_index, args.anserini_jar)
        logger.info("BM25 index %s (k1 %.2f, b %.2f), RRF k %d", args.bm25_index, sparse.k1, sparse.b, args.rrf_k)
    retriever = StepRetriever(
        dense,
        corpus,
        topk=args.topk,
        eval_k=args.eval_k,
        reranker=reranker,
        rerank_depth=args.rerank_depth,
        sparse=sparse,
        rrf_k=args.rrf_k,
    )
    react = build_react(args, llm, retriever)
    logger.info(
        "ReAct switches: memory=%s (%s), skip_seen=%s, controller=%s, stagnation_k=%d, redirect_stop=%s, "
        "compress=%s, max_prompt_tokens=%s, context_limit=%s",
        args.memory,
        args.memory_format,
        args.skip_seen,
        args.controller,
        args.stagnation_k,
        args.redirect_stop,
        args.compress,
        args.max_prompt_tokens,
        react.context_limit,
    )
    # Relevant passages per question, for entity recall of the merged ranking (as in the official code).
    # 每题的相关段落，用于计算合并排序的实体召回（与官方一致）。
    qrels = load_qrels(args.qrels)

    # Time spent in retrieval and in the LLM, per question (to see which part is slow, e.g. vLLM vs HF).
    # The two methods are wrapped on these objects only; ReAct calls them as before.
    # 每道题花在检索和 LLM 上的时间（用来看哪一部分慢，例如 vLLM 与 HF 对比）。
    # 只是在这两个对象上包了一层；ReAct 照常调用它们。
    timing = {"search_seconds": 0.0, "llm_seconds": 0.0}

    def timed(fn, key):
        def wrapper(*a, **kw):
            start = time.time()
            try:
                return fn(*a, **kw)
            finally:
                timing[key] += time.time() - start

        return wrapper

    retriever.search_for_step = timed(retriever.search_for_step, "search_seconds")
    llm.generate = timed(llm.generate, "llm_seconds")

    def answer(q):
        for key in timing:
            timing[key] = 0.0
        # The whole ReAct loop for one question. If no round has a valid action this raises an error and the run
        # stops, as in the official code; submitting again continues after the finished questions.
        # 一道题的完整 ReAct 循环。如果所有轮次都没有有效动作，这里会报错、运行停止，与官方一致；
        # 重新提交会接着已完成的题往下跑。
        reasoning_path, prediction = react.inference(q["question"], generation_temp=args.temperature)

        # Rankings of the Search steps -> merged ranking (official) -> entity recall and TREC lines.
        # 各 Search 步骤的排序 -> 合并排序（官方方式）-> 实体召回和 TREC 行。
        searches = [s for s in reasoning_path if s.get("action_type") == "search"]
        step_rankings = [s["ranked_list"] for s in searches]
        merged = interleave_rankings(step_rankings)
        fields = {
            "reasoning_path": reasoning_path_for_output(reasoning_path),
            "llm_outputs": react.llm_outputs,
            "num_searches": len(searches),
            "forced_finish": react.forced_finish,
            # Phase 2 analysis (computed whatever the switches): why the question ended, the controller's
            # redirects, and per Search the shown passages, how many new entities they had and what the
            # controller did.
            # Phase 2 分析用（不论开关如何都会计算）：结束原因、控制器的 redirect 次数，以及每次 Search 展示的段落、
            # 其中新实体的个数和控制器的动作。
            "finish_reason": react.finish_reason,
            "num_redirects": react.num_redirects,
            "redirect_successes": react.redirect_successes,
            "search_log": react.search_log,
            # Round 2: prompt tokens of every ReAct call, whether the forced answer had to leave out the last
            # round, and the compression calls (input passage ids, output, tokens, seconds).
            # 第二轮：每次 ReAct 调用的 prompt token 数、强制作答是否不得不去掉最后一轮、压缩调用
            # （输入段落 id、输出、token 数、秒数）。
            "prompt_tokens_per_call": react.prompt_tokens_per_call,
            "forced_prompt_without_last_round": react.forced_prompt_without_last_round,
            "compress_log": react.compress_log,
            **react.usage,
            **{key: round(value, 2) for key, value in timing.items()},
        }
        if args.save_prompts:
            # The prompt of the last LLM call (the Finish, or the forced "Finish[" call); its output is
            # llm_outputs[-1].   最后一次 LLM 调用的 prompt（Finish 那一轮，或强制作答的 "Finish[" 调用）；
            # 它的输出是 llm_outputs[-1]。
            fields["final_prompt"] = react.last_prompt
        # Official: entity recall only when there was a search and the question has qrels; in the summary,
        # questions without it count as 0. "entity_recall" uses the whole merged ranking (no cut-off).
        # 官方做法：只有检索过、且这道题有 qrels 时才算实体召回；汇总时没有的按 0 算。
        # "entity_recall" 用整个合并排序（不截断）。
        gold = qrels.get(q["id"])
        if merged and gold:
            merged_ids = [pid for pid, *_ in merged]
            for k in config.RECALL_KS:
                fields[f"entity_recall@{k}"] = entity_recall_at_k(merged_ids, gold, k)
            fields["entity_recall"] = entity_recall_at_k(merged_ids, gold, None)
        trec_lines = [
            f"{q['id']} Q0 {pid} {rank} {score:.4f} contriever_sq{step}_rank{rank_in_step}\n"
            for rank, (pid, score, step, rank_in_step) in enumerate(merged[: args.eval_k], start=1)
        ]
        step_lines = [
            json.dumps(
                {
                    "query_id": q["id"],
                    "step": n,
                    "search_query": s["search_query"],
                    "ranked": [[pid, round(score, 4)] for pid, score in s["ranked_list"]],
                }
            )
            + "\n"
            for n, s in enumerate(searches, start=1)
        ]
        return {"prediction": prediction, "fields": fields, "trec_lines": trec_lines, "step_lines": step_lines}

    return one_at_a_time(answer), 1


def build_react(args, llm, retriever):
    """
    The ReAct agent with the switches of the command line (also used by the oracle, without a retriever).
    context_limit: vLLM cannot take more than max_model_len tokens; the HF reader has no such limit here.
    按命令行开关构造 ReAct 智能体（Oracle 也用它，不带检索器）。
    context_limit：vLLM 最多接受 max_model_len 个 token；HF 阅读器这里没有这个上限。
    """
    from dra.methods.react import ReAct

    return ReAct(
        llm,
        retriever,
        max_iter=args.max_iter,
        memory=args.memory,
        memory_format=args.memory_format,
        skip_seen=args.skip_seen,
        controller=args.controller,
        stagnation_k=args.stagnation_k,
        redirect_stop=args.redirect_stop,
        compress=args.compress,
        compress_max_new_tokens=args.compress_max_new_tokens,
        max_prompt_tokens=args.max_prompt_tokens,
        context_limit=args.max_model_len if args.backend == "vllm" else None,
    )


def read_qrels_in_order(path):
    """
    {query_id: [relevant passage ids in file order]}; the official Oracle retriever keeps this order
    (data.load_qrels returns sets, without order).
    {题目 id: [按文件顺序的相关段落 id]}；官方 Oracle 检索器保持这个顺序（data.load_qrels 返回集合，没有顺序）。
    """
    qrels = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                qid, _iteration, doc_id, relevance = line.split()
                if int(relevance) > 0 and doc_id not in qrels.setdefault(qid, []):
                    qrels[qid].append(doc_id)
    return qrels


def make_oracle_single(args, llm, queries, logger):
    """
    Oracle in single-retrieval format: the relevant passages (qrels, file order, at most --oracle_max_passages)
    instead of the retrieved ones, in the same official prompt; scored as single retrieval (with the lenient answer).
    单次检索格式的 Oracle：用相关段落（qrels，文件顺序，最多 --oracle_max_passages 个）代替检索结果，放进同样的
    官方 prompt；判分与单次检索相同（含宽松答案）。
    """
    qrels = read_qrels_in_order(args.qrels)
    run = {q["id"]: qrels.get(q["id"], [])[: args.oracle_max_passages] for q in queries}
    answer_batch, batch_size = make_single_retrieval(args, llm, queries, logger, run=run)

    def with_counts(qs):
        outs = answer_batch(qs)
        for q, out in zip(qs, outs, strict=True):
            n_gold = len(qrels.get(q["id"], []))
            out["fields"]["oracle_num_gold"] = n_gold
            out["fields"]["oracle_cut_by_max_passages"] = max(n_gold - args.oracle_max_passages, 0)
        return outs

    return with_counts, batch_size


def make_oracle_react(args, llm, queries, logger):
    """
    Oracle (diagnostic): every question gets its relevant passages (qrels, file order, at most
    --oracle_max_passages) in the Observation of round 1 of the ReAct prompt (ReAct.oracle_inference).
    No index: the passages are read from the corpus by id.
    Oracle（诊断）：每道题的相关段落（qrels，文件顺序，最多 --oracle_max_passages 个）放在 ReAct prompt
    第 1 轮的 Observation 里（ReAct.oracle_inference）。不用索引：按 id 从语料里读段落。
    """
    from dra.methods.react import reasoning_path_for_output

    qrels = read_qrels_in_order(args.qrels)
    gold_of = {q["id"]: qrels.get(q["id"], []) for q in queries}
    needed = {pid for ids in gold_of.values() for pid in ids[: args.oracle_max_passages]}
    id_to_passage = load_passages(args.corpus_path, wanted_ids=needed)
    logger.info("Oracle passages needed: %d, found in the corpus: %d", len(needed), len(id_to_passage))
    react = build_react(args, llm, retriever=None)

    def answer(q):
        gold = gold_of[q["id"]]
        docs = [id_to_passage[pid] for pid in gold[: args.oracle_max_passages] if pid in id_to_passage]
        reasoning_path, prediction = react.oracle_inference(q["question"], docs, generation_temp=args.temperature)
        info = react.oracle_info
        fields = {
            "reasoning_path": reasoning_path_for_output(reasoning_path),
            "llm_outputs": react.llm_outputs,
            "finish_reason": react.finish_reason,
            "forced_finish": react.forced_finish,
            # Relevant passages: all in the qrels, given to the model, left out by --oracle_max_passages, and
            # left out because the prompt did not fit; the action replaced by the forced answer (None = Finish).
            # 相关段落：qrels 里的全部、交给模型的、因 --oracle_max_passages 去掉的、因 prompt 放不下去掉的；
            # 被强制作答替换掉的动作（None = 模型自己 Finish）。
            "oracle_num_gold": len(gold),
            "oracle_given": info["given"],
            "oracle_cut_by_max_passages": max(len(gold) - args.oracle_max_passages, 0),
            "oracle_dropped_for_length": info["dropped_for_length"],
            "oracle_replaced_action": info["replaced_action"],
            "prompt_tokens_per_call": react.prompt_tokens_per_call,
            **react.usage,
        }
        if args.save_prompts:
            fields["final_prompt"] = react.last_prompt
        return {"prediction": prediction, "fields": fields}

    return one_at_a_time(answer), 1


# ---------------------------------------------------------------------------
# Summary / 汇总
# ---------------------------------------------------------------------------


def summarize(records, method, tolerances):
    """
    Scores and counts over all records of the results file (also those of earlier, resumed runs).
    结果文件里所有记录的分数和统计（包括之前被续跑的那些运行写下的记录）。
    """
    # json stores the tolerance keys as strings ("10.0"); turn them back into numbers.
    # json 把容差键存成了字符串（"10.0"）；转回数字。
    scores = [
        {"exact_match": r["exact_match"], "soft_matches": {float(k): v for k, v in r["soft_matches"].items()}}
        for r in records
    ]
    summary = summarize_answer_scores(scores, tolerances)
    n = max(len(records), 1)
    summary["seconds_per_question"] = sum(r["seconds"] for r in records) / n
    if method in ("single_retrieval", "oracle_single"):
        summary["no_answer_tag"] = sum(r["prediction"] is None for r in records)
        summary["hit_max_new_tokens"] = sum(r["hit_max_new_tokens"] for r in records)
        # Lenient answers (records written before this field have none).   宽松答案（此字段之前写的记录没有）。
        lenient = [r for r in records if "exact_match_lenient" in r]
        if lenient:
            summary["lenient"] = summarize_answer_scores(
                [
                    {
                        "exact_match": r["exact_match_lenient"],
                        "soft_matches": {float(k): v for k, v in r["soft_matches_lenient"].items()},
                    }
                    for r in lenient
                ],
                tolerances,
            )
            summary["lenient"]["no_answer"] = sum(r["prediction_lenient"] is None for r in lenient)
        summary["questions_dropped_for_length"] = sum(r.get("passages_dropped_for_length", 0) > 0 for r in records)
        if method == "oracle_single":
            summary["mean_gold_passages"] = sum(r["oracle_num_gold"] for r in records) / n
            summary["mean_passages_given"] = sum(r["num_passages"] for r in records) / n
            summary["questions_cut_by_max_passages"] = sum(r["oracle_cut_by_max_passages"] > 0 for r in records)
    elif method == "oracle_react":
        summary["finish_reasons"] = dict(Counter(r["finish_reason"] for r in records))
        summary["replaced_actions"] = dict(Counter(str(r["oracle_replaced_action"]) for r in records))
        summary["mean_gold_passages"] = sum(r["oracle_num_gold"] for r in records) / n
        summary["mean_passages_given"] = sum(r["oracle_given"] for r in records) / n
        summary["questions_cut_by_max_passages"] = sum(r["oracle_cut_by_max_passages"] > 0 for r in records)
        summary["questions_dropped_for_length"] = sum(r["oracle_dropped_for_length"] > 0 for r in records)
        summary["max_prompt_tokens_seen"] = max((r["prompt_tokens"] for r in records), default=0)
    else:
        summary["forced_finish"] = sum(r["forced_finish"] for r in records)
        summary["mean_num_searches"] = sum(r["num_searches"] for r in records) / n
        summary["mean_llm_calls"] = sum(r["llm_calls"] for r in records) / n
        # Older records have no timing fields; average over those that do.   旧记录没有计时字段；只对有的取平均。
        for key in ("search_seconds", "llm_seconds"):
            timed_records = [r[key] for r in records if key in r]
            if timed_records:
                summary[f"mean_{key}"] = sum(timed_records) / len(timed_records)
        # Phase 2 fields (older records have none).   Phase 2 的字段（旧记录没有）。
        phase2 = [r for r in records if "finish_reason" in r]
        if phase2:
            summary["finish_reasons"] = dict(Counter(r["finish_reason"] for r in phase2))
            summary["mean_redirects"] = sum(r["num_redirects"] for r in phase2) / len(phase2)
            summary["redirect_successes"] = sum(r["redirect_successes"] for r in phase2)
            searches = [s for r in phase2 for s in r["search_log"]]
            if searches:
                # In %, like the other rates.   百分比，与其他比例一致。
                summary["searches_without_new_entity"] = (
                    100 * sum(s["new_entities"] == 0 for s in searches) / len(searches)
                )
        # Round 2 fields (older records have none).   第二轮的字段（旧记录没有）。
        round2 = [r for r in records if "prompt_tokens_per_call" in r]
        if round2:
            summary["max_prompt_tokens_seen"] = max((r["prompt_tokens"] for r in round2), default=0)
            summary["forced_prompt_without_last_round"] = sum(r["forced_prompt_without_last_round"] for r in round2)
            calls = [c for r in round2 for c in r["compress_log"]]
            if calls:
                summary["compress_calls"] = len(calls)
                summary["mean_compress_seconds"] = sum(c["seconds"] for c in calls) / len(calls)
                summary["compress_hit_max_new_tokens"] = sum(bool(c.get("hit_max_new_tokens")) for c in calls)
        # Experiment 1: re-ranking time per Search (part of search_seconds).
        # 实验 1：每次 Search 的重排用时（算在 search_seconds 里）。
        reranked = [x["rerank_seconds"] for r in records for x in r.get("search_log", []) if "rerank_seconds" in x]
        if reranked:
            summary["mean_rerank_seconds_per_search"] = sum(reranked) / len(reranked)
            reads = [x["rerank_read_seconds"] for r in records for x in r["search_log"] if "rerank_read_seconds" in x]
            if reads:
                summary["mean_rerank_read_seconds_per_search"] = sum(reads) / len(reads)
        # Rank fusion: time, and passages per Search that BM25 adds to the dense top eval_k.
        # 排名融合：用时，以及每次 Search 中 BM25 给稠密检索前 eval_k 个新加的段落数。
        fused = [x for r in records for x in r.get("search_log", []) if "fusion_seconds" in x]
        if fused:
            summary["mean_fusion_seconds_per_search"] = sum(x["fusion_seconds"] for x in fused) / len(fused)
            summary["mean_fusion_new_passages_per_search"] = sum(x["fusion_new_passages"] for x in fused) / len(fused)
            shown = [sr for x in fused for sr in x.get("source_ranks", [])]
            if shown:
                # Shown passages that only BM25 found (not in the dense top eval_k), in %.
                # 只有 BM25 找到的展示段落（不在稠密检索前 eval_k 里）占的百分比。
                summary["shown_from_bm25_only"] = 100 * sum(d is None for d, _ in shown) / len(shown)
            summary["bm25_unknown_ids"] = sum(x["bm25_unknown_ids"] for x in fused)
        # Entity recall of the merged ranking in %, questions without it counted as 0 (as in the official code).
        # 合并排序的实体召回（%），没有的题按 0 算（与官方一致）。
        for key in [f"entity_recall@{k}" for k in config.RECALL_KS] + ["entity_recall"]:
            summary[key] = 100 * sum(r.get(key, 0.0) for r in records) / n
    return summary


def main():
    args = parse_args()

    # Start logging (terminal + results/logs/05_generate_answers_<time>.log), record all arguments,
    # and fix the random seed (temperature > 0 makes generation random).
    # 开启日志并记录全部参数；固定随机种子（temperature > 0 时生成带随机性）。
    logger = setup_logging(Path(__file__).stem, config.LOG_DIR)
    log_args(logger, args)
    set_seed(args.seed)

    # 1. Questions, minus the ones already in the results file (resuming); --limit applies to the rest.
    #    题目，去掉结果文件里已有的（续跑）；--limit 作用于剩下的题。
    args.output.parent.mkdir(parents=True, exist_ok=True)
    finished = load_finished(args.output, logger)
    finished_ids = {r["query_id"] for r in finished}
    queries = [q for q in load_queries(args.queries) if q["id"] not in finished_ids][: args.limit]
    logger.info("Already in %s: %d, to do now: %d", args.output, len(finished), len(queries))

    # React run files: drop lines of questions without a results line (see keep_finished_lines).
    # ReAct 的检索排序文件：删掉没有结果行的题（见 keep_finished_lines）。
    trec_path = args.runs_dir / f"{args.output.stem}.trec"
    steps_path = args.runs_dir / f"{args.output.stem}_steps.jsonl"
    if args.method == "react":
        args.runs_dir.mkdir(parents=True, exist_ok=True)
        keep_finished_lines(trec_path, finished_ids, lambda line: line.split()[0])
        keep_finished_lines(steps_path, finished_ids, lambda line: json.loads(line)["query_id"])

    if not queries:
        # Still (re)write the summary: a run can stop after its last results line but before the summary
        # (job 12647063: I/O error when the file was closed). No model is loaded, so this works without a GPU.
        # 仍然（重新）写出汇总：运行可能在写完最后一行结果之后、写汇总之前停止（作业 12647063：关闭文件时
        # I/O 错误）。这里不加载模型，所以没有 GPU 也能运行。
        logger.info("Nothing to do: every question is already in %s; writing the summary", args.output)
        write_summary(args, logger)
        return

    # 2. The reader loads the model onto the GPU(s) (a too-large model fails here).
    #    阅读器把模型加载到 GPU 上（模型太大会在这里报错）。
    logger.info("Loading reader %s (%s, backend %s)", args.model, args.dtype, args.backend)
    if args.backend == "vllm":
        import torch

        from dra.llm_vllm import VLLMReader

        tp = args.tensor_parallel_size or torch.cuda.device_count()
        llm = VLLMReader(
            args.model,
            dtype=args.dtype,
            tensor_parallel_size=tp,
            max_model_len=args.max_model_len,
            gpu_memory_utilization=args.gpu_memory_utilization,
            enforce_eager=args.enforce_eager,
            prefix_caching=args.prefix_caching,
            seed=args.seed,
            swap_space=args.vllm_swap_space,
        )
        logger.info("vLLM ready, tensor parallel over %d GPU(s)", tp)
    else:
        llm = LLM(args.model, dtype=resolve_dtype(args.dtype))
        # Where the weights ended up: number of weight tensors per device, e.g. {"cuda:0": 169, "cuda:1": 170}
        # means the model is split over two GPUs, {"cpu": ...} means no GPU was used.
        # 权重被放在了哪里：每个设备上的权重张量个数，例如 {"cuda:0": 169, "cuda:1": 170} 表示模型分在两块 GPU 上，
        # {"cpu": ...} 表示没有用到 GPU。
        params_per_device = Counter(str(p.device) for p in llm.model.parameters())
        logger.info("Weights per device: %s", dict(params_per_device))

    # 3. The method: answer_batch(questions) -> prediction and fields per question (see the functions above).
    #    方法：answer_batch(题目列表) -> 每题的预测和字段（见上面的函数）。
    if args.method == "single_retrieval":
        answer_batch, batch_size = make_single_retrieval(args, llm, queries, logger)
    elif args.method == "oracle_single":
        answer_batch, batch_size = make_oracle_single(args, llm, queries, logger)
    elif args.method == "oracle_react":
        answer_batch, batch_size = make_oracle_react(args, llm, queries, logger)
    else:
        answer_batch, batch_size = make_react(args, llm, logger)

    # Official scoring function from external/total-recall-qa, so scores match the paper.
    # 官方判分函数（来自 external/total-recall-qa），保证判分与论文一致。
    soft_exact_match = load_official_answer_metric(config.OFFICIAL_GEN_METRICS)
    tolerances = config.SOFT_MATCH_TOLERANCES

    new_records = []
    start = time.time()
    i = 0
    progress = tqdm(total=len(queries), desc="generate")
    # "a" = append: new lines go after the finished ones.   "a" = 追加：新行写在已有的行后面。
    with open(args.output, "a", encoding="utf-8") as f:
        # 4. Answer the questions batch by batch (a batch is one question, except single retrieval with vLLM).
        #    逐批作答（一批就是一道题，只有 vLLM 的单次检索例外）。
        for b in range(0, len(queries), batch_size):
            batch = queries[b : b + batch_size]
            # a. The method answers. The slowest step. With a batch, every question gets the batch's average time.
            #    方法作答。最慢的一步。按批作答时，每题记的是这一批的平均用时。
            batch_start = time.time()
            outs = answer_batch(batch)
            seconds = round((time.time() - batch_start) / len(batch), 2)
            for q, out in zip(batch, outs, strict=True):
                i += 1
                progress.update(1)

                # b. Score against the gold answer, as in the official code:
                #    {"exact_match": bool, "soft_matches": {1.0: bool, 5.0: bool, ..., 90.0: bool}}.
                #    和标准答案对比，与官方一致：
                #    {"exact_match": bool, "soft_matches": {1.0: bool, 5.0: bool, ..., 90.0: bool}}。
                pred = out["prediction"]
                score = score_answer(soft_exact_match, pred, q["answer"], tolerances, decimals=config.ANSWER_DECIMALS)
                # Lenient answer (single retrieval, oracle_single): scored the same way, kept apart.
                # 宽松答案（单次检索、oracle_single）：同样判分，单独存放。
                if "prediction_lenient" in out:
                    lenient = score_answer(
                        soft_exact_match,
                        out["prediction_lenient"],
                        q["answer"],
                        tolerances,
                        decimals=config.ANSWER_DECIMALS,
                    )
                    score["prediction_lenient"] = out["prediction_lenient"]
                    score["exact_match_lenient"] = lenient["exact_match"]
                    score["soft_matches_lenient"] = lenient["soft_matches"]

                # c. React: write this question's rankings first, its results line last. The results line marks
                #    the question as finished; if the job stops in between, resuming removes these lines again.
                #    ReAct：先写这道题的检索排序，最后写结果行。结果行表示这道题已完成；
                #    如果作业在中间停止，续跑时会把这些行删掉。
                if args.method == "react":
                    with open(trec_path, "a", encoding="utf-8") as tf:
                        tf.writelines(out["trec_lines"])
                    with open(steps_path, "a", encoding="utf-8") as sf:
                        sf.writelines(out["step_lines"])

                # d. Write one line for this question. **score unpacks it into "exact_match" and "soft_matches"
                #    keys (json writes the tolerance keys as strings, e.g. "10.0", like the official results);
                #    ensure_ascii=False keeps non-English characters readable; flush() writes to disk immediately,
                #    so finished questions are kept if the run crashes.
                #    写入这道题的一行。**score 展开成 "exact_match"、"soft_matches" 两个键（json 把容差键写成字符串，
                #    如 "10.0"，与官方结果相同）；ensure_ascii=False 让非英文字符保持可读；
                #    flush() 立即写入硬盘，崩溃时已完成的题不会丢失。
                record = {
                    "query_id": q["id"],
                    "question": q["question"],
                    "gold": q["answer"],
                    "prediction": pred,
                    **score,
                    **out["fields"],
                    "seconds": seconds,
                }
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
                f.flush()
                new_records.append(record)

                # e. Log progress every log_every questions, with the average time per question (on the cluster
                #    this tells whether all questions fit in the job's time limit).
                #    每 log_every 题在日志里记一次进度和每题平均耗时（在集群上可以判断作业时间够不够跑完）。
                if i % args.log_every == 0:
                    em = 100 * sum(r["exact_match"] for r in new_records) / i
                    logger.info(
                        "[%d/%d] EM so far (this run): %.2f%%, %.1f s/question",
                        i,
                        len(queries),
                        em,
                        (time.time() - start) / i,
                    )
    progress.close()
    logger.info("Questions answered in this run: %d", len(new_records))

    # 5. Summary over all questions in the results file: average the scores, log them and write them next to it.
    #    汇总结果文件里的所有题：把判分平均，记进日志，并写到逐题结果旁边。
    write_summary(args, logger)


def run_info(args):
    """
    All arguments (paths as strings), the git commit of the repository and the vLLM version (None if missing).
    全部参数（路径转成字符串）、仓库的 git 提交号和 vLLM 版本（没有时为 None）。
    """
    import subprocess
    from importlib.metadata import PackageNotFoundError, version

    try:
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=config.REPO_ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        commit = None
    try:
        vllm_version = version("vllm")
    except PackageNotFoundError:
        vllm_version = None
    arguments = {k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items()}
    return {"arguments": arguments, "git_commit": commit, "vllm_version": vllm_version}


def write_summary(args, logger):
    """
    Summary over all records of the results file, logged and written to <output>_summary.json.
    结果文件里所有记录的汇总，记进日志并写到 <output>_summary.json。
    """
    tolerances = config.SOFT_MATCH_TOLERANCES
    records = load_finished(args.output, logger)
    summary = summarize(records, args.method, tolerances)
    # How this summary was made: every argument, the git commit and the vLLM version, so the results file can
    # be traced back to the exact setup (also in results/logs/).
    # 这份汇总是怎么得到的：全部参数、git 提交号和 vLLM 版本，这样结果文件能追溯到确切的设置（日志里也有）。
    summary["run"] = run_info(args)
    logger.info("Questions in %s: %d", args.output, len(records))
    logger.info("Exact match: %.2f%%", summary["exact_match"])
    for pct in tolerances:
        logger.info("Soft match %4.0f%%: %.2f%%", pct, summary["soft_match"][pct])
    for key, value in summary.items():
        if key not in ("exact_match", "soft_match", "num_queries", "run"):
            logger.info("%s: %s", key, round(value, 4) if isinstance(value, float) else value)

    summary_path = args.output.with_name(args.output.stem + "_summary.json")
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    logger.info("Predictions written to %s, summary to %s", args.output, summary_path)
    if args.method == "react":
        stem = args.output.stem
        logger.info("Rankings in %s and %s", args.runs_dir / f"{stem}.trec", args.runs_dir / f"{stem}_steps.jsonl")


if __name__ == "__main__":
    main()
