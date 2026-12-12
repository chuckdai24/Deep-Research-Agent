"""
Project paths and default hyperparameters.
项目路径与默认超参数。

Every script takes its command-line defaults from here: when moving to another machine or data location,
only this file needs to change (or override the value on the command line).
This file only defines where things are and which settings to use; it does not open or read any file.
所有脚本的命令行参数默认值都从这里读取：换机器或换数据位置时，只需要改这一个文件（或在命令行里用参数覆盖）。
本文件只规定"东西放在哪、用什么设置"，不会打开或读取任何文件。
"""

import os
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths / 路径
# In pathlib, "/" joins path parts (folder / subfolder / file); it is not division.
# pathlib 里的 "/" 是拼接路径（文件夹 / 子文件夹 / 文件），不是除法。
# ---------------------------------------------------------------------------

# Repository root: this file is src/dra/config.py, so go up 3 levels (dra -> src -> repo root).
# 本仓库根目录：本文件在 src/dra/config.py，往上数 3 层（dra -> src -> 仓库根目录）。
REPO_ROOT = Path(__file__).resolve().parents[2]

# Official repository https://github.com/mahta-r/total-recall-qa, as a git submodule under external/
# (dataset, index-building script and official metrics all come from here).
# 官方仓库，以 git submodule 形式放在 external/ 下（数据集、建索引脚本、官方评估指标都从这里来）。
OFFICIAL_REPO = REPO_ROOT / "external" / "total-recall-qa"
INDEX_BUILDER_SCRIPT = OFFICIAL_REPO / "c2_corpus_creation" / "index_builder.py"
OFFICIAL_GEN_METRICS = OFFICIAL_REPO / "c5_task_evaluation" / "metrics" / "generation_eval_metrics.py"

# wiki2 test set: queries (questions + gold answers) and qrels (relevant passages per question).
# wiki2 测试集：queries（问题 + 标准答案）与 qrels（每题的相关段落标注）。
QUERIES_PATH = OFFICIAL_REPO / "dataset" / "TRQA" / "wiki2" / "test" / "queries_wiki2_test.jsonl"
QRELS_PATH = OFFICIAL_REPO / "dataset" / "TRQA" / "wiki2" / "test" / "trec_qrels_wiki2_test.txt"

# wiki2 validation set (1083 questions) and the Phase 2 dev subset: 400 of them, drawn once with a fixed seed
# by scripts/tools/make_dev_subset.py and committed in dev/, so every run uses the same 400 questions.
# wiki2 验证集（1083 题）和 Phase 2 的 dev 子集：用固定种子从中抽一次 400 题（scripts/tools/make_dev_subset.py），
# 提交在 dev/ 里，所以每次运行用的都是同样的 400 题。
VAL_QUERIES_PATH = OFFICIAL_REPO / "dataset" / "TRQA" / "wiki2" / "validation" / "queries_wiki2_val.jsonl"
VAL_QRELS_PATH = OFFICIAL_REPO / "dataset" / "TRQA" / "wiki2" / "validation" / "trec_qrels_wiki2_val.txt"
DEV_DIR = REPO_ROOT / "dev"
DEV_QUERIES_PATH = DEV_DIR / "queries_wiki2_dev400.jsonl"
DEV_QRELS_PATH = DEV_DIR / "trec_qrels_wiki2_dev400.txt"
DEV_SIZE = 400
DEV_SEED = 42

# Data directory for large files (corpus and index, tens of GB), not tracked by git.
# Default: data/ inside the repo. If the data is elsewhere, set the environment variable TRQA_DATA_DIR
# to point there instead of copying it.
# 数据目录：语料、索引等大文件（几十 GB），不进 git。
# 默认是仓库内的 data/；如果数据已在别处，设置环境变量 TRQA_DATA_DIR 指过去即可，不用拷贝。
DATA_DIR = Path(os.environ.get("TRQA_DATA_DIR", REPO_ROOT / "data"))

# Partial Wikipedia corpus (~5.91M passages), one {"id", "title", "section", "contents"} record per line
# (original format, as written by step 1). Files in the older {"id", "contents": "title\ncontents"} format also work.
# On csedu the course already provides it (use --corpus_path):
#   /vol/csedu-nobackup/course/I00041_informationretrieval/shared/trqa/data/shared/
#   corpus_wikipedia_en-20251001_rewritten_partial.jsonl
# 部分维基语料（约 591 万段落），每行一条 {"id", "title", "section", "contents"} 记录（原始格式，由步骤 1 写出）。
# 旧格式 {"id", "contents": "标题\n正文"} 的文件也能用。
# csedu 上课程已经提供了这个语料（见上面的路径，用 --corpus_path 指定）。
CORPUS_PATH = DATA_DIR / "wiki_partial_corpus.jsonl"

