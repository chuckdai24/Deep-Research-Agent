# Offline re-ranking: react_qwen7b_fp16_vllm, cross-encoder/ms-marco-MiniLM-L-6-v2, depth 1000

Questions: 400 (first 400); Search steps: 1384.
The agent's queries are unchanged; each step's top 1000 passages are re-scored by the cross-encoder.
Recall of the union over the steps of a question of each step's top k (k = 3 is what the agent saw), mean over
questions, in %.

| top k per step | passage recall before | passage recall after | entity recall before | entity recall after |
|---|---|---|---|---|
| 1 | 0.79 | 1.87 | 2.82 | 6.08 |
| 3 | 1.43 | 3.08 | 3.97 | 8.32 |
| 5 | 2.11 | 4.04 | 4.87 | 10.69 |
| 10 | 2.90 | 5.71 | 6.56 | 14.00 |
| 20 | 4.36 | 7.48 | 8.91 | 16.90 |

Re-ranking time: 0.58 s per step (1000 passages, batch 128, max_length 256, cuda); 13.3 min in total.
