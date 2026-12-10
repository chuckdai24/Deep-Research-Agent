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
# QOS of the non-oracle jobs; e.g. QOS=csedu-normal MEM=30G (csedu-normal: at most 31G and 12 hours per job, but
# its own limits, so it does not wait for the shared csedu-large pool). Add --vllm_swap_space 0 via EXTRA to save
# 8 GB of CPU memory.
# 非 oracle 作业的 QOS；例如 QOS=csedu-normal MEM=30G（csedu-normal 每个作业最多 31G、12 小时，但有自己的限额，
# 不用等全组共用的 csedu-large）。可通过 EXTRA 加上 --vllm_swap_space 0，省下 8 GB CPU 内存。
QOS="${QOS:-csedu-large}"
read -r -a EXTRA_ARGS <<< "${EXTRA:-}"
# Configurations, their switches and the data of each split: cluster/phase2_configs.sh (shared with
# cloud/run_autodl.sh).   配置、开关和各划分的数据：cluster/phase2_configs.sh（与 cloud/run_autodl.sh 共用）。
source "$(dirname "${BASH_SOURCE[0]}")/phase2_configs.sh"

SPLIT="${1:-}"
shift || true
CONFIGS=("$@")
case "$SPLIT" in
    smoke) TIME=01:00:00 ;;
    dev)   TIME=08:00:00 ;;
    test)  TIME=24:00:00
           if [ ${#CONFIGS[@]} -eq 0 ]; then echo "test: name the configurations to run" >&2; exit 1; fi ;;
    *)     echo "usage: bash cluster/phase2_submit.sh smoke|dev|test [config ...]" >&2; exit 1 ;;
esac
read -r -a DATA <<< "$(p2_data "$SPLIT")"
if [ ${#CONFIGS[@]} -eq 0 ]; then CONFIGS=("${P2_ALL[@]}"); fi

# Check every name before submitting anything.   提交之前先检查所有名字。
for CFG in "${CONFIGS[@]}"; do p2_switches "$CFG" > /dev/null; done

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
        # csedu-normal allows at most 12 hours per job.   csedu-normal 每个作业最多 12 小时。
        RES=(--qos="$QOS" --mem="$MEM" --time="$([ "$QOS" = csedu-normal ] && [ "$SPLIT" = test ] && echo 12:00:00 || echo "$TIME")")
    fi
    # shellcheck disable=SC2046  # the switches are meant to be split into separate words / 开关要拆成单独的参数
    sbatch "${RES[@]}" --job-name="p2r2_${NAME}${OUT_SUFFIX:-}" \
        cluster/step1_2_react.sbatch --backend vllm $(p2_switches "$CFG") "${DATA[@]}" "${P2_COMMON[@]}" \
        --runs_dir runs/phase2_r2 \
        --output "results/generation/phase2_r2/${NAME}${OUT_SUFFIX:-}.jsonl" "${EXTRA_ARGS[@]}"
done
squeue -u "$USER"
