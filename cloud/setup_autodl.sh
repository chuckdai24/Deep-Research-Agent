#!/bin/bash
# One-time setup of an AutoDL instance: the venv with the cluster's exact package versions, the models and the
# official index. Safe to run again (finished steps are skipped).
# AutoDL 实例的一次性配置：与集群包版本完全相同的 venv、模型和官方索引。可以重复运行（已完成的步骤会跳过）。
#
# Before / 之前：
#   1. Rent the instance with an official base image (Miniconda, Python 3.10, CUDA 12.x; not a community image).
#      The setup steps need no GPU: AutoDL's no-GPU mode (if offered) is cheaper for them.
#      用官方基础镜像租实例（Miniconda、Python 3.10、CUDA 12.x；不用社区镜像）。配置步骤不需要 GPU：如果有无卡模式，
#      用它做这些步骤更便宜。
#   2. Clone the private repository with a read-only GitHub token (fine-grained, only this repository,
#      Contents: Read-only), in the AutoDL terminal:
#      用只读 GitHub 令牌 clone 私有仓库（fine-grained，只限这个仓库，Contents: Read-only），在 AutoDL 终端里：
#          cd /root
#          git clone https://<token>@github.com/diegoruedaa/group18-project.git
#          cd group18-project && git checkout phase_2
#   3. Upload the corpus (3.8 GB, only on the cluster) to /root/autodl-tmp/trqa/ (file name as in
#      cloud/env_autodl.sh). On the cluster, note its checksum to compare:  sha256sum "$TRQA_CORPUS"
#      上传语料（3.8 GB，只在集群上有）到 /root/autodl-tmp/trqa/（文件名见 cloud/env_autodl.sh）。在集群上记下它的
#      校验和用来比对：sha256sum "$TRQA_CORPUS"
#
# Run / 运行：
#     bash cloud/setup_autodl.sh
# Afterwards (optional): shut the instance down and "save image" in the AutoDL console; the venv on the system
# disk is then ready on the next instance (the data disk is kept while the instance is not released).
# 之后（可选）：关机，在 AutoDL 控制台"保存镜像"；系统盘上的 venv 下次开机就是现成的（实例不释放，数据盘就一直在）。

set -eo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/env_autodl.sh"
cd "$REPO_DIR"
mkdir -p "$MYDATA" "$HF_HOME" "$PIP_CACHE_DIR"

echo "== 0. Submodule external/total-recall-qa (the official answer metric is loaded from it)"
# A plain git clone leaves it empty; 05 then fails when scoring (FileNotFoundError: generation_eval_metrics.py).
# 普通的 git clone 不会拉取它；那样 05 在判分时会失败（FileNotFoundError: generation_eval_metrics.py）。
git submodule update --init external/total-recall-qa
test -f external/total-recall-qa/c5_task_evaluation/metrics/generation_eval_metrics.py

echo "== 1. venv $VENV with the cluster's package versions (cloud/requirements-vllm.lock)"
# The cluster used Python 3.10.12; the lock file was made there.   集群用的是 Python 3.10.12；锁定文件是在那里生成的。
python3 --version
if [ ! -f "$VENV/bin/activate" ]; then
    python3 -m venv "$VENV"
fi
# shellcheck disable=SC1091
source "$VENV/bin/activate"
pip install --upgrade pip
# The "-e git+ssh://...#egg=dra" line is our own package installed from the cluster's clone: skipped here and
# installed from this clone instead (no dependencies: they are all in the lock file).
# "-e git+ssh://...#egg=dra" 这一行是集群上从仓库安装的我们自己的包：这里跳过，改为从这里的仓库安装
# （不装依赖：依赖都在锁定文件里）。
grep -v '^-e ' cloud/requirements-vllm.lock > "$MYDATA/requirements-vllm.txt"
pip install -r "$MYDATA/requirements-vllm.txt"
pip install --no-deps -e "$REPO_DIR"
python -c "import vllm, torch, transformers, faiss, dra; print('vllm', vllm.__version__, '| torch', torch.__version__, '| transformers', transformers.__version__, '| faiss', faiss.__version__)"

echo "== 2. Models into $HF_HOME (via $HF_ENDPOINT)"
hf download facebook/contriever-msmarco
hf download cross-encoder/ms-marco-MiniLM-L-6-v2
hf download Qwen/Qwen2.5-7B-Instruct

echo "== 3. Official Contriever index -> $TRQA_CONTRIEVER_INDEX"
if [ ! -f "$TRQA_CONTRIEVER_INDEX" ]; then
    hf download "$TRQA_HF_REPO" "$TRQA_INDEX_FILE" \
        --repo-type dataset \
        --revision "$TRQA_HF_REVISION" \
        --local-dir "$MYDATA/trqa_experiments"
fi
SIZE=$(stat -c %s "$TRQA_CONTRIEVER_INDEX")
if [ "$SIZE" != "$TRQA_INDEX_BYTES" ]; then
    echo "index size $SIZE, expected $TRQA_INDEX_BYTES: incomplete download, delete it and run again" >&2
    exit 1
fi
echo "index size OK ($SIZE bytes)"

echo "== 4. Corpus $TRQA_CORPUS"
if [ ! -f "$TRQA_CORPUS" ]; then
    echo "missing: upload it first (step 3 at the top of this script)" >&2
    exit 1
fi
ls -lh "$TRQA_CORPUS"
echo "sha256 (compare with sha256sum on the cluster):"
sha256sum "$TRQA_CORPUS"

echo "== 5. Disks"
# The pip cache is only needed while installing.   pip 缓存只在安装时需要。
rm -rf "$PIP_CACHE_DIR"
df -h / /root/autodl-tmp
echo "== Done. Run the experiments with: bash cloud/run_autodl.sh smoke"
