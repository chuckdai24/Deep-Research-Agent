"""
BM25 retrieval for rank fusion (Phase 2): the official BM25 index of the partial corpus, searched with Anserini.
排名融合用的 BM25 检索（Phase 2）：partial 语料的官方 BM25 索引，用 Anserini 检索。

Same settings as the official BM25Retriever (c5_task_evaluation/src/retrieval_models_local.py, line 437):
Pyserini's LuceneSearcher on the index, BM25 with k1 = 0.9 and b = 0.4
(scripts/analysis/simulate_fusion.py uses the same values). The index was built with Lucene 10.4.0, which only
Anserini 2.0.0 (Java 21) can read. Pyserini 2.0.0 wraps that Anserini but needs Python 3.12, and the vLLM venv
has 3.10, so Anserini's SimpleSearcher (the Java class LuceneSearcher wraps) is called directly through pyjnius,
from the Anserini 2.0.0 fat jar. pyjnius is imported only when a BM25Retriever is made, so nothing else needs it.
与官方 BM25Retriever（retrieval_models_local.py 第 437 行）设置相同：在索引上用 Pyserini 的 LuceneSearcher，BM25 的
k1 = 0.9、b = 0.4（scripts/analysis/simulate_fusion.py 用的也是这两个值）。索引是用 Lucene 10.4.0 建的，
只有 Anserini 2.0.0（Java 21）能读。Pyserini 2.0.0 封装的就是这个 Anserini，但要求 Python 3.12，而 vLLM 的
venv 是 3.10，所以通过 pyjnius 直接调用 Anserini 2.0.0 fat jar 里的 SimpleSearcher（LuceneSearcher 封装的那个
Java 类）。只有创建 BM25Retriever 时才导入 pyjnius，其他代码不依赖它。
"""

from collections import defaultdict

BM25_K1 = 0.9
BM25_B = 0.4
# Reciprocal Rank Fusion constant (Cormack et al., SIGIR 2009), as in scripts/analysis/simulate_fusion.py.
# 倒数排名融合的常数（Cormack 等，SIGIR 2009），与 scripts/analysis/simulate_fusion.py 相同。
RRF_K = 60


class BM25Retriever:
    """
    BM25 over the official Lucene index: query in, passage ids out.
    官方 Lucene 索引上的 BM25：输入查询，输出段落 id。
    """

    def __init__(self, index_path, anserini_jar, k1=BM25_K1, b=BM25_B, java_heap="4g"):
        """
        anserini_jar: the Anserini 2.0.0 fat jar. The JVM starts on the first BM25Retriever of the process; its
            class path and heap are fixed from then on. JAVA_HOME must point to Java 21.
            Anserini 2.0.0 fat jar。进程里第一个 BM25Retriever 启动 JVM，之后类路径和堆大小就固定了。
            JAVA_HOME 必须指向 Java 21。
        """
        import jnius_config

        if not jnius_config.vm_running:
            # Same JVM options as Pyserini (the vector module is used by Lucene 10).   与 Pyserini 相同的 JVM 选项。
            jnius_config.add_options(f"-Xmx{java_heap}", "--add-modules=jdk.incubator.vector")
            jnius_config.set_classpath(str(anserini_jar))
        from jnius import autoclass

        self.searcher = autoclass("io.anserini.search.SimpleSearcher")(str(index_path))
        self.searcher.set_bm25(float(k1), float(b))
        self.k1, self.b = k1, b

    def search(self, query, k):
        """The top k passage ids, best first (fewer if the query matches fewer).   前 k 个段落 id，最好的在前。"""
        # One line, single spaces, as the offline simulation's topic file.
        # 变成一行、单个空格，与离线模拟的 topic 文件相同。
        query = " ".join((query or "").split())
        if not query:
            return []
        return [hit.docid for hit in self.searcher.search(query, k)]


def rrf(rankings, rrf_k=RRF_K, depth=None):
    """
    Reciprocal Rank Fusion: score(p) = sum over rankings of 1 / (rrf_k + rank of p), rank from 1, using the top
    depth of each ranking (all if None). Returns [(passage id, score)], highest first; equal scores are ordered by
    passage id, so the result does not depend on dict order (same as scripts/analysis/simulate_fusion.py).
    倒数排名融合：score(p) = 对每个排序求和 1 / (rrf_k + p 的名次)，名次从 1 开始，用每个排序的前 depth 个（None =
    全部）。返回 [(段落 id, 分数)]，分数从高到低；分数相同时按段落 id 排，结果不依赖字典顺序（与
    scripts/analysis/simulate_fusion.py 相同）。
    """
    score = defaultdict(float)
    for ids in rankings:
        for rank, pid in enumerate(ids if depth is None else ids[:depth], start=1):
            score[pid] += 1.0 / (rrf_k + rank)
    return [(pid, score[pid]) for pid in sorted(score, key=lambda pid: (-score[pid], pid))]
