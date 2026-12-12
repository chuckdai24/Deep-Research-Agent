"""
Dense retrieval: Contriever encoding + FAISS similarity search.
稠密检索：Contriever 编码 + FAISS 相似度搜索。

Flow / 流程：
    question text --(ContrieverEncoder)--> question vector
                  --(FAISS inner-product search)--> index positions
                  --(passage_ids lookup)--> ranked passage ids
    问题文字 --(ContrieverEncoder)--> 问题向量 --(FAISS 内积搜索)--> 索引位置 --(查 passage_ids)--> 段落 id 排名

A small step-by-step demo with 1 question and 4 passages: Project/demo_dense_retrieval.py (outside the repo).
1 个问题 + 4 个段落的逐步演示：Project/demo_dense_retrieval.py（在仓库外）。
"""

import time

import numpy as np
import torch
from tqdm import tqdm
from transformers import AutoModel, AutoTokenizer

from ..evaluation import entity_id
from .bm25 import RRF_K, rrf
from .reranker import passage_text


def mean_pooling(last_hidden_state, attention_mask):
    """
    Average the token vectors of each text into one vector (Contriever's pooling).
    把每段文字所有 token 的向量取平均，得到一个向量（Contriever 的池化方式）。

    attention_mask is 1 for real tokens and 0 for padding, so padding is left out of the average.
    Without it, a short question padded to the length of a long one in the same batch would get a
    different vector (in the demo, similarity to the right passage dropped from 0.81 to 0.25).
    attention_mask 真实 token 为 1、补齐的空位为 0，所以补齐的位置不参与平均。
    不用它的话，同一批里短问题被补齐到长问题的长度，向量就会变
    （演示中，与正确段落的相似度从 0.81 降到 0.25）。

    last_hidden_state: (batch, tokens, 768)    attention_mask: (batch, tokens)    返回 / returns: (batch, 768)
    """
    # unsqueeze(-1) ADDS a last dimension of size 1: (batch, tokens) -> (batch, tokens, 1).
    # When multiplied with (batch, tokens, 768), that 1 is broadcast (copied) to all 768 values,
    # so every value of a padding token becomes 0. .to(dtype) turns the 0/1 integers into numbers of the
    # same precision as the model output (fp32, or fp16 with use_fp16), so the pooling is computed in that
    # precision, exactly like the official pooling() (masked_fill on the model output).
    # unsqueeze(-1) 在最后【增加】一个大小为 1 的维度：(batch, tokens) -> (batch, tokens, 1)。
    # 和 (batch, tokens, 768) 相乘时，这个 1 会被广播（复制）到全部 768 个数，补齐位置的值都变成 0。
    # .to(dtype) 把整数 0/1 变成与模型输出相同精度的数（fp32，或 use_fp16 时的 fp16），
    # 让池化在同样的精度下计算，与官方 pooling()（直接在模型输出上 masked_fill）完全一致。
    mask = attention_mask.unsqueeze(-1).to(last_hidden_state.dtype)
    # Sum over the tokens (dim 1), then divide by the number of real tokens.
    # 在 token 维度（第 1 维）上求和，再除以真实 token 的个数。
    return (last_hidden_state * mask).sum(1) / mask.sum(1)


