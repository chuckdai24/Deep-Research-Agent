#!/bin/bash
# Offline re-ranking simulation (scripts/analysis/simulate_rerank.py) on one GPU: no LLM, only the cross-encoder.
# 离线重排模拟（scripts/analysis/simulate_rerank.py），一块 GPU：不需要 LLM，只用交叉编码器。
#
# Download the re-ranker once on the login node (GPU nodes stay offline) / 先在登录节点下载一次重排模型：
#     source cluster/env.sh
#     hf download cross-encoder/ms-marco-MiniLM-L-6-v2
#     hf download BAAI/bge-reranker-base
#
# Submit from the repo root; arguments after the script go to simulate_rerank.py / 在仓库根目录提交，后面的参数传给脚本：
#     sbatch cluster/rerank_sim.sbatch runs/react_qwen7b_fp16_vllm --model cross-encoder/ms-marco-MiniLM-L-6-v2
#     sbatch cluster/rerank_sim.sbatch runs/react_qwen7b_fp16_vllm --model BAAI/bge-reranker-base
#     sbatch --time=00:30:00 cluster/rerank_sim.sbatch runs/react_qwen7b_fp16_vllm --limit 100   # quick test
#
# Resources: csedu-small (1 GPU, 6 CPUs, 15 GB, at most 4 h). The texts of the passages to re-rank (up to ~3.9M
# for depth 1000) are kept in memory, a few GB.
# 资源：csedu-small（1 块 GPU、6 个 CPU、15 GB、最多 4 小时）。要重排的段落文字（深度 1000 时最多约 390 万个）
# 放在内存里，几个 GB。
#SBATCH --partition=csedu
#SBATCH --account=csedui00041
#SBATCH --qos=csedu-small
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=6
#SBATCH --mem=15G
#SBATCH --time=04:00:00
#SBATCH --job-name=rerank_sim
#SBATCH --output=results/%x-%j.out

set -eo pipefail
cd "$SLURM_SUBMIT_DIR"
source cluster/env.sh
export HF_HUB_OFFLINE=1

echo "Node: $(hostname)   GPU: $(nvidia-smi --query-gpu=name --format=csv,noheader)"
python scripts/analysis/simulate_rerank.py "$@" --corpus "$TRQA_CORPUS"
