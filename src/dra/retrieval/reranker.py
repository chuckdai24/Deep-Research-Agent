"""
Cross-encoder re-ranking (Phase 2, experiment 1).
交叉编码器重排（Phase 2，实验 1）。

A cross-encoder reads the query and one passage together and gives one relevance score. It is much slower than
the dense retriever (one model call per pair), so it only re-orders the dense retriever's top results.
Used online by StepRetriever (script 05 --reranker) and offline by scripts/analysis/simulate_rerank.py; both build the
passage text with passage_text(), so the scores are the same.
交叉编码器把查询和一个段落放在一起读，给出一个相关性分数。它比稠密检索慢得多（每一对调用一次模型），
所以只给稠密检索器的前若干个结果重新排序。在线由 StepRetriever 使用（脚本 05 --reranker），离线由
scripts/analysis/simulate_rerank.py 使用；两者都用 passage_text() 构造段落文字，所以分数相同。
"""

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from .. import config


def passage_text(doc):
    """
    "title: text" of a passage record: {"title", "contents"} (original corpus format), or "contents" whose first
    line is the title (exported format).
    段落记录的 "标题: 正文"：{"title", "contents"}（原始语料格式），或第一行是标题的 "contents"（导出格式）。
    """
    if "title" in doc:
        title, text = doc["title"], doc["contents"]
    else:
        title, _, text = doc["contents"].partition("\n")
    return f"{title}: {text}"


class Reranker:
    """A cross-encoder: one relevance score per (query, passage) pair.   交叉编码器：每对（查询，段落）一个分数。"""

    def __init__(
        self,
        model_name=config.RERANKER_MODEL,
        max_length=config.RERANK_MAX_LENGTH,
        batch_size=config.RERANK_BATCH_SIZE,
        device=None,
    ):
        """
        max_length: tokens per (query, passage) pair; longer passages are cut (the query is kept).
            每对（查询，段落）的 token 数；更长的段落会被截断（查询保留）。
        device: default "cuda" if there is a GPU (with vLLM: the first GPU, next to the model's share).
            默认有 GPU 时用 "cuda"（用 vLLM 时：第一块 GPU，和模型的那一份放在一起）。
        """
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.tokenizer = AutoTokenizer.from_pretrained(model_name)
        # fp16 on the GPU (as in the offline simulation), fp32 on the CPU.
        # GPU 上 fp16（与离线模拟相同），CPU 上 fp32。
        dtype = torch.float16 if self.device.startswith("cuda") else torch.float32
        self.model = AutoModelForSequenceClassification.from_pretrained(model_name, dtype=dtype)
        self.model = self.model.to(self.device).eval()
        self.max_length = max_length
        self.batch_size = batch_size

    @torch.no_grad()
    def score(self, query, passages):
        """Scores of the passage texts for the query, in the same order.   各段落文字对查询的分数，顺序不变。"""
        scores = []
        for i in range(0, len(passages), self.batch_size):
            batch = passages[i : i + self.batch_size]
            enc = self.tokenizer(
                [query] * len(batch),
                batch,
                padding=True,
                truncation="only_second",
                max_length=self.max_length,
                return_tensors="pt",
            ).to(self.device)
            logits = self.model(**enc).logits
            # One output (relevance score), or two (not relevant / relevant): use the last one.
            # 一个输出（相关性分数），或两个（不相关 / 相关）：取最后一个。
            scores.extend(logits[:, -1].float().cpu().tolist())
        return scores
