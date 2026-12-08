#!/bin/bash
# Phase 2, round 2: submit ReAct configurations as separate jobs (vLLM, 2 GPUs, csedu-large with 40G each;
# the two oracles need no index and run on csedu-normal with 24G).
# Phase 2 第二轮：把各个 ReAct 配置作为单独的作业提交（vLLM、2 块 GPU、每个 csedu-large 40G；
# 两个 oracle 不需要索引，用 csedu-normal 24G）。
# The plan is in docs/phase2_experiment_plan.md (local). The phase2-v1 configurations (memory, memory_skip,
# memory_skip_redirect) are only reproducible with the code of git tag phase2-v1.
# 方案见 docs/phase2_experiment_plan.md（本地）。phase2-v1 的配置（memory、memory_skip、memory_skip_redirect）
# 只有用 git tag phase2-v1 的代码才能复现。
#
# Run from the repo root on the login node / 在登录节点的仓库根目录运行：
#     bash cluster/phase2_submit.sh smoke                    # first 3 dev questions, every configuration
#                                                            # 每个配置跑 dev 的前 3 题，检查能否跑通
#     bash cluster/phase2_submit.sh dev                      # 400 dev questions, every configuration
#                                                            # 400 道 dev 题，所有配置
#     bash cluster/phase2_submit.sh dev baseline topk5       # only the configurations named / 只提交列出的配置
#     bash cluster/phase2_submit.sh test topk5 memory_v2     # 1258 test questions; configurations must be named
#                                                            # 1258 道测试题；必须列出配置
#
# Configurations (each changes one thing compared with baseline) / 配置（每个只比 baseline 改一处）：
#     baseline              official ReAct / 官方 ReAct
#     rerank                MiniLM-L-6 cross-encoder re-ranks each Search's top 1000 / MiniLM-L-6 交叉编码器重排每次 Search 的前 1000 个
#     topk5, topk10         5 / 10 passages per Search / 每次 Search 展示 5 / 10 个段落
#     memory_v2             memory block: question, documents found, hint / 记忆块：问题、已找到的文档、提示
#     controller            reminder after every Search without a new document / 每次没有新文档就提醒
#     skip_passage          a passage is never shown twice / 同一段落不展示两次
#     skip_document         no passage of a document shown in an earlier Search / 不展示之前出现过的文档的段落
#     compress_step         each Search's passages replaced by an LLM summary / 每次的段落换成 LLM 摘要
#     compress_cumulative   one knowledge text, updated after every Search / 一份知识，每次 Search 后更新
#     (oracle_single is compared with single retrieval in its own job: cluster/oracle_vs_single.sbatch)
#     （oracle_single 和单次检索的对比在单独的作业里：cluster/oracle_vs_single.sbatch）
#     oracle_react          diagnostic: all relevant passages in ReAct round 1, question repeated, Finish asked for
#                           诊断：全部相关段落放在 ReAct 第 1 轮，再写一遍问题，要求用 Finish 作答
# Every configuration also gets --max_prompt_tokens 11000 (forced answer when the prompt is longer) and
# --save_prompts.
# 每个配置都加 --max_prompt_tokens 11000（prompt 更长时强制作答）和 --save_prompts。
#
# Outputs: results/generation/phase2_r2/<split>_<config>.jsonl (+ _summary.json), runs/phase2_r2/<split>_<config>*,
# job logs results/p2r2_<split>_<config>-<job id>.out. A job that stops is resumed by running the same command
# again (finished questions are skipped). Smoke outputs are for checking only: delete them afterwards.
# 输出：results/generation/phase2_r2/<split>_<config>.jsonl（及 _summary.json），runs/phase2_r2/<split>_<config>*，
# 作业日志 results/p2r2_<split>_<config>-<作业号>.out。作业中途停止后，再运行同样的命令即可续跑（已完成的题会跳过）。
# smoke 的输出只用于检查，之后删掉。

set -eo pipefail

