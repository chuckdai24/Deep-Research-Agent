# Ranks of relevant passages and entities: react_qwen7b_fp16_vllm

Questions: 1258 (without any Search: 3, counted as recall 0).
Relevant entities: 11332; relevant passages: 19345. Recall values are means over questions, in %.

## A. Merged ranking (runs/react_qwen7b_fp16_vllm.trec, the official merge of all steps)

| k | passage recall | entity recall |
|---|---|---|
| @1 | 0.02 | 0.19 |
| @3 | 0.33 | 1.10 |
| @5 | 0.57 | 1.72 |
| @10 | 1.21 | 2.87 |
| @20 | 2.19 | 4.63 |
| @50 | 4.21 | 7.96 |
| @100 | 6.36 | 11.69 |
| @1000 | 20.58 | 34.59 |
| all | 20.58 | 34.59 |

## B. If every Search step showed its top k (union over the steps of a question, same queries)

k = 3 is what the model saw in a run without --skip_seen. Larger k assumes the model would have issued the
same queries, which is not guaranteed.

| top k per step | distinct passages per question | passage recall | entity recall |
|---|---|---|---|
| 1 | 2.1 | 0.32 | 1.18 |
| 3 | 6.1 | 0.83 | 1.94 |
| 5 | 10.1 | 1.21 | 2.53 |
| 10 | 20.0 | 2.06 | 4.08 |
| 20 | 39.6 | 3.46 | 6.47 |
| 50 | 98.0 | 5.88 | 10.94 |
| 100 | 195.3 | 8.51 | 15.76 |
| 1000 | 1898.8 | 25.20 | 41.11 |

## C. Best rank over all steps of a question

| best rank | entities | % entities | passages | % passages |
|---|---|---|---|---|
| 1-3 | 148 | 1.3 | 121 | 0.6 |
| 4-5 | 46 | 0.4 | 45 | 0.2 |
| 6-10 | 129 | 1.1 | 117 | 0.6 |
| 11-20 | 224 | 2.0 | 216 | 1.1 |
| 21-50 | 461 | 4.1 | 433 | 2.2 |
| 51-100 | 525 | 4.6 | 485 | 2.5 |
| 101-1000 | 2871 | 25.3 | 3181 | 16.4 |
| not in top 1000 | 6928 | 61.1 | 14747 | 76.2 |
