# Group 18 — Deep Research Agents on Total Recall QA

[English](#english) | [中文](#中文)

---

## English

Course project for Information Retrieval (NWI-I00041, Radboud University), based on
[Total Recall QA](https://github.com/mahta-r/total-recall-qa) (TRQA). This branch (`phase_2`) holds Phase 2:
modifications of the ReAct agent. **Phase 1** (reproduction of TRQA Tables 4 and 8: retrieval, single retrieval and
ReAct) is documented on the branch [`phase_1`](https://github.com/diegoruedaa/group18-project/tree/phase_1)
(tag `phase1`); its result files are also kept here in `results/cluster_test1258/phase1/`.

| | |
|---|---|
| Dataset | TRQA **Wiki2**: test split (1258 questions); dev subset of the validation split (400 questions, `dev/`) |
| Corpus | Partial Wikipedia corpus (5,910,177 passages) |
| Retriever | Contriever (`facebook/contriever-msmarco`), official index |
| Reader | Qwen2.5-7B-Instruct, fp16, vLLM 0.10.1.1, temperature 0.7, seed 42 |
| Agent | ReAct as the official `ReAct_Model` (top 3 passages per Search, 20-step limit) |

### Configurations

Each configuration changes one thing compared with its reference; the switches of script 05 are in
`cluster/phase2_configs.sh`, shared by the cluster and AutoDL runners. Every configuration also uses
`--max_prompt_tokens 11000` (forced answer when a prompt is longer) and `--save_prompts`.

| Group (folder in `results/autodl_dev400/`) | Configuration | Switches | What it changes |
|---|---|---|---|
| `1_baseline` | `baseline` | – | Official ReAct |
| `2_coverage` | `memory_v2` | `--memory --memory_format v2` | Memory block at the end of the prompt: question, documents found so far, hint |
| | `controller` | `--controller redirect --stagnation_k 1` | Text asking for another search direction after a Search without a new document |
| | `fusion` | `--bm25_index … --anserini_jar …` | Every Search also takes BM25's top 1000 (official index), fused with Contriever's by RRF (k 60) |
| `3_exposure` | `rerank` | `--reranker cross-encoder/ms-marco-MiniLM-L-6-v2 --rerank_depth 1000` | Cross-encoder re-ranks each Search's top 1000 |
| | `topk5`, `topk10` | `--topk 5` / `--topk 10` | 5 / 10 passages per Search |
| | `skip_passage`, `skip_document` | `--skip_seen passage` / `document` | Passages (documents) shown in an earlier Search are skipped |
| `4_aggregation` | `compress_step_facts` | `--compress step_facts` | Each Search's passages replaced by a list of facts written by the LLM |
| | `compress_cumulative_facts` | `--compress cumulative_facts` | One list of facts, updated by the LLM after every Search |
| `5_combinations` | `rerank_*` | rerank plus the switches above | Combinations, compared with `rerank` |
| `0_diagnosis` | `single_retrieval`, `oracle_single`, `oracle_react` | `--method …` | Single retrieval; all relevant passages given (oracle) |

Names in the report: `memory_v2` = seen-document memory, `controller` = stagnation controller, `fusion` = rank
fusion, `compress_step_facts` / `compress_cumulative_facts` = step / cumulative compression. The prompt texts are
in `src/dra/prompts.py`. Two summary variants (`compress_step`, `compress_cumulative`) were run on dev and are not
used in the report. The first Phase 2 configurations (memory, memory_skip, memory_skip_redirect; test results in
`results/cluster_test1258/phase2_round1/`) are reproducible only with the code of tag `phase2-v1`.

### Results

All numbers below and in the report are computed by `report/scripts/report_data.py` from the files in `results/`
and listed with their sources in `report/report_data.md`. Significance: two-sided paired Wilcoxon signed-rank test
over the questions, as the official `c5_task_evaluation/significance_test.py`, p < 0.05, no correction for
multiple comparisons.

**Dev (400 questions, AutoDL, one RTX 2080 Ti 22 GB)**, % (* p < 0.05 against the reference):

| Configuration | Reference | EM | SM10 | SM20 | SM50 | SM90 |
|---|---|---|---|---|---|---|
| baseline | – | 4.25 | 11.50 | 12.50 | 17.00 | 28.25 |
| memory_v2 | baseline | 3.25 | 10.50 | 11.50 | 16.75 | 32.25 |
| controller | baseline | 2.25* | 12.00 | 12.75 | 17.50 | 32.75 |
| fusion | baseline | 2.75 | 10.25 | 11.25 | 17.50 | 36.25* |
| rerank | baseline | 4.50 | 12.50 | 14.00 | 22.00* | 43.75* |
| topk5 | baseline | 2.75 | 9.50 | 10.00* | 14.50 | 25.25 |
| topk10 | baseline | 3.50 | 9.75 | 11.00 | 18.00 | 29.75 |
| skip_passage | baseline | 2.25* | 10.50 | 11.75 | 17.00 | 29.00 |
| skip_document | baseline | 3.25 | 10.75 | 11.50 | 17.75 | 29.50 |
| compress_step_facts | baseline | 2.75 | 11.00 | 11.75 | 16.75 | 34.75* |
| compress_cumulative_facts | baseline | 3.75 | 11.50 | 13.00 | 20.50* | 35.75* |
| rerank_skip | rerank | 5.75 | 14.25 | 15.50 | 24.25 | 47.75 |
| rerank_topk5 | rerank | 4.50 | 12.75 | 13.75 | 22.25 | 43.00 |
| rerank_topk5_skip | rerank | 7.50* | 15.25* | 17.00* | 23.00 | 40.25 |
| rerank_topk10 | rerank | 4.25 | 12.25 | 13.25 | 22.25 | 36.00* |
| rerank_topk10_compress | rerank | 6.00 | 15.75* | 18.75* | 28.00* | 47.75 |
| rerank_topk10_compress_cumulative | rerank | 6.25 | 15.25* | 18.00* | 31.00* | 54.50* |
| rerank_fusion | rerank | 5.00 | 14.25 | 15.75 | 23.25 | 43.75 |
| rerank_fusion_topk10 | rerank | 5.25 | 11.50 | 14.75 | 23.25 | 38.00* |
| rerank_topk10_compress_cumulative_fusion | rerank | 5.50 | 13.25 | 15.25 | 29.50* | 51.25* |

The marks of controller EM, topk5 SM20, skip_passage EM, rerank_topk10 SM90 and rerank_fusion_topk10 SM90 are
decreases; all others are increases. SM1 and SM5, recall and the agent's behaviour (searches, LLM calls, forced
answers, accumulated recall, abstentions) are in `report/report_data.md` and `report/tables/`.

**Test (1258 questions, csedu cluster, 2× RTX 2080 Ti)**, %:

| Configuration | Job | EM | SM10 | SM20 | SM50 | SM90 |
|---|---|---|---|---|---|---|
| baseline | 12642650 | 3.90 | 13.99 | 14.71 | 19.16 | 30.21 |
| rerank | 12701076 | 5.96* | 16.38* | 17.49* | 24.96* | 43.16* |
| rerank_topk10 | 12714368 | 5.41* | 15.90* | 17.81* | 26.47* | 38.87*† |
| rerank_topk10_compress_cumulative | 12732941 | 6.76* | 18.28*†‡ | 20.99*†‡ | 32.67*†‡ | 54.05*†‡ |
| oracle_react (all relevant passages given) | 12722316 | 21.70 | 29.65 | 36.57 | 59.22 | 86.96 |

Paired Wilcoxon signed-rank test, p < 0.05: \* against baseline, † against rerank, ‡ against rerank_topk10
(oracle_react not tested; 95% bootstrap CIs in `report/report_data.md`). Result files: `results/cluster_test1258/`.

### Running

**csedu cluster** (paths and environment: `cluster/env.sh`; first time: `bash cluster/setup.sh`, then
`bash cluster/setup_vllm.sh` for the vLLM venv):

```bash
cd ~/group18-project && git pull
bash cluster/phase2_submit.sh smoke                     # first 3 dev questions, every configuration
bash cluster/phase2_submit.sh test rerank               # 1258 test questions; configurations must be named
QOS=csedu-normal MEM=30G EXTRA="--vllm_swap_space 0" bash cluster/phase2_submit.sh test rerank   # see below
squeue -u $USER
```

One job per configuration, outputs in `results/generation/phase2_r2/<split>_<config>.jsonl` (+ `_summary.json`),
job logs `results/p2r2_<split>_<config>-<job id>.out`. Script 05 resumes like the official code: questions already
in the output file are skipped, so a stopped job is submitted again with the same command.

**AutoDL** (one GPU; `bash cloud/setup_autodl.sh` once, `bash cloud/setup_fusion.sh` for BM25):

```bash
nohup bash cloud/run_autodl.sh dev rerank rerank_topk10 > /dev/null 2>&1 &   # configurations one after another
```

Outputs in `results/generation/phase2_r2_autodl/`, logs in `results/autodl_logs/`.

Raw outputs under `results/` are not tracked by git; a finished run is copied into `results/cluster_test1258/` or
`results/autodl_dev400/` and committed there. Then `python report/scripts/report_data.py` recomputes every number
and table.

**SLURM limits.** Account `csedui00041`, partition `csedu`:

| QOS | Max per job | Max time | Shared limit (all users together) |
|---|---|---|---|
| `csedu-small` | 1 GPU, 6 CPUs, 15 GB | 4 h | – |
| `csedu-normal` | 2 GPUs, 12 CPUs, 31 GB | 12 h | none |
| `csedu-large` | – | 2 days | 83 GB memory, 5 GPUs, 32 CPUs |

`phase2_submit.sh` uses `csedu-large` with 40 GB by default. Jobs waiting for the shared memory of `csedu-large`
show the reason `QOSGrpMemLimit`. The test rerank job (12701076) ran on `csedu-normal` with 30 GB and
`--vllm_swap_space 0` (vLLM's CPU swap space off): 5 h 36 min, peak memory 23.8 GB, retrieval 3.2 s per question (2.4 searches). Without
`--vllm_swap_space 0`, a ReAct vLLM job with 30 GB took about 16 s per search (job 12640782). Jobs run with
`HF_HUB_OFFLINE=1`; models are downloaded on the login node by the setup scripts.

### Repository layout

```
├── src/dra/                 Library code (installed as package `dra`)
│   ├── config.py            Paths and default hyperparameters
│   ├── data.py              Queries, qrels, corpus, TREC run files
│   ├── retrieval/           Contriever, BM25 (rank fusion), cross-encoder re-ranker
│   ├── evaluation.py        Entity-level Recall@k, official answer metric
│   ├── prompts.py           Prompt templates (official ones, plus the Phase 2 additions)
│   ├── llm.py, llm_vllm.py  Reader: Hugging Face and vLLM backends
│   └── methods/             single_retrieval.py, react.py (with the Phase 2 switches)
├── scripts/01–05            One entry point per pipeline step (05: answers, all methods)
├── scripts/analysis/        Analysis of the results (bottleneck_table, analysis_tables, compare_runs, ...)
├── scripts/tools/           One-off tools (make_dev_subset, vllm_test)
├── dev/                     Dev subset: 400 Wiki2 validation questions and their qrels
├── cluster/                 csedu cluster: environment, setup, SLURM job scripts, Phase 2 configurations
├── cloud/                   AutoDL: setup and runner
├── tests/                   Unit tests (no corpus, index or GPU needed)
├── external/total-recall-qa Official repository (git submodule, not modified)
├── runs/                    Retrieval run files (not tracked by git)
├── results/                 Curated results (tracked by git)
│   ├── cluster_test1258/    Test set: phase1/, baseline/, phase2_*/, oracle_react/, bottleneck/, run_logs/
│   └── autodl_dev400/       Dev set: 0_diagnosis/ … 5_combinations/, one folder per configuration
└── report/                  Everything for the paper
    ├── scripts/             report_data.py (every number and generated table), figure scripts
    ├── report_data.md       All numbers of the report with their source files (generated)
    ├── tables/, figures/    LaTeX tables and figures
    └── sections/            Draft LaTeX sections
```

### Consistency with the official implementation

- Index, query encoding, entity-level Recall@k, answer scoring (EM and SM at 1/5/10/20/50/90%) and ReAct follow
  the official code (see branch `phase_1`); a unit test runs the official `ReAct_Model` and ours on the same model
  outputs and compares every call.
- All Phase 2 switches are off by default: with no switch, the prompts are exactly those of the official ReAct.
- The reader runs in fp16 (the RTX 2080 Ti does not support bf16, the official setting).

### Development

```bash
pytest                  # unit tests
ruff format .           # format
ruff check . --fix      # lint
```

---

## 中文

信息检索课程（NWI-I00041，Radboud University）项目，基于
[Total Recall QA](https://github.com/mahta-r/total-recall-qa)（TRQA）。本分支（`phase_2`）是第二阶段：对 ReAct
智能体的修改。**第一阶段**（复现 TRQA Table 4 和 Table 8：检索、单次检索、ReAct）见分支
[`phase_1`](https://github.com/diegoruedaa/group18-project/tree/phase_1)（tag `phase1`）；它的结果文件在这里也保留在
`results/cluster_test1258/phase1/`。

| | |
|---|---|
| 数据集 | TRQA **Wiki2**：测试集（1258 题）；从验证集抽出的 dev 子集（400 题，`dev/`） |
| 语料 | partial 维基语料（5,910,177 个段落） |
| 检索模型 | Contriever（`facebook/contriever-msmarco`），官方索引 |
| 阅读器 | Qwen2.5-7B-Instruct，fp16，vLLM 0.10.1.1，temperature 0.7，种子 42 |
| 智能体 | 与官方 `ReAct_Model` 相同的 ReAct（每次 Search 展示前 3 个段落，最多 20 步） |

### 配置

每个配置相对它的参照只改一处；脚本 05 的开关写在 `cluster/phase2_configs.sh`，集群和 AutoDL 共用。每个配置都加
`--max_prompt_tokens 11000`（prompt 更长时强制作答）和 `--save_prompts`。

| 组（`results/autodl_dev400/` 里的文件夹） | 配置 | 开关 | 改了什么 |
|---|---|---|---|
| `1_baseline` | `baseline` | – | 官方 ReAct |
| `2_coverage` | `memory_v2` | `--memory --memory_format v2` | prompt 末尾的记忆块：问题、已找到的文档、提示 |
| | `controller` | `--controller redirect --stagnation_k 1` | Search 没有找到新文档时，加一段要求换个搜索方向的文字 |
| | `fusion` | `--bm25_index … --anserini_jar …` | 每次 Search 再取 BM25 的前 1000（官方索引），与 Contriever 的结果用 RRF（k 60）合并 |
| `3_exposure` | `rerank` | `--reranker cross-encoder/ms-marco-MiniLM-L-6-v2 --rerank_depth 1000` | 交叉编码器重排每次 Search 的前 1000 |
| | `topk5`、`topk10` | `--topk 5` / `--topk 10` | 每次 Search 展示 5 / 10 个段落 |
| | `skip_passage`、`skip_document` | `--skip_seen passage` / `document` | 跳过之前 Search 已展示过的段落（文档） |
| `4_aggregation` | `compress_step_facts` | `--compress step_facts` | 每次 Search 的段落换成 LLM 写的事实列表 |
| | `compress_cumulative_facts` | `--compress cumulative_facts` | 一份事实列表，每次 Search 后由 LLM 更新 |
| `5_combinations` | `rerank_*` | rerank 加上上面的开关 | 组合，和 `rerank` 比 |
| `0_diagnosis` | `single_retrieval`、`oracle_single`、`oracle_react` | `--method …` | 单次检索；直接给出全部相关段落（oracle） |

报告里的名字：`memory_v2` = seen-document memory，`controller` = stagnation controller，`fusion` = rank fusion，
`compress_step_facts` / `compress_cumulative_facts` = 逐步 / 累计压缩。prompt 原文在 `src/dra/prompts.py`。两个
summary 版本（`compress_step`、`compress_cumulative`）在 dev 上跑过，报告不用。最早的 Phase 2 配置（memory、
memory_skip、memory_skip_redirect；test 结果在 `results/cluster_test1258/phase2_round1/`）只有用 tag `phase2-v1`
的代码才能复现。

### 结果

下面和报告里的所有数字都由 `report/scripts/report_data.py` 从 `results/` 里的文件计算，数字及其来源列在
`report/report_data.md`。显著性：按题配对的双侧 Wilcoxon 符号秩检验，与官方 `c5_task_evaluation/significance_test.py`
相同，p < 0.05，不做多重比较校正。

**Dev（400 题，AutoDL，一块 22 GB 的 RTX 2080 Ti）**，%（* 表示与参照比 p < 0.05）：

| 配置 | 参照 | EM | SM10 | SM20 | SM50 | SM90 |
|---|---|---|---|---|---|---|
| baseline | – | 4.25 | 11.50 | 12.50 | 17.00 | 28.25 |
| memory_v2 | baseline | 3.25 | 10.50 | 11.50 | 16.75 | 32.25 |
| controller | baseline | 2.25* | 12.00 | 12.75 | 17.50 | 32.75 |
| fusion | baseline | 2.75 | 10.25 | 11.25 | 17.50 | 36.25* |
| rerank | baseline | 4.50 | 12.50 | 14.00 | 22.00* | 43.75* |
| topk5 | baseline | 2.75 | 9.50 | 10.00* | 14.50 | 25.25 |
| topk10 | baseline | 3.50 | 9.75 | 11.00 | 18.00 | 29.75 |
| skip_passage | baseline | 2.25* | 10.50 | 11.75 | 17.00 | 29.00 |
| skip_document | baseline | 3.25 | 10.75 | 11.50 | 17.75 | 29.50 |
| compress_step_facts | baseline | 2.75 | 11.00 | 11.75 | 16.75 | 34.75* |
| compress_cumulative_facts | baseline | 3.75 | 11.50 | 13.00 | 20.50* | 35.75* |
| rerank_skip | rerank | 5.75 | 14.25 | 15.50 | 24.25 | 47.75 |
| rerank_topk5 | rerank | 4.50 | 12.75 | 13.75 | 22.25 | 43.00 |
| rerank_topk5_skip | rerank | 7.50* | 15.25* | 17.00* | 23.00 | 40.25 |
| rerank_topk10 | rerank | 4.25 | 12.25 | 13.25 | 22.25 | 36.00* |
| rerank_topk10_compress | rerank | 6.00 | 15.75* | 18.75* | 28.00* | 47.75 |
| rerank_topk10_compress_cumulative | rerank | 6.25 | 15.25* | 18.00* | 31.00* | 54.50* |
| rerank_fusion | rerank | 5.00 | 14.25 | 15.75 | 23.25 | 43.75 |
| rerank_fusion_topk10 | rerank | 5.25 | 11.50 | 14.75 | 23.25 | 38.00* |
| rerank_topk10_compress_cumulative_fusion | rerank | 5.50 | 13.25 | 15.25 | 29.50* | 51.25* |

controller 的 EM、topk5 的 SM20、skip_passage 的 EM、rerank_topk10 的 SM90 和 rerank_fusion_topk10 的 SM90 这几个
标记是下降，其余都是提高。SM1、SM5、召回和智能体的行为（搜索次数、LLM 调用、强制作答、累计召回、弃答）见
`report/report_data.md` 和 `report/tables/`。

**Test（1258 题，csedu 集群，2 块 RTX 2080 Ti）**，%：

| 配置 | 作业 | EM | SM10 | SM20 | SM50 | SM90 |
|---|---|---|---|---|---|---|
| baseline | 12642650 | 3.90 | 13.99 | 14.71 | 19.16 | 30.21 |
| rerank | 12701076 | 5.96* | 16.38* | 17.49* | 24.96* | 43.16* |
| rerank_topk10 | 12714368 | 5.41* | 15.90* | 17.81* | 26.47* | 38.87*† |
| rerank_topk10_compress_cumulative | 12732941 | 6.76* | 18.28*†‡ | 20.99*†‡ | 32.67*†‡ | 54.05*†‡ |
| oracle_react（给出全部相关段落） | 12722316 | 21.70 | 29.65 | 36.57 | 59.22 | 86.96 |

配对 Wilcoxon 符号秩检验，p < 0.05：\* 对 baseline，† 对 rerank，‡ 对 rerank_topk10（oracle_react 不检验；95%
bootstrap 置信区间见 `report/report_data.md`）。结果文件：`results/cluster_test1258/`。

### 运行

**csedu 集群**（路径和环境：`cluster/env.sh`；第一次：`bash cluster/setup.sh`，再运行 `bash cluster/setup_vllm.sh`
建 vLLM 的 venv）：

```bash
cd ~/group18-project && git pull
bash cluster/phase2_submit.sh smoke                     # 每个配置跑 dev 的前 3 题
bash cluster/phase2_submit.sh test rerank               # 1258 道测试题；必须列出配置
QOS=csedu-normal MEM=30G EXTRA="--vllm_swap_space 0" bash cluster/phase2_submit.sh test rerank   # 见下文
squeue -u $USER
```

每个配置一个作业，输出在 `results/generation/phase2_r2/<划分>_<配置>.jsonl`（加 `_summary.json`），作业日志
`results/p2r2_<划分>_<配置>-<作业号>.out`。脚本 05 和官方代码一样断点续跑：输出文件里已有的题会跳过，作业中断后
用同样的命令重新提交即可。

**AutoDL**（一块 GPU；先运行一次 `bash cloud/setup_autodl.sh`，BM25 需要 `bash cloud/setup_fusion.sh`）：

```bash
nohup bash cloud/run_autodl.sh dev rerank rerank_topk10 > /dev/null 2>&1 &   # 各配置依次运行
```

输出在 `results/generation/phase2_r2_autodl/`，日志在 `results/autodl_logs/`。

`results/` 下的原始输出不进 git；跑完的结果拷到 `results/cluster_test1258/` 或 `results/autodl_dev400/` 再提交。
然后运行 `python report/scripts/report_data.py` 重新计算所有数字和表格。

**SLURM 限制。** 账户 `csedui00041`，分区 `csedu`：

| QOS | 每个作业上限 | 最长时间 | 共用额度（所有用户合计） |
|---|---|---|---|
| `csedu-small` | 1 GPU、6 CPU、15 GB | 4 小时 | – |
| `csedu-normal` | 2 GPU、12 CPU、31 GB | 12 小时 | 无 |
| `csedu-large` | – | 2 天 | 内存 83 GB、5 GPU、32 CPU |

`phase2_submit.sh` 默认用 `csedu-large`、40 GB。等待 `csedu-large` 共用内存的作业，排队原因显示 `QOSGrpMemLimit`。
test 的 rerank 作业（12701076）用 `csedu-normal`、30 GB、`--vllm_swap_space 0`（关闭 vLLM 的 CPU swap）：5 小时
36 分，内存峰值 23.8 GB，每题检索 3.2 秒（平均 2.4 次搜索）。不加 `--vllm_swap_space 0` 时，30 GB 的 ReAct vLLM 作业每次检索约 16 秒
（作业 12640782）。作业运行时设 `HF_HUB_OFFLINE=1`；模型由安装脚本在登录节点下载。

### 目录结构

```
├── src/dra/                 库代码（安装为 `dra` 包）
│   ├── config.py            路径与默认超参数
│   ├── data.py              题目、qrels、语料、TREC run 文件
│   ├── retrieval/           Contriever、BM25（排名融合）、交叉编码器重排
│   ├── evaluation.py        实体级 Recall@k、官方答案判分
│   ├── prompts.py           prompt 模板（官方原文，加上 Phase 2 新增的部分）
│   ├── llm.py, llm_vllm.py  阅读器：Hugging Face 和 vLLM 两种后端
│   └── methods/             single_retrieval.py、react.py（含 Phase 2 的开关）
├── scripts/01–05            每个流程步骤一个入口脚本（05：生成答案，所有方法）
├── scripts/analysis/        结果分析（bottleneck_table、analysis_tables、compare_runs 等）
├── scripts/tools/           一次性工具（make_dev_subset、vllm_test）
├── dev/                     dev 子集：400 道 Wiki2 验证集题目及其 qrels
├── cluster/                 csedu 集群：环境、安装、SLURM 作业脚本、Phase 2 配置
├── cloud/                   AutoDL：安装和运行脚本
├── tests/                   单元测试（不需要语料、索引或 GPU）
├── external/total-recall-qa 官方仓库（git submodule，不修改）
├── runs/                    检索 run 文件（不进 git）
├── results/                 整理好的结果（进 git）
│   ├── cluster_test1258/    测试集：phase1/、baseline/、phase2_*/、oracle_react/、bottleneck/、run_logs/
│   └── autodl_dev400/       dev 集：0_diagnosis/ … 5_combinations/，每个配置一个文件夹
└── report/                  论文用的所有东西
    ├── scripts/             report_data.py（所有数字和生成的表格）、画图脚本
    ├── report_data.md       报告里的全部数字及其来源文件（自动生成）
    ├── tables/, figures/    LaTeX 表格和图
    └── sections/            LaTeX 各节草稿
```

### 与官方实现的一致性

- 索引、问题编码、实体级 Recall@k、答案判分（EM 和 1/5/10/20/50/90% 的 SM）以及 ReAct 都与官方代码一致（见分支
  `phase_1`）；有单元测试让官方 `ReAct_Model` 和我们的实现处理相同的模型输出，逐次比较每一次调用。
- Phase 2 的开关默认全部关闭：不加任何开关时，prompt 与官方 ReAct 完全相同。
- 阅读器用 fp16（RTX 2080 Ti 不支持官方设置 bf16）。

### 开发

```bash
pytest                  # 单元测试
ruff format .           # 格式化
ruff check . --fix      # 检查
```
