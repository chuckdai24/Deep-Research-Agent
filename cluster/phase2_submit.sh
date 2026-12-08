#!/bin/bash
# Phase 2: submit the ReAct configurations as separate jobs (vLLM, 2 GPUs, csedu-large with 60G each).
# Phase 2：把各个 ReAct 配置作为单独的作业提交（vLLM、2 块 GPU、每个 csedu-large 60G）。
#
# Run from the repo root on the login node / 在登录节点的仓库根目录运行：
#     bash cluster/phase2_submit.sh smoke   # first 3 dev questions per configuration, to check that everything runs
#                                           # 每个配置跑 dev 的前 3 题，检查能否跑通
#     bash cluster/phase2_submit.sh dev     # 400 dev questions (random from the validation set, fixed seed),
#                                           # baseline + configurations: for comparing and choosing configurations
#                                           # 400 道 dev 题（从验证集随机抽，固定种子），基线 + 各配置：用来比较和选配置
#     bash cluster/phase2_submit.sh test    # 1258 test questions, 3 configurations (the baseline is the Phase 1
#                                           # vLLM run, results/generation/react_qwen7b_fp16_vllm.jsonl)
#                                           # 1258 道测试题，3 个配置（基线就是 Phase 1 的 vLLM 运行）
#
# Configurations / 配置：
#     baseline               all switches off (official ReAct) / 全部关闭（官方 ReAct）
#     memory                 --memory
#     memory_skip            --memory --skip_seen passage
#     memory_skip_redirect   --memory --skip_seen passage --controller redirect
#
# Outputs: results/generation/phase2/<split>_<config>.jsonl (+ _summary.json), runs/<split>_<config>*,
# job logs results/p2_<split>_<config>-<job id>.out. A job that stops can be resumed by running the same
# command again (finished questions are skipped). Smoke outputs are for checking only: delete them afterwards.
# 输出：results/generation/phase2/<split>_<config>.jsonl（及 _summary.json），runs/<split>_<config>*，
# 作业日志 results/p2_<split>_<config>-<作业号>.out。作业中途停止后，再运行同样的命令即可续跑（已完成的题会跳过）。
# smoke 的输出只用于检查，之后删掉。

set -eo pipefail

# Memory per job; override with e.g. MEM=40G. csedu-large has a group limit of mem=83G, gres/gpu=5, cpu=32 for
# all running jobs together (all users), so with 60G only one of these jobs runs at a time.
# 每个作业的内存；可用 MEM=40G 之类覆盖。csedu-large 对所有正在运行的作业（所有用户）合计限制
# mem=83G、gres/gpu=5、cpu=32，所以 60G 时同一时间只能跑一个这样的作业。
MEM="${MEM:-60G}"

SPLIT="${1:-}"
case "$SPLIT" in
    smoke) DATA=(--queries dev/queries_wiki2_dev400.jsonl --qrels dev/trec_qrels_wiki2_dev400.txt --limit 3)
           TIME=01:00:00; CONFIGS=(baseline memory memory_skip memory_skip_redirect) ;;
    dev)   DATA=(--queries dev/queries_wiki2_dev400.jsonl --qrels dev/trec_qrels_wiki2_dev400.txt)
           TIME=04:00:00; CONFIGS=(baseline memory memory_skip memory_skip_redirect) ;;
    test)  DATA=()
           TIME=24:00:00; CONFIGS=(memory memory_skip memory_skip_redirect) ;;
    *)     echo "usage: bash cluster/phase2_submit.sh smoke|dev|test" >&2; exit 1 ;;
esac

switches() {
    case "$1" in
        baseline)             echo "" ;;
        memory)               echo "--memory" ;;
        memory_skip)          echo "--memory --skip_seen passage" ;;
        memory_skip_redirect) echo "--memory --skip_seen passage --controller redirect" ;;
    esac
}

mkdir -p results/generation/phase2
for CFG in "${CONFIGS[@]}"; do
    NAME="${SPLIT}_${CFG}"
    # shellcheck disable=SC2046  # the switches are meant to be split into separate words / 开关要拆成单独的参数
    sbatch --qos=csedu-large --mem="$MEM" --time="$TIME" --job-name="p2_${NAME}" \
        cluster/step1_2_react.sbatch --backend vllm $(switches "$CFG") "${DATA[@]}" \
        --output "results/generation/phase2/${NAME}.jsonl"
done
squeue -u "$USER"