class ContrieverEncoder:
    """
    Contriever text encoder: text -> 768-dim vector.
    Contriever 文本编码器：文字 -> 768 维向量。

    Questions must be encoded exactly like the passages were when the index was built (same model,
    same pooling, same L2 normalisation); otherwise the two kinds of vectors are not comparable.
    After normalisation every vector has length 1, so the inner product used by the FAISS Flat index
    equals the cosine similarity.
    问题必须和建索引时的段落用完全相同的方式编码（同一模型、同样的池化、同样的 L2 归一化），
    否则两边的向量没法比较。归一化后每个向量长度为 1，FAISS Flat 索引的内积就等于余弦相似度。

    To match the official query encoder (c5_task_evaluation/src/retrieval_models_local.py, Encoder):
    no prefix for Contriever, mean pooling, L2 normalisation, and with use_fp16 the model in half precision.
    与官方编码问题的 Encoder 一致：Contriever 不加前缀、平均池化、L2 归一化；use_fp16 时模型用半精度。
    """

    def __init__(self, model_name, device=None, max_length=512, use_fp16=False):
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.max_length = max_length
        self.tokenizer = AutoTokenizer.from_pretrained(model_name)
        self.model = AutoModel.from_pretrained(model_name).to(self.device).eval()
        # Half precision (fp16), as in the official load_model(... use_fp16=True): model.half().
        # fp16 is only used on a GPU; on the CPU it is slow or unsupported, so full precision is kept there
        # (results may then differ very slightly from the official ones).
        # 半精度（fp16），与官方 load_model(... use_fp16=True) 的 model.half() 一致。
        # 只在 GPU 上使用；CPU 上 fp16 很慢或不支持，所以保持全精度（此时结果可能与官方有极细微的差别）。
        self.use_fp16 = use_fp16 and self.device != "cpu"
        if self.use_fp16:
            self.model = self.model.half()

    @torch.no_grad()  # inference only, no gradients: faster and less memory / 只推理不训练：更快、更省显存
    def encode(self, texts, batch_size=32):
        """
        Encode a list of texts into an (N, 768) float32 matrix; every row is L2-normalised.
        把文字列表编码成 (N, 768) 的 float32 矩阵，每行已 L2 归一化。
        """
        all_embs = []
        # No progress bar for a single batch (e.g. one ReAct search), otherwise the log fills up with bars.
        # 只有一批时（例如 ReAct 的一次搜索）不显示进度条，否则日志里会全是进度条。
        for i in tqdm(range(0, len(texts), batch_size), desc="encode", disable=len(texts) <= batch_size):
            batch = texts[i : i + batch_size]
            # a. Tokenise: text -> token ids. padding=True pads shorter texts so the batch forms one matrix,
            #    and also returns attention_mask (1 = real token, 0 = padding).
            #    分词：文字 -> token id。padding=True 把短的补齐成一个矩阵，同时返回 attention_mask。
            inputs = self.tokenizer(
                batch,
                max_length=self.max_length,
                padding=True,
                truncation=True,
                return_tensors="pt",
            ).to(self.device)
            # b. Model: one 768-dim vector per token; attention_mask tells it to ignore padding.
            #    过模型：每个 token 一个 768 维向量；attention_mask 让模型忽略补齐的空位。
            outputs = self.model(**inputs)
            # c. Mean pooling: one vector per text.   平均池化：每段文字一个向量。
            emb = mean_pooling(outputs.last_hidden_state, inputs["attention_mask"])
            # d. Normalise to length 1.               归一化：长度缩放为 1。
            emb = torch.nn.functional.normalize(emb, dim=-1)
            all_embs.append(emb.cpu().numpy())
        # Batches are appended in order, so row i of the result belongs to texts[i].
        # 各批按顺序追加，所以结果第 i 行对应 texts[i]。
        return np.concatenate(all_embs, axis=0).astype("float32")


class DenseRetriever:
    """
    FAISS index + position -> passage id table, searchable with plain text.
    FAISS 索引 + "位置 -> 段落 id"映射表，可以直接用文字检索。
    """

    def __init__(self, index_path, passage_ids, encoder, num_threads=None):
        """
        num_threads: CPU threads for FAISS search (None = FAISS's default). Needed with vLLM: when it starts
            its worker processes, vLLM sets OMP_NUM_THREADS=1 in this process if it is unset, and FAISS
            then searches with one core (job 12627045: ~170 s per ReAct question instead of 23 s).
            FAISS 检索用的 CPU 线程数（None = FAISS 默认值）。用 vLLM 时需要：vLLM 启动工作进程时，如果没有设置
            OMP_NUM_THREADS，会在本进程里把它设成 1，FAISS 于是只用一个核检索（作业 12627045：ReAct 每题约 170 秒，
            HF 版是 23 秒）。
        """
        import faiss

        if num_threads:
            faiss.omp_set_num_threads(num_threads)
        self.index = faiss.read_index(str(index_path))  # reads the whole index into memory (18 GB) / 整个读进内存
        self.passage_ids = passage_ids
        self.encoder = encoder
        # The table must match the index one-to-one, otherwise every result is mapped to the wrong passage.
        # Note: this only checks the count; a different line order would not be detected here.
        # 映射表必须与索引一一对应，否则每个结果都会翻译错。注意：这里只能检查数量，检查不出顺序错乱。
        assert len(passage_ids) == self.index.ntotal, (
            f"passage_ids ({len(passage_ids)}) does not match index size ({self.index.ntotal})"
        )

    def search_positions(self, queries, k=1000, batch_size=32):
        """
        Like search, but return index positions instead of passage ids: a list as long as queries,
        element i is [(position, score), ...] for queries[i], highest score first.
        Positions are needed to read the passage text with data.CorpusReader (position = corpus line).
        与 search 相同，但返回索引位置而不是段落 id：与 queries 等长的列表，第 i 个元素是
        queries[i] 的 [(位置, 分数), ...]，分数从高到低。用 data.CorpusReader 读段落原文时需要位置
        （位置 = 语料行号）。
        """
        # ① Encode: (n_queries, 768)                                     编码
        query_embs = self.encoder.encode(queries, batch_size=batch_size)
        # ② Search: inner product with every passage vector, keep the top k.
        #    Both results are (n_queries, k): positions in the index and their scores.
        #    搜索：与每个段落向量算内积，保留前 k 个。两个结果都是 (问题数, k)：索引位置和对应分数。
        scores, indices = self.index.search(query_embs, k)
        # ③ FAISS pads with -1 when it has fewer than k results; skip those.
        #    结果不足 k 个时 FAISS 用 -1 补位，跳过。
        return [
            [(int(idx), float(s)) for idx, s in zip(row_idx, row_scores, strict=True) if idx >= 0]
            for row_idx, row_scores in zip(indices, scores, strict=True)
        ]

    def search(self, queries, k=1000, batch_size=32):
        """
        Return the k most similar passages for every query.
        检索每个问题最相似的 k 个段落。

        Returns a list as long as queries; element i is [(passage_id, score), ...] for queries[i],
        sorted by score, highest first.
        返回与 queries 等长的列表，第 i 个元素是 queries[i] 的 [(段落 id, 分数), ...]，按分数降序。
        """
        # Search, then map positions to passage ids.   检索，再把位置翻译成段落 id。
        return [
            [(self.passage_ids[pos], s) for pos, s in hits]
            for hits in self.search_positions(queries, k=k, batch_size=batch_size)
        ]