# Memory per csedu-large job; override with e.g. MEM=60G. csedu-large has a group limit of mem=83G, gres/gpu=5,
# cpu=32 for all running jobs together (all users): with 40G two of these jobs can run at the same time, with 60G
# only one. Memory: the index (18 GB) is held in RAM; the vLLM ReAct run with 60G peaked at about 20G, while with
# 30G each search took about 16 s instead of 1.3 s. Check mean_search_seconds in the summary.
# 每个 csedu-large 作业的内存；可用 MEM=60G 之类覆盖。csedu-large 对所有正在运行的作业（所有用户）合计限制
# mem=83G、gres/gpu=5、cpu=32：40G 时可以同时跑两个这样的作业，60G 时只能跑一个。内存：索引（18 GB）放在
# 内存里；vLLM 版 ReAct 用 60G 时峰值约 20G，而用 30G 时每次检索约 16 秒（正常 1.3 秒）。请看 summary 里的
# mean_search_seconds。
MEM="${MEM:-40G}"
ALL=(baseline rerank topk5 topk10 memory_v2 controller skip_passage skip_document compress_step compress_cumulative oracle_react)
DEV=(--queries dev/queries_wiki2_dev400.jsonl --qrels dev/trec_qrels_wiki2_dev400.txt)

SPLIT="${1:-}"
shift || true
CONFIGS=("$@")
case "$SPLIT" in
    smoke) DATA=("${DEV[@]}" --limit 3); TIME=01:00:00 ;;
    dev)   DATA=("${DEV[@]}");           TIME=08:00:00 ;;
    test)  DATA=();                      TIME=24:00:00
           if [ ${#CONFIGS[@]} -eq 0 ]; then echo "test: name the configurations to run" >&2; exit 1; fi ;;
    *)     echo "usage: bash cluster/phase2_submit.sh smoke|dev|test [config ...]" >&2; exit 1 ;;
esac
if [ ${#CONFIGS[@]} -eq 0 ]; then CONFIGS=("${ALL[@]}"); fi

switches() {
    case "$1" in
        baseline)            echo "" ;;
        # The reranker shares the first GPU with vLLM and the Contriever encoder: vLLM takes a bit less memory
        # (only its KV cache gets smaller, which one question at a time does not need).
        # 重排器和 vLLM、Contriever 编码器共用第一块 GPU：vLLM 少占一点显存（只是 KV cache 变小，一次一题用不到）。
        rerank)              echo "--reranker cross-encoder/ms-marco-MiniLM-L-6-v2 --rerank_depth 1000 --gpu_memory_utilization 0.85" ;;
        topk5)               echo "--topk 5" ;;
        topk10)              echo "--topk 10" ;;
        memory_v2)           echo "--memory --memory_format v2" ;;
        controller)          echo "--controller redirect --stagnation_k 1" ;;
        skip_passage)        echo "--skip_seen passage" ;;
        skip_document)       echo "--skip_seen document" ;;
        compress_step)       echo "--compress step" ;;
        compress_cumulative) echo "--compress cumulative" ;;
        oracle_react)        echo "--method oracle_react" ;;
        *) echo "unknown configuration: $1" >&2; return 1 ;;
    esac
}

# Check every name before submitting anything.   提交之前先检查所有名字。
for CFG in "${CONFIGS[@]}"; do switches "$CFG" > /dev/null; done

mkdir -p results/generation/phase2_r2 runs/phase2_r2
for CFG in "${CONFIGS[@]}"; do
    NAME="${SPLIT}_${CFG}"
    # The oracle reads passages by id and loads no index: csedu-normal (its own limits) is enough.
    # oracle 按 id 读段落，不加载索引：csedu-normal（有自己的限额）就够了。
    # csedu-normal allows at most 12 hours; the oracle makes 1-2 LLM calls per question, so that is enough.
    # csedu-normal 最多 12 小时；oracle 每题只调用 1-2 次 LLM，足够了。
    if [[ "$CFG" == oracle_* ]]; then
        RES=(--qos=csedu-normal --mem=24G --time="$([ "$SPLIT" = test ] && echo 12:00:00 || echo "$TIME")")
    else
        RES=(--qos=csedu-large --mem="$MEM" --time="$TIME")
    fi
    # shellcheck disable=SC2046  # the switches are meant to be split into separate words / 开关要拆成单独的参数
    sbatch "${RES[@]}" --job-name="p2r2_${NAME}" \
        cluster/step1_2_react.sbatch --backend vllm $(switches "$CFG") "${DATA[@]}" \
        --max_prompt_tokens 11000 --save_prompts \
        --runs_dir runs/phase2_r2 \
        --output "results/generation/phase2_r2/${NAME}.jsonl"
done
squeue -u "$USER"
