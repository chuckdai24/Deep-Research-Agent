#!/bin/bash
# vLLM test on the csedu cluster: does Qwen2.5-7B-Instruct run with vLLM on 2x RTX 2080 Ti, and how fast?
# csedu 集群上的 vLLM 测试：Qwen2.5-7B-Instruct 能否用 vLLM 在 2 块 RTX 2080 Ti 上运行，速度如何？
#
# Needs cluster/setup_vllm.sh once (separate venv). Submit from the repo root:
# 需要先运行一次 cluster/setup_vllm.sh（单独的 venv）。在仓库根目录提交：
#     sbatch cluster/vllm_test.sbatch
#     sbatch cluster/vllm_test.sbatch --enforce_eager        # if loading fails / 加载失败时试试
#     sbatch cluster/vllm_test.sbatch --skip_single          # only the ReAct batch / 只跑 ReAct 那批
#
# Output: results/vllm_test-<job id>.out only (a test: delete it, do not commit it).
# 输出：只有 results/vllm_test-<作业号>.out（这是测试：看完删掉，不要提交）。
#SBATCH --partition=csedu
#SBATCH --account=csedui00041
#SBATCH --qos=csedu-normal
#SBATCH --gres=gpu:2
#SBATCH --cpus-per-task=12
#SBATCH --mem=30G
#SBATCH --time=01:00:00
#SBATCH --job-name=vllm_test
#SBATCH --output=results/%x-%j.out

set -eo pipefail

cd "$SLURM_SUBMIT_DIR"
source cluster/env.sh
deactivate 2>/dev/null || true
source "$MYDATA/venv-vllm/bin/activate"

# Model already in $HF_HOME; never go online from a GPU node.   模型已在 $HF_HOME；GPU 节点上不联网。
export HF_HUB_OFFLINE=1
# vLLM and Triton compile kernels and cache them; keep those caches out of the small home folder.
# vLLM 和 Triton 会编译并缓存计算内核；把缓存放到个人数据文件夹，不占 home 的小空间。
export VLLM_CACHE_ROOT="$MYDATA/vllm_cache"
export TRITON_CACHE_DIR="$MYDATA/triton_cache"

echo "Node: $(hostname)"
nvidia-smi --query-gpu=index,name,memory.total,driver_version --format=csv,noheader

# -u: print at once instead of buffering, so the .out file shows progress while the job runs.
# -u：立即输出、不缓冲，这样作业运行时 .out 文件里就能看到进度。
python -u scripts/tools/vllm_test.py --corpus_path "$TRQA_CORPUS" "$@"

sstat -j "$SLURM_JOB_ID.batch" --format=MaxRSS 2>/dev/null || true