class StepRetriever:
    """
    Retrieval for one step of a deep research agent (ReAct): one query in, passages with their text out.
    深度研究智能体（ReAct）每一步的检索：输入一个查询，返回带原文的段落。

    Same as the official BasicRAG._search_for_step (c5_task_evaluation/methods/retrieval_augmented_models.py,
    lines 61-77): retrieve the top eval_k (1000) passages, give the first topk (3) to the LLM, and keep
    the full ranking for retrieval evaluation.
    与官方 BasicRAG._search_for_step（retrieval_augmented_models.py 第 61-77 行）相同：检索前 eval_k（1000）个
    段落，前 topk（3）个交给 LLM，完整排序留作检索评估。

    Differences from the official retriever, none of which change the results:
    - the text of the top passages is read from the corpus file by line number (data.CorpusReader),
      instead of loading the whole corpus with HuggingFace datasets;
    - the ranking holds (passage id, score) pairs instead of full passage records, because only the
      ids are used for evaluation.
    与官方检索器的不同（都不影响结果）：
    - 前几个段落的原文按行号从语料文件里读（data.CorpusReader），而不是用 HuggingFace datasets
      把整个语料读进来；
    - 排序里存的是 (段落 id, 分数)，而不是完整的段落记录，因为评估只用到 id。
    """

    def __init__(
        self,
        dense_retriever,
        corpus_reader,
        topk=3,
        eval_k=1000,
        reranker=None,
        rerank_depth=None,
        sparse=None,
        rrf_k=RRF_K,
    ):
        """
        reranker: Phase 2 experiment 1, a reranker.Reranker (or anything with score(query, texts) -> scores).
            The top rerank_depth dense results (default: all eval_k) are re-ordered by its scores before the top
            topk are taken; the passages below keep their dense order. None = official dense ranking.
            Phase 2 实验 1，一个 reranker.Reranker（或任何有 score(query, texts) -> scores 的对象）。先按它的分数给
            稠密检索的前 rerank_depth 个结果（默认：全部 eval_k 个）重新排序，再取前 topk 个；更靠后的段落保持
            稠密检索的顺序。None = 官方的稠密检索排序。
        sparse: Phase 2 rank fusion, a bm25.BM25Retriever (or anything with search(query, k) -> passage ids). The
            top eval_k dense results and the top eval_k BM25 results are fused with Reciprocal Rank Fusion
            (bm25.rrf, constant rrf_k) and the top eval_k of the fusion replace the dense ranking; a reranker then
            re-orders the fused ranking. None = dense ranking only.
            Phase 2 排名融合，一个 bm25.BM25Retriever（或任何有 search(query, k) -> 段落 id 的对象）。稠密检索的前
            eval_k 个和 BM25 的前 eval_k 个用倒数排名融合（bm25.rrf，常数 rrf_k）合并，融合后的前 eval_k 个代替
            稠密检索的排序；有重排器时再给融合后的排序重排。None = 只用稠密检索。
        """
        self.dense = dense_retriever
        self.corpus = corpus_reader
        self.topk = topk
        self.eval_k = eval_k
        self.reranker = reranker
        self.rerank_depth = eval_k if rerank_depth is None else rerank_depth
        self.sparse = sparse
        self.rrf_k = rrf_k
        # Passage id -> index position, to put BM25 results (ids) next to the dense ones (positions); only with
        # fusion (5.9 million entries).   段落 id -> 索引位置，把 BM25 的结果（id）和稠密检索的结果（位置）放在一起；
        # 只在融合时建（590 万条）。
        self.position_of = None
        if sparse is not None:
            self.position_of = {pid: pos for pos, pid in enumerate(dense_retriever.passage_ids)}
        if not 0 < self.rerank_depth <= eval_k:
            raise ValueError(f"rerank_depth must be between 1 and eval_k ({eval_k}), got {self.rerank_depth}")
        # Details of the last search_for_step with a reranker (ReAct adds them to its search_log): the dense ranks
        # (1 = top) of the passages shown, and the seconds spent reading and scoring. Empty without a reranker.
        # 最近一次带重排的 search_for_step 的细节（ReAct 会写进 search_log）：展示的段落在稠密检索中的名次
        # （1 = 第一名），以及读段落和打分花的秒数。没有重排器时为空。
        self.last_info = {}
        # Every index position needs a corpus line; a different count means a different corpus file.
        # 每个索引位置都要对应一行语料；数量不同说明语料文件不对。
        assert len(corpus_reader) == dense_retriever.index.ntotal, (
            f"corpus lines ({len(corpus_reader)}) do not match index size ({dense_retriever.index.ntotal})"
        )

    def search_for_step(self, query, exclude=None, exclude_entities=None):
        """
        Returns (docs, ranked) / 返回 (docs, ranked)：
            docs    the top topk passage records, e.g. {"id", "title", "section", "contents"}  (for the LLM)
                    前 topk 个段落记录（交给 LLM）
            ranked  [(passage_id, score), ...] for the top eval_k, highest first  (for evaluation)
                    前 eval_k 个的 [(段落 id, 分数), ...]，分数从高到低（用于评估）

        exclude: passage ids that must not be shown again (Phase 2, --skip_seen passage). The ranking is walked
            from the top and these are skipped, so docs are the topk highest-ranked passages not in exclude
            (fewer if the eval_k results run out). ranked is not affected.
            不能再展示的段落 id（Phase 2，--skip_seen passage）。从排名最高处往下找并跳过它们，所以 docs 是不在
            exclude 里的排名最高的 topk 个（eval_k 个结果都用完了就少于 topk 个）。ranked 不受影响。
        exclude_entities: documents (evaluation.entity_id of a passage id) none of whose passages may be shown
            (Phase 2, --skip_seen document); skipped the same way.
            不能再展示其任何段落的文档（段落 id 的 evaluation.entity_id；Phase 2，--skip_seen document）；同样跳过。
        """
        self.last_info = {}
        hits = self.dense.search_positions([query], k=self.eval_k, batch_size=1)[0]
        if self.sparse is not None:
            hits = self._fuse(query, hits)
        texts = {}
        if self.reranker is not None:
            hits, texts = self._rerank(query, hits)
        ranked = [(self.dense.passage_ids[pos], score) for pos, score in hits]
        if exclude:
            hits = [(pos, score) for pos, score in hits if self.dense.passage_ids[pos] not in exclude]
        if exclude_entities:
            hits = [
                (pos, score) for pos, score in hits if entity_id(self.dense.passage_ids[pos]) not in exclude_entities
            ]
        docs = []
        for pos, _score in hits[: self.topk]:
            doc = texts[pos] if pos in texts else self.corpus.get(pos)
            # Safety check: the line read must be the passage the index points to.
            # 安全检查：读出来的这一行必须是索引指向的那个段落。
            if doc["id"] != self.dense.passage_ids[pos]:
                raise ValueError(f"corpus line {pos} has id {doc['id']}, expected {self.dense.passage_ids[pos]}")
            docs.append(doc)
        if self.reranker is not None:
            dense_rank = self.last_info.pop("_dense_rank")
            # Rank before re-ranking: in the dense ranking, or in the fused one with fusion.
            # 重排之前的名次：稠密检索排序中的名次，融合时是融合排序中的名次。
            key = "fused_ranks" if self.sparse is not None else "dense_ranks"
            self.last_info[key] = [dense_rank[d["id"]] for d in docs]
        if self.sparse is not None:
            source = self.last_info.pop("_source_ranks")
            # [dense rank, BM25 rank] of each shown passage (None = not in that top eval_k).
            # 每个展示段落的 [稠密检索名次, BM25 名次]（None = 不在那个前 eval_k 里）。
            self.last_info["source_ranks"] = [list(source[d["id"]]) for d in docs]
        return docs, ranked

    def _fuse(self, query, hits):
        """
        Fuse the dense hits with BM25's top eval_k by RRF. Returns the top eval_k of the fusion as (position,
        RRF score) pairs. BM25 ids that are not in the corpus file are left out and counted (there should be none:
        the official BM25 and Contriever indices are built from the same corpus).
        用 RRF 把稠密检索结果和 BM25 的前 eval_k 个合并。返回融合后的前 eval_k 个 (位置, RRF 分数)。不在语料文件里的
        BM25 id 不要并计数（应该没有：官方 BM25 和 Contriever 索引来自同一份语料）。
        """
        start = time.perf_counter()
        dense_ids = [self.dense.passage_ids[pos] for pos, _ in hits]
        bm25_all = self.sparse.search(query, self.eval_k)
        bm25_ids = [pid for pid in bm25_all if pid in self.position_of]
        fused = rrf([dense_ids, bm25_ids], rrf_k=self.rrf_k)[: self.eval_k]
        dense_rank = {pid: r for r, pid in enumerate(dense_ids, start=1)}
        bm25_rank = {pid: r for r, pid in enumerate(bm25_ids, start=1)}
        self.last_info.update(
            {
                "_source_ranks": {pid: (dense_rank.get(pid), bm25_rank.get(pid)) for pid, _ in fused},
                "fusion_seconds": round(time.perf_counter() - start, 3),
                # Passages of the fused top eval_k that the dense top eval_k does not have.
                # 融合后的前 eval_k 个里，稠密检索前 eval_k 个没有的段落数。
                "fusion_new_passages": sum(pid not in dense_rank for pid, _ in fused),
                "bm25_unknown_ids": len(bm25_all) - len(bm25_ids),
            }
        )
        return [(self.position_of[pid], score) for pid, score in fused]

    def _rerank(self, query, hits):
        """
        Re-order the top rerank_depth hits by the reranker's scores (highest first; equal scores keep the dense
        order, as in scripts/analysis/simulate_rerank.py). Returns (hits, {position: passage record}) with the
        reranker's
        scores for the re-ordered part and, below it, the dense hits with their scores shifted to stay lower, so
        the scores still fall from top to bottom.
        按重排器的分数给前 rerank_depth 个结果重新排序（从高到低；分数相同时保持稠密检索的顺序，与
        scripts/analysis/simulate_rerank.py 相同）。返回 (hits, {位置: 段落记录})：重排部分用重排器的分数；后面的部分是
        稠密检索的结果，分数整体下移，使分数仍然从上到下递减。
        """
        start = time.perf_counter()
        top, rest = hits[: self.rerank_depth], hits[self.rerank_depth :]
        # Read in file order (fewer jumps in the corpus file).   按文件顺序读（在语料文件里少跳来跳去）。
        records = {pos: self.corpus.get(pos) for pos in sorted(pos for pos, _ in top)}
        for pos, doc in records.items():
            if doc["id"] != self.dense.passage_ids[pos]:
                raise ValueError(f"corpus line {pos} has id {doc['id']}, expected {self.dense.passage_ids[pos]}")
        read_seconds = time.perf_counter() - start
        scores = self.reranker.score(query, [passage_text(records[pos]) for pos, _ in top])
        order = sorted(range(len(top)), key=lambda i: -scores[i])
        reranked = [(top[i][0], float(scores[i])) for i in order]
        if rest:
            shift = min(s for _, s in reranked) - 1.0 - rest[0][1]
            reranked += [(pos, score + shift) for pos, score in rest]
        self.last_info.update(
            {
                "_dense_rank": {self.dense.passage_ids[pos]: r for r, (pos, _) in enumerate(hits, start=1)},
                "rerank_seconds": round(time.perf_counter() - start, 3),
                # Of which reading the passages from the corpus.   其中从语料读段落用的秒数。
                "rerank_read_seconds": round(read_seconds, 3),
            }
        )
        return reranked, records
