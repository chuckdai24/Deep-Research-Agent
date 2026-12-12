#!/bin/bash
# Offline fusion simulation (scripts/analysis/simulate_fusion.py): BM25 (Java, Anserini) + Contriever fused with RRF,
# optionally re-ranked by the cross-encoder on one GPU. No LLM.
# 离线融合模拟（scripts/analysis/simulate_fusion.py）：BM25（Java，Anserini）与 Contriever 用 RRF 融合，
# 可选再用交叉编码器在一块 GPU 上重排。不需要 LLM。
#
# One-time downloads on the login node (GPU nodes stay offline) / 先在登录节点下载一次（GPU 节点不联网）:
#     source cluster/env.sh
#     # official BM25 index of the partial corpus, 4.8 GB, same pinned revision as the Contriever index
#     # 官方 partial 语料 BM25 索引，4.8 GB，与 Contriever 索引固定同一版本
#     hf download "$TRQA_HF_REPO" --repo-type dataset --revision "$TRQA_HF_REVISION" \
#         --include "indices/wiki_partial/bm25_partial/*" --local-dir "$MYDATA/trqa_experiments"
#     # Anserini 2.0.0 (Lucene 10.4.0, the version the index was built with), 171 MB; check the SHA-1
#     # Anserini 2.0.0（Lucene 10.4.0，与建索引时的版本相同），171 MB；核对 SHA-1
#     mkdir -p "$MYDATA/anserini"
#     wget -P "$MYDATA/anserini" https://repo1.maven.org/maven2/io/anserini/anserini/2.0.0/anserini-2.0.0-fatjar.jar
#     echo "0fd8b867c4253e19aea5c5d8b15f82a58af11e8e  $MYDATA/anserini/anserini-2.0.0-fatjar.jar" | sha1sum -c
#
# Submit from the repo root; arguments after the script go to simulate_fusion.py / 在仓库根目录提交，后面的参数传给脚本：
#     sbatch cluster/fusion_sim.sbatch runs/react_qwen7b_fp16_vllm --limit 400 --rerank
#     sbatch --time=00:30:00 cluster/fusion_sim.sbatch runs/react_qwen7b_fp16_vllm --limit 20 --rerank   # quick test
#
# Resources: csedu-small (1 GPU, 6 CPUs, 15 GB, at most 4 h). JVM heap 8 GB (the index itself is memory-mapped);
# the texts to re-rank are kept in memory, a few GB.
# 资源：csedu-small（1 块 GPU、6 个 CPU、15 GB、最多 4 小时）。JVM 堆 8 GB（索引本身按内存映射读取）；
# 要重排的段落文字放在内存里，几个 GB。
#SBATCH --partition=csedu
#SBATCH --account=csedui00041
#SBATCH --qos=csedu-small
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=6
#SBATCH --mem=15G
#SBATCH --time=04:00:00
#SBATCH --job-name=fusion_sim
#SBATCH --output=results/%x-%j.out

set -eo pipefail
cd "$SLURM_SUBMIT_DIR"
source cluster/env.sh
export HF_HUB_OFFLINE=1

ANSERINI_JAR="${ANSERINI_JAR:-$MYDATA/anserini/anserini-2.0.0-fatjar.jar}"
BM25_INDEX="${BM25_INDEX:-$MYDATA/trqa_experiments/indices/wiki_partial/bm25_partial}"

echo "Node: $(hostname)   GPU: $(nvidia-smi --query-gpu=name --format=csv,noheader)"
java -version
python scripts/analysis/simulate_fusion.py "$@" --anserini_jar "$ANSERINI_JAR" --bm25_index "$BM25_INDEX" \
    --java_heap 8g --corpus "$TRQA_CORPUS"
