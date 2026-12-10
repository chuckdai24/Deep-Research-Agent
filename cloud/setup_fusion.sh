#!/bin/bash
# One-time setup for rank fusion (configurations fusion, rerank_fusion) on an AutoDL instance, after
# cloud/setup_autodl.sh. Safe to run again: finished steps are skipped.
# 在 AutoDL 实例上为排名融合（配置 fusion、rerank_fusion）做的一次性准备，在 cloud/setup_autodl.sh 之后运行。
# 可以重复运行：已完成的步骤会跳过。
#
#     bash cloud/setup_fusion.sh
#
# 1. Java 21 (Anserini 2.0.0 / Lucene 10.4.0 needs exactly Java 21).
# 2. pyjnius (Python <-> Java) into the vLLM venv, and the Anserini 2.0.0 fat jar (171 MB, SHA-1 checked).
#    Not Pyserini: Pyserini 2.0.0 needs Python 3.12, the venv has 3.10 (see src/dra/retrieval/bm25.py).
# 3. The official BM25 index of the partial corpus (4.8 GB), same pinned revision as the Contriever index.
# 4. A test search.
# 1. Java 21（Anserini 2.0.0 / Lucene 10.4.0 必须用 Java 21）。
# 2. 把 pyjnius（Python 和 Java 之间的桥）装进 vLLM 的 venv，并下载 Anserini 2.0.0 fat jar（171 MB，核对 SHA-1）。
#    不用 Pyserini：Pyserini 2.0.0 要求 Python 3.12，venv 是 3.10（见 src/dra/retrieval/bm25.py）。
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

echo "==== 2. pyjnius + Anserini 2.0.0 fat jar"
pip install pyjnius
JAR_SHA1=0fd8b867c4253e19aea5c5d8b15f82a58af11e8e
if ! echo "$JAR_SHA1  $TRQA_ANSERINI_JAR" | sha1sum -c --quiet 2> /dev/null; then
    mkdir -p "$(dirname "$TRQA_ANSERINI_JAR")"
    # Maven Central, or the Aliyun mirror if Central is not reachable.   Maven 中央仓库，连不上就用阿里云镜像。
    JAR_PATH=io/anserini/anserini/2.0.0/anserini-2.0.0-fatjar.jar
    wget -O "$TRQA_ANSERINI_JAR" "https://repo1.maven.org/maven2/$JAR_PATH" \
        || wget -O "$TRQA_ANSERINI_JAR" "https://maven.aliyun.com/repository/public/$JAR_PATH"
    echo "$JAR_SHA1  $TRQA_ANSERINI_JAR" | sha1sum -c
fi

echo "==== 3. BM25 index"
df -h "$MYDATA"
hf download "$TRQA_HF_REPO" --repo-type dataset --revision "$TRQA_HF_REVISION" \
    --include "indices/wiki_partial/bm25_partial/*" --local-dir "$MYDATA/trqa_experiments"
du -sh "$TRQA_BM25_INDEX"

echo "==== 4. Test search"
python - <<'EOF'
import os

from dra.retrieval.bm25 import BM25Retriever

bm25 = BM25Retriever(os.environ["TRQA_BM25_INDEX"], os.environ["TRQA_ANSERINI_JAR"])
ids = bm25.search("Dr. Seuss children's books published in 1961", 5)
print("top 5:", ids)
assert ids, "BM25 returned nothing"
EOF
echo "==== done"
