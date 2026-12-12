# Group 18 — Deep Research Agents on Total Recall QA

[English](#english) | [中文](#中文)

---

## English

Course project for Information Retrieval (NWI-I00041, Radboud University), based on
[Total Recall QA](https://github.com/mahta-r/total-recall-qa) (TRQA).

| | |
|---|---|
| Dataset | TRQA **Wiki2**, test split (1258 queries) |
| Corpus | Partial Wikipedia corpus (5,910,177 passages) |
| Retriever | Contriever (`facebook/contriever-msmarco`) |
| Reader | Qwen2.5-7B-Instruct, top-50 passages |

### Status

| Step | Description | Status |
|---|---|---|
| 1.1 | Retrieval reproduction (Table 4: R@3/10/100/1000) | Done |
| 1.2 | Single retrieval + reader, and one DRA (Table 8: EM, SM 10/20/50/90%) | Done (single retrieval and ReAct) |
| 2 | Own DRA method (switches for ReAct, see [Phase 2](#phase-2)) | Test-set runs done (3 configurations) |

### Results

**Step 1.1** — Contriever on Wiki2 test, entity-level recall (%):

| Run | Corpus | Index | R@3 | R@10 | R@100 | R@1000 |
|---|---|---|---|---|---|---|
| Paper, Table 4 | full | — | 0.80 | 2.32 | 8.65 | 26.82 |
| Ours, csedu | partial | official (HF `mahtaa/trqa_experiments`) | 0.93 | 2.18 | 8.39 | 26.30 |

**Step 1.2** — Qwen2.5-7B-Instruct reader on Wiki2 test, partial corpus (%). Single retrieval: one search,
top-50 passages in the prompt. ReAct: the model searches while it reasons, top-3 passages per Search step.

| Method | Run | Retriever | Reader dtype | EM | SM1% | SM5% | SM10% | SM20% | SM50% | SM90% |
|---|---|---|---|---|---|---|---|---|---|---|
| Single retrieval | Paper, Table 8 | E5 | bf16 | 3.42 | – | – | 7.00 | 8.82 | 14.47 | 24.32 |
| Single retrieval | Ours, csedu, HF | Contriever | fp16 | 2.07 | 3.74 | 4.53 | 5.09 | 6.20 | 11.13 | 18.52 |
| Single retrieval | Ours, csedu, vLLM | Contriever | fp16 | 2.31 | 4.61 | 5.64 | 5.96 | 6.76 | 10.25 | 17.17 |
| ReAct | Paper, Table 8 | E5 | bf16 | 4.53 | – | – | 15.58 | 17.01 | 24.32 | 38.79 |
| ReAct | Ours, csedu, HF | Contriever | fp16 | 4.29 | 9.06 | 12.64 | 13.28 | 14.31 | 19.24 | 29.33 |
| ReAct | Ours, csedu, vLLM | Contriever | fp16 | 3.90 | 9.70 | 13.59 | 13.99 | 14.71 | 19.16 | 30.21 |

Ours, all runs: 1258 queries, 2× RTX 2080 Ti, temperature 0.7, one run each. HF = HuggingFace transformers
(`--backend hf`, model split over the 2 GPUs); vLLM = vLLM 0.10.1.1 (`--backend vllm`, tensor parallel over the
2 GPUs). Model, prompts, retriever and settings are the same; the sampled outputs differ because vLLM uses its own
random number generator.

| Run | Details |
|---|---|
| Single retrieval, HF (job 12325041) | 581 outputs without an `<answer>` tag (scored as wrong, as in the official code); 1 output cut off at `max_new_tokens=1024`; 3.3 s per query |
| Single retrieval, vLLM (job 12627043) | 625 outputs without an `<answer>` tag; 1 output cut off; 64 queries per batch; 1.57 s per query; the full run took 39 min |
| ReAct, HF (job 12432387) | 2.67 searches and 4.59 LLM calls per query on average; 6 queries finished without searching; 0 forced finishes (20-step limit); 23.0 s per query; the full run took 8 h 08 min |
| ReAct, vLLM (job 12642650) | 3.12 searches and 5.25 LLM calls per query on average; 3 queries finished without searching; 5 forced finishes; 15.0 s per query (retrieval 2.4 s, LLM 12.7 s); the full run took 5 h 44 min |

Entity-level recall (%) of the passages retrieved by ReAct. The rankings of all Search steps of a query are
merged by rank (rank 1 of every step, then rank 2, ...; duplicates skipped), as in the official
`_interleave_rank_lists_with_dedup`; queries without a search count as 0. "All" is recall over the whole merged list.

| Run | R@3 | R@10 | R@100 | R@1000 | All |
|---|---|---|---|---|---|
| ReAct, ours, csedu, HF | 1.05 | 2.68 | 11.39 | 33.77 | 39.85 |
| ReAct, ours, csedu, vLLM | 1.10 | 2.87 | 11.69 | 34.59 | 41.11 |

### Phase 2

Three switches of script 05 for `--method react`. With all switches off the prompts are exactly those of
Phase 1 (checked by a unit test), so the baseline is the Phase 1 ReAct vLLM run (job 12642650).

| Switch | What it changes |
|---|---|
| `--memory` | Adds the sentence "Memory lists the documents that have already been shown." to the instruction and, at the end of every prompt, a `Memory:` block with every passage shown so far for this question, grouped by entity (`- <title>: <passage id>, <passage id>`). The block is rebuilt for every LLM call. |
| `--skip_seen passage` | A Search shows the top-3 passages that were not shown before for this question, instead of the top-3. The ranking of 1000 passages used for entity recall is unchanged. |
| `--controller redirect` | Counts Search steps in a row whose shown passages contain no new entity (Lookup steps are not counted). After `--stagnation_k` such steps (default 2) the redirect text (`REACT_REDIRECT` in `src/dra/prompts.py`) is added once to the next prompt. If the next Search again has no new entity, the agent stops and is forced to answer; if it has one, the count starts again. |

Configurations: `memory` = `--memory`; `memory_skip` = `--memory --skip_seen passage`;
`memory_skip_redirect` = `--memory --skip_seen passage --controller redirect`.

Results on Wiki2 test (%), Qwen2.5-7B-Instruct fp16, vLLM, Contriever, 1258 queries, one run each:

| Configuration | EM | SM1% | SM5% | SM10% | SM20% | SM50% | SM90% |
|---|---|---|---|---|---|---|---|
| Baseline (Phase 1 ReAct, vLLM) | 3.90 | 9.70 | 13.59 | 13.99 | 14.71 | 19.16 | 30.21 |
| memory | 4.69 | 9.86 | 13.28 | 13.99 | 15.10 | 18.36 | 29.17 |
| memory_skip | 4.45 | 10.49 | 14.23 | 15.18 | 16.61 | 21.14 | 31.32 |
| memory_skip_redirect | 4.21 | 9.54 | 13.59 | 13.99 | 15.18 | 19.55 | 29.89 |

| Configuration | Searches per query | Forced finishes | Redirects (followed by a new entity) | Searches without a new entity (%) | R@3 | R@10 | R@100 | R@1000 | All |
|---|---|---|---|---|---|---|---|---|---|
| Baseline | 3.12 | 5 | – | 26.98 | 1.10 | 2.87 | 11.69 | 34.59 | 41.11 |
| memory | 2.61 | 3 | – | 22.17 | 1.02 | 2.69 | 11.01 | 33.43 | 39.46 |
| memory_skip | 2.58 | 4 | – | 3.54 | 1.05 | 2.88 | 11.37 | 33.80 | 40.12 |
| memory_skip_redirect | 2.62 | 3 (2 at the 20-step limit, 1 by the controller) | 8 (7) | 4.65 | 0.96 | 2.76 | 11.64 | 34.04 | 40.30 |

R@k: entity-level recall of the merged ranking, as in the Step 1.2 recall table. "Searches without a new entity" is
over all Search steps; for the baseline it was computed by `scripts/analysis/compare_runs.py` from the passage ids in the results file (the Phase 1 code does not record it).

| Run | Details |
|---|---|
| memory (job 12644520) | 13.7 s per query (retrieval 2.0 s, LLM 11.6 s); 4.91 LLM calls per query; the job took 5 h 06 min; peak memory about 20.5 GB |
| memory_skip (job 12644521) | 13.5 s per query (retrieval 1.9 s, LLM 11.6 s); 4.87 LLM calls per query; the job took 5 h 05 min; peak memory about 20.2 GB |
| memory_skip_redirect (jobs 12644522, 12647063) | 13.6 s per query (retrieval 2.1 s, LLM 11.5 s); 4.84 LLM calls per query; the first job took 5 h 33 min; peak memory about 20.2 GB. The first job answered all 1258 queries but stopped with `OSError: [Errno 5] Input/output error` when the results file was closed, so the last query was not saved; the second job answered that query and stopped with the same error after saving it. The summary was then written from the 1258 saved records by running script 05 again on the login node (nothing left to answer) |

`scripts/analysis/compare_runs.py` compares two results files question by question (counts, an exact McNemar test for EM
and each SM tolerance, the searches of each question) and writes a Markdown report and a CSV file.

Exact two-sided McNemar test, per metric, on the questions answered correctly by only one of the two runs
(p-values, not corrected for multiple comparisons; counts in `results/cluster_test1258/phase2_round1/*/*_mcnemar.md`, section 2):

| Comparison | EM | SM1% | SM5% | SM10% | SM20% | SM50% | SM90% |
|---|---|---|---|---|---|---|---|
| Baseline vs memory | 0.1641 | 0.9063 | 0.7376 | 1.0000 | 0.6965 | 0.4655 | 0.4818 |
| Baseline vs memory_skip | 0.4011 | 0.3082 | 0.4340 | 0.1193 | 0.0197 | 0.0474 | 0.4515 |
| Baseline vs memory_skip_redirect | 0.6177 | 0.9050 | 1.0000 | 1.0000 | 0.5900 | 0.7433 | 0.8592 |
| memory_skip vs memory_skip_redirect | 0.7608 | 0.1945 | 0.4222 | 0.1239 | 0.0886 | 0.1328 | 0.3215 |

### Quick start (csedu cluster)

```bash
# Once, on the login node
git clone --recurse-submodules https://github.com/diegoruedaa/group18-project.git ~/group18-project
cd ~/group18-project
bash cluster/setup.sh                       # venv, dependencies, Contriever, official index (18 GB), Qwen2.5-7B (15 GB)

# Step 1.1 (runs scripts 03 + 04 on a GPU node)
sbatch cluster/step1_1_retrieval.sbatch
squeue -u $USER                             # PD = waiting, R = running
cat results/eval_official/retrieval_summary.json

# Step 1.2 (runs script 05 on 2 GPUs; needs the Step 1.1 run file)
sbatch --time=01:00:00 cluster/step1_2_single_retrieval.sbatch --limit 5   # test run
sbatch cluster/step1_2_single_retrieval.sbatch                             # all queries
cat results/generation/single_retrieval_qwen7b_fp16_summary.json

# Step 1.2 ReAct (script 05 --method react on 2 GPUs; loads the index itself, no run file needed)
sbatch --time=01:00:00 cluster/step1_2_react.sbatch --limit 3 --output results/generation/react_test.jsonl
sbatch cluster/step1_2_react.sbatch                                         # all queries
cat results/generation/react_qwen7b_fp16_summary.json

# vLLM backend (separate venv, once: bash cluster/setup_vllm.sh); output names get the suffix _vllm
sbatch cluster/step1_2_single_retrieval.sbatch --backend vllm
sbatch --qos=csedu-large --mem=60G cluster/step1_2_react.sbatch --backend vllm   # needs more memory, see below

# Phase 2 (vLLM, csedu-large, one job per configuration; MEM=40G overrides the default 60G per job)
bash cluster/phase2_submit.sh smoke         # 3 dev questions per configuration
bash cluster/phase2_submit.sh test          # 1258 test questions, configurations memory / memory_skip / memory_skip_redirect
cat results/generation/phase2/test_memory_summary.json
python scripts/analysis/compare_runs.py --a results/generation/react_qwen7b_fp16_vllm.jsonl --name_a baseline \
    --b results/generation/phase2/test_memory.jsonl --name_b memory --out results/analysis/baseline_vs_memory
```

Script 05 resumes like the official code: questions already in the output file are skipped, so a stopped job
can be submitted again with the same command. When every question is already in the output file, script 05 only
writes the summary again (no model is loaded). `--save_prompts` also saves the prompt of each question's last
LLM call (field `final_prompt`).

`setup.sh` is safe to re-run; finished steps are skipped and an interrupted download resumes.
Optionally add `source ~/group18-project/cluster/env.sh` to `~/.bashrc` to load the environment at login.

### Cluster configuration

All paths are defined in `cluster/env.sh` and derived from `$USER`, so the scripts work unchanged for every
group member. Home is limited to 10 GB; everything large is stored on the course volume.

| Variable | Default | Content |
|---|---|---|
| `MYDATA` | `/vol/csedu-nobackup/course/I00041_informationretrieval/users/$USER` | Personal data folder |
| `HF_HOME` | `$MYDATA/hf_cache` | HuggingFace model cache |
| `PIP_CACHE_DIR` | `$MYDATA/pip_cache` | pip download cache |
| `TRQA_CONTRIEVER_INDEX` | `$MYDATA/trqa_experiments/indices/wiki_partial/contriever_partial/contriever_Flat.index` | Official index (18 GB, fixed HF revision) |
| `TRQA_CORPUS` | `$COURSE/shared/trqa/data/shared/corpus_wikipedia_en-20251001_rewritten_partial.jsonl` | Course copy of the corpus (read-only) |

The venv is `$MYDATA/venv`; the passage id table created by the first run of 03 is `$MYDATA/passage_ids_official.txt`.
To use other locations, export the variable before running `setup.sh` or sourcing `env.sh`
(e.g. `export TRQA_CONTRIEVER_INDEX=/path/to/existing.index` skips the download).

**SLURM limits.** Account `csedui00041`, partition `csedu`. Each QOS caps the resources of a single job:

| QOS | Max per job | Max time |
|---|---|---|
| `csedu-small` | 1 GPU, 6 CPUs, 15 GB | 4 h |
| `csedu-normal` | 2 GPUs, 12 CPUs, 31 GB | 12 h |
| `csedu-large` | — | 2 days |

Step 03 loads the full index into memory (about 21 GB in total), so the Step 1.1 job uses `csedu-normal` with 30 GB.
ReAct with vLLM needs more: with the 30 GB limit each search took about 16 s instead of 1.3 s (job 12640782);
with `--qos=csedu-large --mem=60G` it took 1.3 s (job 12642603). The full run (job 12642650) peaked at about 20 GB.
`csedu-large` also limits all running jobs of the QOS together, for all users: 83 GB memory, 5 GPUs, 32 CPUs
(`sacctmgr show qos csedu-large`). With 60 GB per job, only one such job runs at a time; waiting jobs show the
reason `QOSGrpMemLimit`.
Jobs run with `HF_HUB_OFFLINE=1`; models must be downloaded on the login node first.

### Running locally

```bash
git clone --recurse-submodules https://github.com/diegoruedaa/group18-project.git
pip install -e ".[dev]"
export TRQA_DATA_DIR=/path/to/data          # folder with the corpus and index, default: ./data

python scripts/01_prepare_corpus.py         # download the corpus (not needed on csedu)
python scripts/02_build_index.py            # build the index, several hours (not needed on csedu)
python scripts/03_retrieve.py               # top-1000 per query -> runs/*.trec
python scripts/04_evaluate_retrieval.py     # entity-level R@k -> results/eval/
python scripts/05_generate_answers.py       # reader + scoring -> results/generation/
python scripts/05_generate_answers.py --method react   # ReAct, searches while running
```

Every script supports `-h`. Defaults are in `src/dra/config.py`; every run writes a log to `results/logs/` (not committed; logs kept for the report are in
`results/cluster_test1258/run_logs/`).

### Repository layout

```
├── src/dra/                 Library code (installed as package `dra`)
│   ├── config.py            Paths and default hyperparameters
│   ├── data.py              Queries, qrels, corpus, TREC run files
│   ├── retrieval/           Contriever, BM25 (rank fusion), cross-encoder re-ranker
│   ├── evaluation.py        Entity-level Recall@k, official answer metric
│   ├── prompts.py           Prompt templates (official ones, plus the Phase 2 additions)
│   ├── llm.py, llm_vllm.py  Reader: Hugging Face and vLLM backends
│   └── methods/             One module per QA method (single_retrieval.py, react.py)
├── scripts/01–05            One entry point per pipeline step
├── scripts/analysis/        Analysis of the results (bottleneck_table, analysis_tables, compare_runs, ...)
├── scripts/tools/           One-off tools (make_dev_subset, vllm_test)
├── dev/                     Dev subset: 400 Wiki2 validation questions and their qrels
├── cluster/                 csedu cluster: environment, setup, SLURM job scripts, Phase 2 configurations
├── cloud/                   AutoDL: setup and the runner for the Phase 2 dev runs
├── tests/                   Unit tests (no corpus, index or GPU needed)
├── external/total-recall-qa Official repository (git submodule, not modified)
├── runs/                    Retrieval run files (intermediate, not tracked by git)
├── results/                 Curated results (tracked by git); jobs write raw outputs to results/generation/,
│   │                        results/logs/ etc., which are not tracked: copy a finished run here
│   ├── cluster_test1258/    Test set (1258 questions), cluster runs used in the report
│   └── autodl_dev400/       Dev set (400 questions), AutoDL runs, one folder per report group
└── report/                  Everything for the paper
    ├── scripts/             report_data.py (every number and generated table), figure scripts
    ├── report_data.md       All numbers of the report with their source files (generated)
    ├── tables/, figures/    LaTeX tables and figures
    └── sections/            Draft LaTeX sections
```

Steps exchange data through files in `runs/` and `results/` (retrieval results are TREC run files in `runs/`),
so later steps can be changed and re-run without repeating retrieval.

### Consistency with the official implementation

- Index, query encoding (max length 64, fp16, no prefix), mean pooling and L2 normalisation follow the official code.
- Entity-level Recall@k follows the official `extract_entity_id` / `entity_recall_at_k`.
- System prompt, `<information>` template and passage format match the official `SingleRetrieval`.
- Answers are scored with the official `soft_exact_match`: EM and SM at 1/5/10/20/50/90%, `decimals=3`, as in `run_evalution.py`.
- The reader runs in fp16 on csedu (`--dtype float16`, split over 2 GPUs); the official setting is bf16, which the RTX 2080 Ti does not support.
- As in the official `get_answer`, only the `<answer>` tag is parsed; an output without it has no answer and is scored as wrong.
- ReAct follows the official `ReAct_Model`: same instruction and 6 examples, stop strings, action parsing, 20-step limit,
  forced finish, top-3 passages per step out of 1000 retrieved; a unit test runs the official class and ours on the same
  model outputs and compares every call.
- The Phase 2 switches are off by default. Lookup is kept as in the official code (with this corpus the official
  Lookup finds no sentences: all 878 Lookups in Phase 1 returned "No more results.").

### Development

```bash
pytest                  # unit tests, ~10 s
ruff format .           # format
ruff check . --fix      # lint
```

Run all three before committing. Settings are in `pyproject.toml`.

---

## 中文

信息检索课程（NWI-I00041，Radboud University）项目，基于
[Total Recall QA](https://github.com/mahta-r/total-recall-qa)（TRQA）。

| | |
|---|---|
| 数据集 | TRQA **Wiki2** 测试集（1258 题） |
| 语料 | partial 维基语料（5,910,177 个段落） |
| 检索模型 | Contriever（`facebook/contriever-msmarco`） |
| 阅读器 | Qwen2.5-7B-Instruct，Top-50 段落 |

### 进度

| 步骤 | 内容 | 状态 |
|---|---|---|
| 1.1 | 检索复现（Table 4：R@3/10/100/1000） | 完成 |
| 1.2 | 单次检索 + 阅读器，以及一种 DRA（Table 8：EM、SM 10/20/50/90%） | 完成（单次检索和 ReAct） |
| 2 | 自己的 DRA 方法（ReAct 的开关，见 [Phase 2](#phase-2-1)） | 测试集运行完成（3 个配置） |

### 结果

**Step 1.1**：Contriever，Wiki2 测试集，实体级召回（%）：

| 运行 | 语料 | 索引 | R@3 | R@10 | R@100 | R@1000 |
|---|---|---|---|---|---|---|
| 论文 Table 4 | 完整 | — | 0.80 | 2.32 | 8.65 | 26.82 |
| 本组，csedu | partial | 官方（HF `mahtaa/trqa_experiments`） | 0.93 | 2.18 | 8.39 | 26.30 |

**Step 1.2**：阅读器 Qwen2.5-7B-Instruct，Wiki2 测试集，partial 语料（%）。单次检索：检索一次，
Top-50 段落放进 prompt。ReAct：模型边推理边检索，每个 Search 步骤给 Top-3 段落。

| 方法 | 运行 | 检索模型 | 阅读器精度 | EM | SM1% | SM5% | SM10% | SM20% | SM50% | SM90% |
|---|---|---|---|---|---|---|---|---|---|---|
| 单次检索 | 论文 Table 8 | E5 | bf16 | 3.42 | – | – | 7.00 | 8.82 | 14.47 | 24.32 |
| 单次检索 | 本组，csedu，HF | Contriever | fp16 | 2.07 | 3.74 | 4.53 | 5.09 | 6.20 | 11.13 | 18.52 |
| 单次检索 | 本组，csedu，vLLM | Contriever | fp16 | 2.31 | 4.61 | 5.64 | 5.96 | 6.76 | 10.25 | 17.17 |
| ReAct | 论文 Table 8 | E5 | bf16 | 4.53 | – | – | 15.58 | 17.01 | 24.32 | 38.79 |
| ReAct | 本组，csedu，HF | Contriever | fp16 | 4.29 | 9.06 | 12.64 | 13.28 | 14.31 | 19.24 | 29.33 |
| ReAct | 本组，csedu，vLLM | Contriever | fp16 | 3.90 | 9.70 | 13.59 | 13.99 | 14.71 | 19.16 | 30.21 |

本组（所有运行相同）：1258 题，2 块 RTX 2080 Ti，温度 0.7，各运行一次。HF = HuggingFace transformers
（`--backend hf`，模型分在 2 块 GPU 上）；vLLM = vLLM 0.10.1.1（`--backend vllm`，在 2 块 GPU 上张量并行）。
模型、prompt、检索器和各项设置相同；因为 vLLM 用自己的随机数生成器，采样出的输出不同。

| 运行 | 细节 |
|---|---|
| 单次检索，HF（作业 12325041） | 581 题输出中没有 `<answer>` 标签（与官方代码一致，按答错计）；1 题达到 `max_new_tokens=1024` 被截断；每题 3.3 秒 |
| 单次检索，vLLM（作业 12627043） | 625 题没有 `<answer>` 标签；1 题被截断；每批 64 题；每题 1.57 秒；全量用时 39 分钟 |
| ReAct，HF（作业 12432387） | 平均每题检索 2.67 次、调用 LLM 4.59 次；6 题没有检索就结束；0 题强制作答（20 步上限）；每题 23.0 秒；全量用时 8 小时 08 分 |
| ReAct，vLLM（作业 12642650） | 平均每题检索 3.12 次、调用 LLM 5.25 次；3 题没有检索就结束；5 题强制作答；每题 15.0 秒（检索 2.4 秒、LLM 12.7 秒）；全量用时 5 小时 44 分 |

ReAct 检索到的段落的实体级召回（%）。每题所有 Search 步骤的排名按名次交错合并（各步第 1 名，再各步第 2 名……；
重复的跳过），与官方 `_interleave_rank_lists_with_dedup` 一致；没有检索的题按 0 计。"全部"是合并列表全部结果上的召回。

| 运行 | R@3 | R@10 | R@100 | R@1000 | 全部 |
|---|---|---|---|---|---|
| ReAct，本组，csedu，HF | 1.05 | 2.68 | 11.39 | 33.77 | 39.85 |
| ReAct，本组，csedu，vLLM | 1.10 | 2.87 | 11.69 | 34.59 | 41.11 |

### Phase 2

脚本 05 在 `--method react` 下的三个开关。所有开关关闭时，prompt 与 Phase 1 完全相同（有单元测试检查），
所以基线就是 Phase 1 的 ReAct vLLM 运行（作业 12642650）。

| 开关 | 改变了什么 |
|---|---|
| `--memory` | 在说明里加一句 "Memory lists the documents that have already been shown."，并在每个 prompt 末尾加一个 `Memory:` 块，列出这道题到目前为止展示过的全部段落，按实体分组（`- <标题>: <段落 id>, <段落 id>`）。每次调用 LLM 时重新生成。 |
| `--skip_seen passage` | Search 展示这道题之前没有展示过的前 3 个段落，而不是排名前 3 的段落。用于计算实体召回的 1000 个段落的排名不变。 |
| `--controller redirect` | 统计连续多少次 Search 展示的段落里没有新实体（Lookup 不计）。连续 `--stagnation_k` 次（默认 2）后，在下一次的 prompt 里加一次 redirect 文字（`src/dra/prompts.py` 里的 `REACT_REDIRECT`）。如果下一次 Search 仍然没有新实体，智能体停止并强制作答；如果有，重新开始计数。 |

配置：`memory` = `--memory`；`memory_skip` = `--memory --skip_seen passage`；
`memory_skip_redirect` = `--memory --skip_seen passage --controller redirect`。

Wiki2 测试集结果（%），Qwen2.5-7B-Instruct fp16，vLLM，Contriever，1258 题，各运行一次：

| 配置 | EM | SM1% | SM5% | SM10% | SM20% | SM50% | SM90% |
|---|---|---|---|---|---|---|---|
| 基线（Phase 1 ReAct，vLLM） | 3.90 | 9.70 | 13.59 | 13.99 | 14.71 | 19.16 | 30.21 |
| memory | 4.69 | 9.86 | 13.28 | 13.99 | 15.10 | 18.36 | 29.17 |
| memory_skip | 4.45 | 10.49 | 14.23 | 15.18 | 16.61 | 21.14 | 31.32 |
| memory_skip_redirect | 4.21 | 9.54 | 13.59 | 13.99 | 15.18 | 19.55 | 29.89 |

| 配置 | 每题检索次数 | 强制作答 | redirect 次数（之后有新实体） | 没有新实体的检索（%） | R@3 | R@10 | R@100 | R@1000 | 全部 |
|---|---|---|---|---|---|---|---|---|---|
| 基线 | 3.12 | 5 | – | 26.98 | 1.10 | 2.87 | 11.69 | 34.59 | 41.11 |
| memory | 2.61 | 3 | – | 22.17 | 1.02 | 2.69 | 11.01 | 33.43 | 39.46 |
| memory_skip | 2.58 | 4 | – | 3.54 | 1.05 | 2.88 | 11.37 | 33.80 | 40.12 |
| memory_skip_redirect | 2.62 | 3（2 题到 20 步上限，1 题由控制器停止） | 8（7） | 4.65 | 0.96 | 2.76 | 11.64 | 34.04 | 40.30 |

R@k：合并排名上的实体级召回，与 Step 1.2 的召回表相同。"没有新实体的检索"按全部 Search 步骤计算；
基线的数值由 `scripts/analysis/compare_runs.py` 根据结果文件里的段落 id 算出（Phase 1 的代码不记录这一项）。

| 运行 | 细节 |
|---|---|
| memory（作业 12644520） | 每题 13.7 秒（检索 2.0 秒、LLM 11.6 秒）；每题调用 LLM 4.91 次；作业用时 5 小时 06 分；内存峰值约 20.5 GB |
| memory_skip（作业 12644521） | 每题 13.5 秒（检索 1.9 秒、LLM 11.6 秒）；每题调用 LLM 4.87 次；作业用时 5 小时 05 分；内存峰值约 20.2 GB |
| memory_skip_redirect（作业 12644522、12647063） | 每题 13.6 秒（检索 2.1 秒、LLM 11.5 秒）；每题调用 LLM 4.84 次；第一个作业用时 5 小时 33 分；内存峰值约 20.2 GB。第一个作业回答了全部 1258 题，但在关闭结果文件时报 `OSError: [Errno 5] Input/output error` 停止，最后一题没有保存；第二个作业回答了这一题，保存后同样报错停止。之后在登录节点上再运行一次脚本 05（没有剩下的题），根据已保存的 1258 条记录写出汇总 |

`scripts/analysis/compare_runs.py` 逐题比较两个结果文件（计数、EM 和每个 SM 容差的精确 McNemar 检验、每题的检索过程），
写出一份 Markdown 报告和一个 CSV 文件。

精确双侧 McNemar 检验，每个指标只用两次运行中只有一方答对的题（p 值，未做多重比较校正；
计数见 `results/cluster_test1258/phase2_round1/*/*_mcnemar.md` 第 2 节）：

| 比较 | EM | SM1% | SM5% | SM10% | SM20% | SM50% | SM90% |
|---|---|---|---|---|---|---|---|
| 基线 vs memory | 0.1641 | 0.9063 | 0.7376 | 1.0000 | 0.6965 | 0.4655 | 0.4818 |
| 基线 vs memory_skip | 0.4011 | 0.3082 | 0.4340 | 0.1193 | 0.0197 | 0.0474 | 0.4515 |
| 基线 vs memory_skip_redirect | 0.6177 | 0.9050 | 1.0000 | 1.0000 | 0.5900 | 0.7433 | 0.8592 |
| memory_skip vs memory_skip_redirect | 0.7608 | 0.1945 | 0.4222 | 0.1239 | 0.0886 | 0.1328 | 0.3215 |

### 快速开始（csedu 集群）

```bash
# 一次性，在登录节点上
git clone --recurse-submodules https://github.com/diegoruedaa/group18-project.git ~/group18-project
cd ~/group18-project
bash cluster/setup.sh                       # venv、依赖、Contriever、官方索引（18 GB）、Qwen2.5-7B（15 GB）

# Step 1.1（在 GPU 节点上运行脚本 03 + 04）
sbatch cluster/step1_1_retrieval.sbatch
squeue -u $USER                             # PD = 排队中，R = 运行中
cat results/eval_official/retrieval_summary.json

# Step 1.2（在 2 块 GPU 上运行脚本 05；需要 Step 1.1 的 run 文件）
sbatch --time=01:00:00 cluster/step1_2_single_retrieval.sbatch --limit 5   # 先测 5 题
sbatch cluster/step1_2_single_retrieval.sbatch                             # 全部题目
cat results/generation/single_retrieval_qwen7b_fp16_summary.json

# Step 1.2 ReAct（在 2 块 GPU 上运行脚本 05 --method react；自己加载索引，不需要 run 文件）
sbatch --time=01:00:00 cluster/step1_2_react.sbatch --limit 3 --output results/generation/react_test.jsonl
sbatch cluster/step1_2_react.sbatch                                         # 全部题目
cat results/generation/react_qwen7b_fp16_summary.json

# vLLM 后端（单独的 venv，一次性：bash cluster/setup_vllm.sh）；输出文件名加后缀 _vllm
sbatch cluster/step1_2_single_retrieval.sbatch --backend vllm
sbatch --qos=csedu-large --mem=60G cluster/step1_2_react.sbatch --backend vllm   # 需要更多内存，见下文

# Phase 2（vLLM，csedu-large，每个配置一个作业；MEM=40G 可覆盖默认的每个作业 60G）
bash cluster/phase2_submit.sh smoke         # 每个配置 3 道 dev 题
bash cluster/phase2_submit.sh test          # 1258 道测试题，配置 memory / memory_skip / memory_skip_redirect
cat results/generation/phase2/test_memory_summary.json
python scripts/analysis/compare_runs.py --a results/generation/react_qwen7b_fp16_vllm.jsonl --name_a baseline \
    --b results/generation/phase2/test_memory.jsonl --name_b memory --out results/analysis/baseline_vs_memory
```

脚本 05 和官方代码一样支持断点续跑：输出文件里已有的题会被跳过，所以作业停止后用同样的命令再提交一次即可。
所有题都已在输出文件里时，脚本 05 只重新写出汇总（不加载模型）。`--save_prompts` 会同时保存每题最后一次
LLM 调用的 prompt（字段 `final_prompt`）。

`setup.sh` 可以重复运行：已完成的步骤会跳过，中断的下载会从断点继续。
可选：把 `source ~/group18-project/cluster/env.sh` 加进 `~/.bashrc`，登录时自动加载环境。

### 集群配置

所有路径都在 `cluster/env.sh` 里定义，并根据 `$USER` 自动确定，所以每个组员都能直接使用。
home 只有 10 GB，大文件都放在课程存储卷上。

| 变量 | 默认值 | 内容 |
|---|---|---|
| `MYDATA` | `/vol/csedu-nobackup/course/I00041_informationretrieval/users/$USER` | 个人数据文件夹 |
| `HF_HOME` | `$MYDATA/hf_cache` | HuggingFace 模型缓存 |
| `PIP_CACHE_DIR` | `$MYDATA/pip_cache` | pip 下载缓存 |
| `TRQA_CONTRIEVER_INDEX` | `$MYDATA/trqa_experiments/indices/wiki_partial/contriever_partial/contriever_Flat.index` | 官方索引（18 GB，固定 HF 版本） |
| `TRQA_CORPUS` | `$COURSE/shared/trqa/data/shared/corpus_wikipedia_en-20251001_rewritten_partial.jsonl` | 课程提供的语料（只读） |

venv 在 `$MYDATA/venv`；第一次运行 03 时生成的段落 id 映射表在 `$MYDATA/passage_ids_official.txt`。
想用别的位置，在运行 `setup.sh` 或 source `env.sh` 之前 export 对应的变量
（例如 `export TRQA_CONTRIEVER_INDEX=/path/to/existing.index` 会跳过下载）。

**SLURM 资源上限。** 账户 `csedui00041`，分区 `csedu`。每个 QOS 限制单个作业能申请的资源：

| QOS | 每个作业最多 | 最长时间 |
|---|---|---|
| `csedu-small` | 1 块 GPU、6 个 CPU、15 GB | 4 小时 |
| `csedu-normal` | 2 块 GPU、12 个 CPU、31 GB | 12 小时 |
| `csedu-large` | — | 2 天 |

03 会把整个索引读进内存（总共约 21 GB），所以 Step 1.1 的作业用 `csedu-normal`、30 GB。
用 vLLM 跑 ReAct 需要更多内存：30 GB 上限下每次检索约 16 秒，而不是 1.3 秒（作业 12640782）；
用 `--qos=csedu-large --mem=60G` 时为 1.3 秒（作业 12642603）。全量运行（作业 12642650）内存峰值约 20 GB。
`csedu-large` 还限制这个 QOS 所有正在运行的作业的合计（所有用户一起）：83 GB 内存、5 块 GPU、32 个 CPU
（`sacctmgr show qos csedu-large`）。每个作业 60 GB 时，同一时间只能运行一个；排队的作业显示原因 `QOSGrpMemLimit`。
作业设置了 `HF_HUB_OFFLINE=1`，模型要先在登录节点上下载好。

### 本地运行

```bash
git clone --recurse-submodules https://github.com/diegoruedaa/group18-project.git
pip install -e ".[dev]"
export TRQA_DATA_DIR=/path/to/data          # 语料和索引所在的文件夹，默认 ./data

python scripts/01_prepare_corpus.py         # 下载语料（csedu 上不需要）
python scripts/02_build_index.py            # 建索引，需要几个小时（csedu 上不需要）
python scripts/03_retrieve.py               # 每题检索 Top-1000 -> runs/*.trec
python scripts/04_evaluate_retrieval.py     # 实体级 R@k -> results/eval/
python scripts/05_generate_answers.py       # 阅读器 + 判分 -> results/generation/
python scripts/05_generate_answers.py --method react   # ReAct，运行中检索
```

所有脚本都支持 `-h`。默认值在 `src/dra/config.py`；每次运行都会在 `results/logs/` 写一份日志。

### 目录结构

```
├── src/dra/                 库代码（安装为 `dra` 包）
│   ├── config.py            路径与默认超参数
│   ├── data.py              题目、qrels、语料、TREC run 文件
│   ├── retrieval/           Contriever、BM25（排名融合）、交叉编码器重排
│   ├── evaluation.py        实体级 Recall@k、官方答案判分
│   ├── prompts.py           prompt 模板（官方原文，加上 Phase 2 新增的部分）
│   ├── llm.py, llm_vllm.py  阅读器：Hugging Face 和 vLLM 两种后端
│   └── methods/             每种问答方法一个模块（single_retrieval.py、react.py）
├── scripts/01–05            每个流程步骤一个入口脚本
├── scripts/analysis/        结果分析（bottleneck_table、analysis_tables、compare_runs 等）
├── scripts/tools/           一次性工具（make_dev_subset、vllm_test）
├── dev/                     dev 子集：400 道 Wiki2 验证集题目及其 qrels
├── cluster/                 csedu 集群：环境、安装、SLURM 作业脚本、Phase 2 配置
├── cloud/                   AutoDL：安装和 Phase 2 dev 运行脚本
├── tests/                   单元测试（不需要语料、索引或 GPU）
├── external/total-recall-qa 官方仓库（git submodule，不修改）
├── runs/                    检索 run 文件（中间数据，不进 git）
├── results/                 整理好的结果（进 git）；作业的原始输出写在 results/generation/、results/logs/ 等，
│   │                        不进 git：跑完后把结果拷到下面的文件夹
│   ├── cluster_test1258/    测试集（1258 题），报告用到的集群运行
│   └── autodl_dev400/       dev 集（400 题），AutoDL 运行，按报告的分组放
└── report/                  论文用的所有东西
    ├── scripts/             report_data.py（所有数字和生成的表格）、画图脚本
    ├── report_data.md       报告里的全部数字及其来源文件（自动生成）
    ├── tables/, figures/    LaTeX 表格和图
    └── sections/            LaTeX 各节草稿
```

各步骤通过 `runs/` 和 `results/` 里的文件衔接（检索结果是 `runs/` 里的 TREC run 文件），
所以修改并重跑后面的步骤时不需要重新检索。

### 与官方实现的一致性

- 索引、问题编码（最长 64 token、fp16、不加前缀）、mean pooling 和 L2 归一化都按官方代码。
- 实体级 Recall@k 按官方 `extract_entity_id` / `entity_recall_at_k`。
- system prompt、`<information>` 模板和段落格式与官方 `SingleRetrieval` 一致。
- 答案用官方 `soft_exact_match` 判分：EM 和 SM 1/5/10/20/50/90%，`decimals=3`，与 `run_evalution.py` 一致。
- 阅读器在 csedu 上用 fp16 运行（`--dtype float16`，分在 2 块 GPU 上）；官方设定是 bf16，RTX 2080 Ti 不支持。
- 与官方 `get_answer` 一致，只解析 `<answer>` 标签；没有标签的输出没有答案，按答错算。
- ReAct 按官方 `ReAct_Model`：相同的说明和 6 个示例、停止字符串、动作解析、20 步上限、强制作答、
  每步从检索到的 1000 个中给 Top-3；单元测试让官方类和我们的类处理相同的模型输出，逐次比对每一次调用。
- Phase 2 的开关默认关闭。Lookup 与官方代码保持一致（在这个语料上官方的 Lookup 找不到句子：Phase 1 中全部
  878 次 Lookup 都返回 "No more results."）。

### 开发

```bash
pytest                  # 单元测试，约 10 秒
ruff format .           # 格式化
ruff check . --fix      # 代码检查
```

提交前把这三条都跑一遍。配置在 `pyproject.toml`。