# Contriever + FAISS Flat index (built by step 2).
# Contriever + FAISS Flat 索引（由步骤 2 生成）。
INDEX_DIR = DATA_DIR / "my_indices" / "contriever_test"
INDEX_PATH = INDEX_DIR / "contriever_Flat.index"
# Cache of the index position -> passage id table: built from the corpus the first time (~15 s), read directly after.
# 索引位置 -> 段落 id 映射表的缓存：第一次从语料生成（约 15 秒），之后直接读取。
PASSAGE_IDS_CACHE = INDEX_DIR / "passage_ids.txt"
# Cache of the byte position of every corpus line (data.CorpusReader, used by ReAct): built the first time
# by scanning the corpus, read directly after (~47 MB).
# 语料每一行字节位置的缓存（data.CorpusReader，ReAct 用）：第一次扫描语料生成，之后直接读取（约 47 MB）。
LINE_OFFSETS_CACHE = INDEX_DIR / "corpus_line_offsets.npy"

# Experiment outputs of this repository that are shared via git (evaluation, generated answers, logs).
# 本仓库通过 git 共享的实验输出（评估结果、生成答案、日志）。
OUTPUT_DIR = REPO_ROOT / "results"
# Intermediate data produced while running (TREC run files, ~70 MB each): not tracked by git.
# 运行过程中产生的中间数据（TREC run 文件，每个约 70 MB）：不进 git。
RUNS_DIR = REPO_ROOT / "runs"
# Retrieval results: written by step 3, read by steps 4 and 5.
# 检索结果：步骤 3 写入，步骤 4、5 读取。
DEFAULT_RUN_FILE = RUNS_DIR / "contriever_wiki2_test.trec"
# Run logs: every script run writes one timestamped log file here.
# 运行日志：每次运行脚本在这里生成一个带时间戳的日志文件。
LOG_DIR = OUTPUT_DIR / "logs"

# ---------------------------------------------------------------------------
# Models and hyperparameters / 模型与超参数
# ---------------------------------------------------------------------------

# Retriever: must be the model the index was built with (the official index_builder maps "contriever" to it).
# 检索器：必须与建索引时用的模型一致（官方 index_builder 中 contriever 对应此模型）。
RETRIEVER_MODEL = "facebook/contriever-msmarco"
# Max tokens per PASSAGE when building the index (step 2), same as the official index_builder.py.
# 建索引（步骤 2）时每个【段落】最多取多少 token，与官方 index_builder.py 一致。
MAX_LENGTH = 512

# Query encoding at retrieval time (step 3), same as the official run_evalution.py lines 1302-1305:
# questions are cut to 64 tokens, encoded in half precision (fp16, GPU only), 512 per batch.
# 检索（步骤 3）时编码【问题】的设置，与官方 run_evalution.py 第 1302-1305 行一致：
# 问题最多 64 个 token，用半精度（fp16，仅 GPU）编码，每批 512 个。
QUERY_MAX_LENGTH = 64
QUERY_USE_FP16 = True
QUERY_BATCH_SIZE = 512

# Retrieval depth: the largest k needed for R@k; the cut-offs match Table 4.
# 检索深度：评估 R@k 需要的最大 k；各个 k 与 Table 4 一致。
RETRIEVAL_K = 1000
RECALL_KS = (3, 10, 100, 1000)

# Reader (the LLM that writes the answers): Qwen2.5-7B-Instruct in Table 8 and in the official run_evalution.py.
# For local debugging with too little GPU memory, use --model Qwen/Qwen2.5-1.5B-Instruct.
# 阅读器（生成答案的 LLM）：论文 Table 8 与官方 run_evalution.py 默认都是 Qwen2.5-7B-Instruct。
# 本地显存不够时可临时用 --model Qwen/Qwen2.5-1.5B-Instruct 调试。
READER_MODEL = "Qwen/Qwen2.5-7B-Instruct"
# Passages put into the prompt (Table 8: K=50; the official code's default is 3).
# 放进 prompt 的段落数（论文 Table 8：K=50；官方代码默认值是 3）。
READER_TOPK = 50
# Max tokens the model may write: same as the official llm_generator.py line 72 (max_new_tokens=1024),
# leaving room for the <think> reasoning so the answer is not cut off.
# 模型最多写多少 token：与官方 llm_generator.py 第 72 行一致，给 <think> 推理留足长度，避免答案还没写出就被截断。
MAX_NEW_TOKENS = 1024
# Sampling temperature, same as generation_temp=0.7 in the official SingleRetrieval.inference.
# 采样温度，与官方 SingleRetrieval.inference 的 generation_temp=0.7 一致。
TEMPERATURE = 0.7
# Number format of the reader's weights. The official code uses bfloat16; the RTX 2080 Ti on csedu
# does not support it, so jobs there pass --dtype float16.
# 阅读器权重的数值格式。官方用 bfloat16；csedu 上的 RTX 2080 Ti 不支持，所以那里的作业传 --dtype float16。
READER_DTYPE = "bfloat16"

