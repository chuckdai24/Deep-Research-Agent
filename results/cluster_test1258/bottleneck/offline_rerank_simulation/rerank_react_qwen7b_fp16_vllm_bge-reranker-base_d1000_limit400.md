# Offline re-ranking: react_qwen7b_fp16_vllm, BAAI/bge-reranker-base, depth 1000

Questions: 400 (first 400); Search steps: 1384.
The agent's queries are unchanged; each step's top 1000 passages are re-scored by the cross-encoder.
Recall of the union over the steps of a question of each step's top k (k = 3 is what the agent saw), mean over
questions, in %.

| top k per step | passage recall before | passage recall after | entity recall before | entity recall after |
|---|---|---|---|---|
| 1 | 0.79 | 1.89 | 2.82 | 4.32 |
| 3 | 1.43 | 3.11 | 3.97 | 6.12 |
| 5 | 2.11 | 3.95 | 4.87 | 7.80 |
| 10 | 2.90 | 5.64 | 6.56 | 10.71 |
| 20 | 4.36 | 7.30 | 8.91 | 14.80 |

Re-ranking time: 1.46 s per step (1000 passages, batch 128, max_length 256, cuda); 33.6 min in total.
