#!/bin/bash
# One-time setup of a separate venv with vLLM, for --backend vllm (cluster/step1_2_*.sbatch) and
# cluster/vllm_test.sbatch. Run on the login node, repo root:
# 为 --backend vllm（cluster/step1_2_*.sbatch）和 cluster/vllm_test.sbatch 建一个单独的 vLLM venv（一次性）。
# 在登录节点、仓库根目录下运行：
#     bash cluster/setup_vllm.sh
#
# Separate venv ($MYDATA/venv-vllm): vLLM pins its own torch and transformers versions, which must not
# replace the ones in the main venv that our HF runs use.
# 单独的 venv（$MYDATA/venv-vllm）：vLLM 会锁定自己的 torch 和 transformers 版本，不能替换掉
# 我们 HF 运行所用的主 venv 里的版本。
#
# Another vLLM version / 换一个 vLLM 版本:
#     VLLM_VERSION=0.9.2 bash cluster/setup_vllm.sh
#
# Safe to run again. The model is not downloaded again: it is already in $HF_HOME (cluster/setup.sh).
# 可以重复运行。模型不会重新下载：它已经在 $HF_HOME 里（cluster/setup.sh）。

set -eo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$REPO_DIR/cluster/env.sh"
# env.sh activated the main venv; leave it before creating the vLLM one.
# env.sh 激活了主 venv；先退出它，再创建 vLLM 的 venv。
deactivate 2>/dev/null || true

VLLM_VERSION="${VLLM_VERSION:-0.10.1.1}"
VENV="$MYDATA/venv-vllm"

echo "== venv: $VENV"
if [ ! -f "$VENV/bin/activate" ]; then
    python3 -m venv "$VENV"
fi
source "$VENV/bin/activate"
pip install --upgrade pip

echo "== vllm==$VLLM_VERSION (brings its own torch, a few GB; pip cache in $PIP_CACHE_DIR)"
pip install "vllm==$VLLM_VERSION"
# vLLM 0.10.x only asks for transformers >= 4.55, so pip picks the newest 5.x, released after it and not
# tested with it. Keep 4.x, the series vLLM 0.10 was built against. For a newer vLLM, check its own pin.
# vLLM 0.10.x 只要求 transformers >= 4.55，所以 pip 会装最新的 5.x，而它比 vLLM 0.10 晚发布、没有一起测试过。
# 保持 4.x，即 vLLM 0.10 开发时用的版本。换更新的 vLLM 时要看它自己的版本要求。
if [[ "$VLLM_VERSION" == 0.10.* ]]; then
    pip install "transformers>=4.55,<5"
fi

# FAISS for ReAct's live search (same as pyproject.toml); it does not touch torch or transformers.
# ReAct 运行中检索要用的 FAISS（与 pyproject.toml 相同）；它不涉及 torch 和 transformers。
pip install "faiss-cpu>=1.13"

# Our package without its dependencies: the test only uses the pure-Python parts (config, data, prompts,
# methods, retrieval), and installing our torch/transformers pins here would fight with vLLM's.
# 只装我们的包、不装依赖：这里只用到不依赖特定版本的部分（config、data、prompts、methods、retrieval），
# 在这里装我们的 torch/transformers 版本会和 vLLM 的冲突。
pip install --no-deps -e "$REPO_DIR"

echo "== Installed:"
python -c "import vllm, torch, transformers; import faiss; print('vllm', vllm.__version__, '| torch', torch.__version__, '| transformers', transformers.__version__, '| faiss', faiss.__version__)"