# vLLM backend (script 05 --backend vllm, see llm_vllm.py). Tested on 2x RTX 2080 Ti (job 12626664).
# max_model_len: prompt + output tokens; the longest single-retrieval prompt is 11,515 tokens, plus 1024 output.
# gpu_memory_utilization: share of each GPU's memory vLLM may take (weights + KV cache).
# batch_size: single retrieval only, questions handed to vLLM in one call.
# vLLM 后端（脚本 05 --backend vllm，见 llm_vllm.py）。已在 2 块 RTX 2080 Ti 上测试（作业 12626664）。
# max_model_len：prompt + 输出的 token 数；最长的单次检索 prompt 是 11,515 token，加上 1024 输出。
# gpu_memory_utilization：vLLM 可以占用每块 GPU 显存的比例（权重 + KV cache）。
# batch_size：仅单次检索，一次交给 vLLM 的题数。
VLLM_MAX_MODEL_LEN = 12800
VLLM_GPU_MEMORY_UTILIZATION = 0.90
VLLM_BATCH_SIZE = 64

# ReAct, same as the official run_evalution.py defaults: at most 20 rounds (--max_iter; its help text says 10,
# but the value is 20), and the top 3 passages of every Search go into the prompt (--retrieval_topk).
# Every Search also retrieves RETRIEVAL_K (1000) passages for retrieval evaluation (--retrieval_eval_ks).
# ReAct，与官方 run_evalution.py 的默认值相同：最多 20 轮（--max_iter；帮助文字写的是 10，实际值是 20），
# 每次 Search 的前 3 个段落放进 prompt（--retrieval_topk）。每次 Search 还会检索 RETRIEVAL_K（1000）个段落，
# 用于检索评估（--retrieval_eval_ks）。
REACT_MAX_ITER = 20
REACT_TOPK = 3
# Phase 2 controller: Search steps in a row without a new entity before a redirect (05 --stagnation_k).
# Phase 2 控制器：连续多少次 Search 没有新实体就 redirect（05 --stagnation_k）。
REACT_STAGNATION_K = 2
# Phase 2 round 2 (docs/phase2_experiment_plan.md, local): every round-2 run forces the answer when a prompt is
# longer than ROUND2_MAX_PROMPT_TOKENS (05 --max_prompt_tokens; cluster/phase2_submit.sh passes it), leaving room
# below VLLM_MAX_MODEL_LEN for one more round (a Thought of up to 1024 tokens and an Observation).
# A compression call writes at most COMPRESS_MAX_NEW_TOKENS (05 --compress_max_new_tokens).
# The oracle gives at most ORACLE_MAX_PASSAGES relevant passages, as the official Oracle retriever with top-k 50.
# Phase 2 第二轮：每个第二轮的运行在 prompt 超过 ROUND2_MAX_PROMPT_TOKENS 时强制作答（05 --max_prompt_tokens；
# 由 cluster/phase2_submit.sh 传入），在 VLLM_MAX_MODEL_LEN 之下给再一轮（最长 1024 token 的 Thought 和一个
# Observation）留出位置。每次压缩调用最多写 COMPRESS_MAX_NEW_TOKENS 个 token（05 --compress_max_new_tokens）。
# Oracle 最多给 ORACLE_MAX_PASSAGES 个相关段落，与官方 Oracle 检索器 top-k 50 时相同。
ROUND2_MAX_PROMPT_TOKENS = 11000
COMPRESS_MAX_NEW_TOKENS = 512
ORACLE_MAX_PASSAGES = 50

# Answer scoring, same as the official run_evalution.py (line 331 and soft_exact_match(decimals=3)):
# exact match plus soft match at these tolerances (%). Table 8 reports 10/20/50/90.
# 答案判分，与官方 run_evalution.py 一致（第 331 行，以及 soft_exact_match(decimals=3)）：
# exact match，加上以下容差（%）的 soft match。Table 8 报告其中的 10/20/50/90。
SOFT_MATCH_TOLERANCES = (1.0, 5.0, 10.0, 20.0, 50.0, 90.0)
ANSWER_DECIMALS = 3

# Random seed: with temperature > 0 generation is random, so the seed must be fixed to reproduce results
# (same default as the official run_evalution.py).
# 随机种子：temperature > 0 时生成带随机性，固定种子才能复现（与官方 run_evalution.py 默认值一致）。
SEED = 42
# Phase 2 round 2, experiment 1: cross-encoder re-ranking of every Search's top RERANK_DEPTH dense results
# (05 --reranker, --rerank_depth). Same settings as the offline simulation (scripts/analysis/simulate_rerank.py, jobs
# 12665721 / 12665722), where MiniLM-L-6 was chosen.
# Phase 2 第二轮实验 1：用交叉编码器给每次 Search 稠密检索的前 RERANK_DEPTH 个结果重排（05 --reranker、
# --rerank_depth）。设置与离线模拟相同（scripts/analysis/simulate_rerank.py，作业 12665721 / 12665722），
# 在那里选定了 MiniLM-L-6。
RERANKER_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"
RERANK_DEPTH = 1000
RERANK_MAX_LENGTH = 256
RERANK_BATCH_SIZE = 128
