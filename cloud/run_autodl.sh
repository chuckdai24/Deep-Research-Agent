#!/bin/bash
# Phase 2 round 2 on one AutoDL instance: the configurations run one after the other, with the same switches as
# on the cluster (cluster/phase2_configs.sh). The cloud counterpart of cluster/phase2_submit.sh and
# cluster/oracle_vs_single.sbatch.
# 在一台 AutoDL 实例上跑 Phase 2 第二轮：各配置一个接一个运行，开关与集群完全相同（cluster/phase2_configs.sh）。
# 对应集群上的 cluster/phase2_submit.sh 和 cluster/oracle_vs_single.sbatch。
#
# Usage (after cloud/setup_autodl.sh), inside tmux so that closing the browser does not stop it:
# 用法（先运行 cloud/setup_autodl.sh），在 tmux 里运行，这样关掉浏览器也不会停：
#     tmux new -s p2
#     bash cloud/run_autodl.sh smoke                        # 3 dev questions, every configuration / 每个配置 3 题
#     bash cloud/run_autodl.sh dev                          # 400 dev questions, every configuration / 全部配置
#     bash cloud/run_autodl.sh dev baseline rerank          # only these / 只跑列出的配置
#     bash cloud/run_autodl.sh test baseline topk5          # test: configurations must be named / 必须列出配置
#   (detach: Ctrl+B then D; back: tmux attach -t p2)   （离开：Ctrl+B 再按 D；回来：tmux attach -t p2）
#
# Configurations: those of cluster/phase2_configs.sh, plus single_vs_oracle (single retrieval and oracle_single
# on the same questions, official and lenient scoring, as cluster/oracle_vs_single.sbatch).
# 配置：cluster/phase2_configs.sh 里的那些，再加 single_vs_oracle（同一批题上的单次检索和 oracle_single，官方和
# 宽松两种判分，与 cluster/oracle_vs_single.sbatch 相同）。
#
# Outputs go to separate folders (results/generation/phase2_r2_autodl/, runs/phase2_r2_autodl/), because the
# hardware differs from the cluster (one 22 GB RTX 2080 Ti instead of two 11 GB ones): compare runs made on the
# same machine only. A configuration that stops is resumed by running the same command again (finished questions
# are skipped); one that fails does not stop the next ones. Logs: results/autodl_logs/<split>_<config>.out
# 输出放在单独的文件夹（results/generation/phase2_r2_autodl/、runs/phase2_r2_autodl/），因为硬件和集群不同
# （一块 22 GB 的 RTX 2080 Ti，而不是两块 11 GB 的）：只比较在同一种机器上跑的运行。某个配置中途停止后，再运行
# 同样的命令即可续跑（已完成的题会跳过）；某个配置失败不会影响后面的配置。日志：results/autodl_logs/<划分>_<配置>.out

set -o pipefail
HERE="$(dirname "${BASH_SOURCE[0]}")"
source "$HERE/env_autodl.sh"
source "$HERE/../cluster/phase2_configs.sh"
cd "$REPO_DIR"

SPLIT="${1:-}"
shift || true
CONFIGS=("$@")
if ! DATA_TEXT="$(p2_data "$SPLIT")"; then
    echo "usage: bash cloud/run_autodl.sh smoke|dev|test [config ...]" >&2
    exit 1
fi
read -r -a DATA <<< "$DATA_TEXT"
if [ "$SPLIT" = test ] && [ ${#CONFIGS[@]} -eq 0 ]; then
    echo "test: name the configurations to run" >&2
    exit 1
fi
if [ ${#CONFIGS[@]} -eq 0 ]; then CONFIGS=(single_vs_oracle "${P2_ALL[@]}"); fi
# Check every name before starting.   开始之前先检查所有名字。
for CFG in "${CONFIGS[@]}"; do
    [ "$CFG" = single_vs_oracle ] || p2_switches "$CFG" > /dev/null || exit 1
done

OUT=results/generation/phase2_r2_autodl
RUNS=runs/phase2_r2_autodl
LOGS=results/autodl_logs
mkdir -p "$OUT" "$RUNS" "$LOGS"
# Everything is downloaded already; never wait for the network during a run.   都已下载好；运行时不联网。
export HF_HUB_OFFLINE=1
nvidia-smi --query-gpu=index,name,memory.total --format=csv,noheader

# Reader settings shared by every run (as on the cluster).   所有运行共用的阅读器设置（与集群相同）。
READER=(--backend vllm --model Qwen/Qwen2.5-7B-Instruct --dtype float16 --corpus_path "$TRQA_CORPUS")

react_config() {
    local cfg="$1"
    # shellcheck disable=SC2046  # the switches are meant to be split into separate words / 开关要拆成单独的参数
    python -u scripts/05_generate_answers.py \
        --method react \
        "${READER[@]}" \
        --index_path "$TRQA_CONTRIEVER_INDEX" \
        --passage_ids_cache "$MYDATA/passage_ids_official.txt" \
        --offsets_cache "$MYDATA/corpus_line_offsets_official.npy" \
        --faiss_threads "$FAISS_THREADS" \
        $(p2_switches "$cfg") "${DATA[@]}" "${P2_COMMON[@]}" \
        --runs_dir "$RUNS" \
        --output "$OUT/${SPLIT}_${cfg}.jsonl"
}

single_vs_oracle() {
    # 1. Retrieval run file of the split (smoke and dev: the 400 dev questions; test: the 1258 test questions).
    #    这个划分的检索结果文件（smoke 和 dev：400 道 dev 题；test：1258 道测试题）。
    local run queries=()
    if [ "$SPLIT" = test ]; then
        run="$RUNS/contriever_wiki2_test.trec"
    else
        run="$RUNS/contriever_wiki2_dev400.trec"
        queries=(--queries dev/queries_wiki2_dev400.jsonl)
    fi
    if [ ! -f "$run" ]; then
        python -u scripts/03_retrieve.py "${queries[@]}" \
            --index_path "$TRQA_CONTRIEVER_INDEX" \
            --corpus_path "$TRQA_CORPUS" \
            --passage_ids_cache "$MYDATA/passage_ids_official.txt" \
            --output "$run" || return 1
    fi
    # 2-3. Single retrieval and oracle_single.   单次检索和 oracle_single。
    local method
    for method in single_retrieval oracle_single; do
        python -u scripts/05_generate_answers.py --method "$method" "${READER[@]}" --run_file "$run" \
            "${DATA[@]}" --output "$OUT/${SPLIT}_${method}.jsonl" || return 1
    done
    # 4. The table, official and lenient rule.   对比表，官方规则和宽松规则。
    python scripts/analysis/summary_table.py \
        "$OUT/${SPLIT}_single_retrieval_summary.json" "$OUT/${SPLIT}_oracle_single_summary.json" \
        --output "results/analysis/autodl_${SPLIT}_single_vs_oracle.md"
}

STATUS=()
for CFG in "${CONFIGS[@]}"; do
    LOG="$LOGS/${SPLIT}_${CFG}.out"
    echo "==== $(date '+%F %T') $SPLIT $CFG  (log: $LOG)"
    if [ "$CFG" = single_vs_oracle ]; then
        single_vs_oracle 2>&1 | tee -a "$LOG"
    else
        react_config "$CFG" 2>&1 | tee -a "$LOG"
    fi
    if [ "${PIPESTATUS[0]}" -eq 0 ]; then STATUS+=("OK      $CFG"); else STATUS+=("FAILED  $CFG"); fi
done

echo "==== $(date '+%F %T') finished ($SPLIT)"
printf '%s\n' "${STATUS[@]}"
