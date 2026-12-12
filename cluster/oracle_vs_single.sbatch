#!/bin/bash
# Single retrieval vs oracle_single on the same questions, in one job, scored by both rules.
# 在同一批题上比较单次检索和 oracle_single，一个作业跑完，两种判分规则都给出。
#
#   1. 03: Contriever retrieval for the split's questions (skipped if the run file exists; test uses Step 1.1's)
#   2. 05 --method single_retrieval: the top 50 retrieved passages in the official prompt
#   3. 05 --method oracle_single: all relevant passages (qrels, at most 50) in the same prompt
#   4. scripts/analysis/summary_table.py: EM / SM of both runs, official rule (only <answer>) and lenient rule
#      (llm.parse_answer_lenient), each rule applied to both runs
#   1. 03：对这个划分的问题做 Contriever 检索（run 文件已存在就跳过；test 用 Step 1.1 的）
#   2. 05 --method single_retrieval：检索到的前 50 个段落放进官方 prompt
#   3. 05 --method oracle_single：全部相关段落（qrels，最多 50 个）放进同样的 prompt
#   4. scripts/analysis/summary_table.py：两个运行的 EM / SM，官方规则（只认 <answer>）和宽松规则（llm.parse_answer_lenient），
#      每种规则都用在两个运行上
#
# Submit from the repo root / 在仓库根目录提交：
#     sbatch cluster/oracle_vs_single.sbatch dev        # 400 dev questions / dev 400 题
#     sbatch --time=01:00:00 cluster/oracle_vs_single.sbatch smoke   # first 3 dev questions / dev 前 3 题
#     sbatch --time=06:00:00 cluster/oracle_vs_single.sbatch test    # 1258 test questions / 测试集 1258 题
#
# Outputs / 输出：
#     runs/contriever_wiki2_dev400.trec                                     dev retrieval / dev 检索结果
#     results/generation/phase2_r2/<split>_single_retrieval.jsonl (+ _summary.json)
#     results/generation/phase2_r2/<split>_oracle_single.jsonl (+ _summary.json)
#     results/analysis/<split>_single_vs_oracle.md                          the table / 对比表
#
# Resources: 03 holds the 18 GB index in memory (about 21 GB; it exits before vLLM starts); vLLM splits the 7B
# model over 2 GPUs. csedu-normal: at most 2 GPUs, 31 GB, 12 h.
# 资源：03 把 18 GB 的索引放在内存里（约 21 GB；它在 vLLM 启动前就结束了）；vLLM 把 7B 模型分到 2 块 GPU 上。
# csedu-normal：最多 2 块 GPU、31 GB、12 小时。
#SBATCH --partition=csedu
#SBATCH --account=csedui00041
#SBATCH --qos=csedu-normal
#SBATCH --gres=gpu:2
#SBATCH --cpus-per-task=12
#SBATCH --mem=30G
#SBATCH --time=03:00:00
#SBATCH --job-name=oracle_vs_single
#SBATCH --output=results/%x-%j.out

set -eo pipefail

cd "$SLURM_SUBMIT_DIR"
source cluster/env.sh
export HF_HUB_OFFLINE=1

SPLIT="${1:-dev}"
DEV=(--queries dev/queries_wiki2_dev400.jsonl --qrels dev/trec_qrels_wiki2_dev400.txt)
case "$SPLIT" in
    smoke) DATA=("${DEV[@]}" --limit 3); RUN=runs/contriever_wiki2_dev400.trec ;;
    dev)   DATA=("${DEV[@]}");           RUN=runs/contriever_wiki2_dev400.trec ;;
    test)  DATA=();                      RUN=runs/contriever_wiki2_test_official.trec ;;
    *)     echo "usage: sbatch cluster/oracle_vs_single.sbatch smoke|dev|test" >&2; exit 1 ;;
esac
echo "Node: $(hostname)   split: $SPLIT"
nvidia-smi --query-gpu=index,name,memory.total --format=csv,noheader

# 1. Retrieval (main venv, as in Step 1.1).   检索（主 venv，与 Step 1.1 相同）。
if [ ! -f "$RUN" ]; then
    python -u scripts/03_retrieve.py \
        --queries dev/queries_wiki2_dev400.jsonl \
        --index_path "$TRQA_CONTRIEVER_INDEX" \
        --corpus_path "$TRQA_CORPUS" \
        --passage_ids_cache "$MYDATA/passage_ids_official.txt" \
        --output "$RUN"
fi

# 2-3. Both runs with vLLM (same reader settings as the other Phase 2 runs).
#      两个运行都用 vLLM（阅读器设置与 Phase 2 的其他运行相同）。
source cluster/backend.sh --backend vllm
OUT=results/generation/phase2_r2
mkdir -p "$OUT"
for METHOD in single_retrieval oracle_single; do
    python -u scripts/05_generate_answers.py \
        --method "$METHOD" \
        --backend vllm \
        --run_file "$RUN" \
        --corpus_path "$TRQA_CORPUS" \
        --model Qwen/Qwen2.5-7B-Instruct \
        --dtype float16 \
        "${DATA[@]}" \
        --output "$OUT/${SPLIT}_${METHOD}.jsonl"
done

# 4. The table.   对比表。
python scripts/analysis/summary_table.py \
    "$OUT/${SPLIT}_single_retrieval_summary.json" "$OUT/${SPLIT}_oracle_single_summary.json" \
    --output "results/analysis/${SPLIT}_single_vs_oracle.md"

# Peak memory of this job.   本作业的内存峰值。
sacct -j "$SLURM_JOB_ID" --format=MaxRSS --noheader | sort -h | tail -n 1
