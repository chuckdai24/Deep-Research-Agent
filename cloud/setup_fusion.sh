#!/bin/bash
# One-time setup for rank fusion (configurations fusion, rerank_fusion) on an AutoDL instance, after
# cloud/setup_autodl.sh. Safe to run again: finished steps are skipped.
# 在 AutoDL 实例上为排名融合（配置 fusion、rerank_fusion）做的一次性准备，在 cloud/setup_autodl.sh 之后运行。
# 可以重复运行：已完成的步骤会跳过。
#
#     bash cloud/setup_fusion.sh
#
# 1. Java 21 (Pyserini 2.0.0 runs Anserini 2.0.0 / Lucene 10.4.0, which needs exactly Java 21).
# 2. Pyserini 2.0.0 into the vLLM venv with --no-deps, so the pinned torch / transformers / vllm stay as they are;
#    only pyjnius (Python <-> Java) is added. Pyserini's other dependencies are not needed for LuceneSearcher.
# 3. The official BM25 index of the partial corpus (4.8 GB), same pinned revision as the Contriever index.
# 4. A test search.
# 1. Java 21（Pyserini 2.0.0 用的是 Anserini 2.0.0 / Lucene 10.4.0，必须是 Java 21）。
# 2. 用 --no-deps 把 Pyserini 2.0.0 装进 vLLM 的 venv，锁定的 torch / transformers / vllm 都不变；只另装 pyjnius
#    （Python 和 Java 之间的桥）。LuceneSearcher 用不到 Pyserini 的其他依赖。
# 3. partial 语料的官方 BM25 索引（4.8 GB），与 Contriever 索引固定同一版本。
# 4. 试检索一次。

set -eo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/env_autodl.sh"

echo "==== 1. Java 21"
if [ ! -x /usr/lib/jvm/java-21-openjdk-amd64/bin/java ]; then
    apt-get update
    apt-get install -y openjdk-21-jdk-headless
fi
# cloud/env_autodl.sh sets JAVA_HOME and PATH to this Java for every later run.
# cloud/env_autodl.sh 会在以后每次运行时把 JAVA_HOME 和 PATH 设成这个 Java。
source "$(dirname "${BASH_SOURCE[0]}")/env_autodl.sh"
echo "JAVA_HOME=$JAVA_HOME"
java -version

echo "==== 2. Pyserini 2.0.0 (no dependencies) + pyjnius"
pip install --no-deps "pyserini==2.0.0"
pip install pyjnius
pip check || true   # shows what Pyserini would like; only the vLLM pins matter / 只看 vLLM 的锁定版本是否完好

echo "==== 3. BM25 index"
df -h "$MYDATA"
hf download "$TRQA_HF_REPO" --repo-type dataset --revision "$TRQA_HF_REVISION" \
    --include "indices/wiki_partial/bm25_partial/*" --local-dir "$MYDATA/trqa_experiments"
du -sh "$TRQA_BM25_INDEX"

echo "==== 4. Test search"
python - <<'EOF'
import os

from dra.retrieval.bm25 import BM25Retriever

bm25 = BM25Retriever(os.environ["TRQA_BM25_INDEX"])
ids = bm25.search("Dr. Seuss children's books published in 1961", 5)
print("top 5:", ids)
assert ids, "BM25 returned nothing"
EOF
echo "==== done"
