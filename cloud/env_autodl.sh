# Paths and settings on an AutoDL instance (the cloud counterpart of cluster/env.sh). Source it, do not run it:
#     source cloud/env_autodl.sh
# AutoDL 实例上的路径和设置（对应集群上的 cluster/env.sh）。用 source 引入，不要直接运行。
#
# AutoDL disks: the system disk (30 GB) is what "save image" keeps, so the venv goes there; the data disk
# /root/autodl-tmp (50 GB) keeps the large files (index, models, corpus) and is not part of the image.
# AutoDL 的硬盘：系统盘（30 GB）是"保存镜像"会保存的部分，所以 venv 放在系统盘；数据盘 /root/autodl-tmp（50 GB）
# 放大文件（索引、模型、语料），不属于镜像。

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export REPO_DIR

# Large files on the data disk.   大文件放在数据盘。
export MYDATA="${MYDATA:-/root/autodl-tmp/trqa}"
export HF_HOME="$MYDATA/hf_cache"
export PIP_CACHE_DIR="$MYDATA/pip_cache"
export VLLM_CACHE_ROOT="$MYDATA/vllm_cache"
export TRITON_CACHE_DIR="$MYDATA/triton_cache"

# HuggingFace is not reachable directly from China: download through the hf-mirror.com mirror. To use AutoDL's
# own network acceleration instead: export HF_ENDPOINT=https://huggingface.co; source /etc/network_turbo
# 国内无法直连 HuggingFace：通过镜像站 hf-mirror.com 下载。如果想改用 AutoDL 自带的网络加速：
# export HF_ENDPOINT=https://huggingface.co; source /etc/network_turbo
export HF_ENDPOINT="${HF_ENDPOINT:-https://hf-mirror.com}"

# Same data as on the cluster (cluster/env.sh): the official Contriever index at a fixed revision, and the
# partial corpus in its original format (uploaded by hand, see cloud/setup_autodl.sh).
# 与集群相同的数据（cluster/env.sh）：固定版本的官方 Contriever 索引，以及原始格式的 partial 语料（手动上传，
# 见 cloud/setup_autodl.sh）。
export TRQA_CORPUS="${TRQA_CORPUS:-$MYDATA/corpus_wikipedia_en-20251001_rewritten_partial.jsonl}"
export TRQA_HF_REPO=mahtaa/trqa_experiments
export TRQA_HF_REVISION=a95f566b9247e92317182f761b3b8dc67852cf7b
export TRQA_INDEX_FILE=indices/wiki_partial/contriever_partial/contriever_Flat.index
export TRQA_INDEX_BYTES=18156063789
export TRQA_CONTRIEVER_INDEX="${TRQA_CONTRIEVER_INDEX:-$MYDATA/trqa_experiments/$TRQA_INDEX_FILE}"
# Official BM25 index of the partial corpus (Lucene 10.4.0), for rank fusion; same pinned revision.
# partial 语料的官方 BM25 索引（Lucene 10.4.0），排名融合用；固定同一版本。
export TRQA_BM25_INDEX="${TRQA_BM25_INDEX:-$MYDATA/trqa_experiments/indices/wiki_partial/bm25_partial}"
# Anserini 2.0.0 fat jar (Lucene 10.4.0), to search that index.   检索这个索引用的 Anserini 2.0.0 fat jar。
export TRQA_ANSERINI_JAR="${TRQA_ANSERINI_JAR:-$MYDATA/anserini/anserini-2.0.0-fatjar.jar}"
# Java 21 for BM25 through Pyserini (installed by cloud/setup_fusion.sh); pyjnius finds it through JAVA_HOME.
# 通过 Pyserini 用 BM25 需要的 Java 21（cloud/setup_fusion.sh 安装）；pyjnius 通过 JAVA_HOME 找到它。
if [ -x /usr/lib/jvm/java-21-openjdk-amd64/bin/java ]; then
    export JAVA_HOME=/usr/lib/jvm/java-21-openjdk-amd64
    export PATH="$JAVA_HOME/bin:$PATH"
fi

# The venv with the cluster's exact package versions (cloud/requirements-vllm.lock), on the system disk.
# 与集群完全相同包版本的 venv（cloud/requirements-vllm.lock），放在系统盘。
export VENV="${VENV:-/root/venv-vllm}"
if [ -f "$VENV/bin/activate" ]; then
    # shellcheck disable=SC1091
    source "$VENV/bin/activate"
fi

# FAISS threads for live retrieval. Not "all CPUs": in a container the CPU count Python sees can be the whole
# host's, far more than the instance may use, which makes every search very slow. Set to the instance's cores.
# 运行中检索用的 FAISS 线程数。不用"全部 CPU"：容器里 Python 看到的 CPU 数可能是整台宿主机的，远多于实例
# 能用的，会让每次检索都变得很慢。设成实例的核数。
export FAISS_THREADS="${FAISS_THREADS:-8}"
