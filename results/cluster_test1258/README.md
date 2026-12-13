# Test-set results (TRQA-Wiki2 test, 1258 questions, csedu cluster)

Copies of all results run on the cluster, renamed for readability (the jobs write the originals to
results/generation, results/analysis and results/*.out on the cluster, which are not committed). run_logs/: the
Python logs (all arguments, progress) of the runs. Retrieval: Contriever (official index) on the partial corpus. Reader:
Qwen2.5-7B-Instruct, fp16, seed 42. Each run folder has the per-question file (.jsonl: prediction, scores,
reasoning path, shown passage ids), the summary (_summary.json: EM, SM 1/5/10/20/50/90 %, behaviour, entity
recall) and the cluster job log (job_log.out: runtime, memory). "_mcnemar.md" = question-by-question comparison
with an exact McNemar test (p-values uncorrected); "_per_question.csv" = both runs side by side. The report
uses the official paired Wilcoxon signed-rank test instead (report/scripts/report_data.py).

## phase1/  Reproduction (compared with TRQA Tables 4 and 8)
- 1_retrieval: single-turn retrieval recall R@3/10/100/1000 (Table 4).
- 2_single_retrieval_hf / _vllm: single-step retrieval (top 50) + reader, HF transformers / vLLM backend.
  "_lenient_summary" also accepts answers without the <answer> tag (the official scoring does not).
- 3_react_hf: ReAct with the HF backend (the Phase 1 number in the report).

## baseline/  ReAct with the vLLM backend
Same method as phase1/3_react_hf, generated with vLLM. All Phase 2 runs use vLLM, so this is their baseline.

## bottleneck/
- baseline_rank_analysis.md: scripts/analysis/analyze_ranks.py on the baseline. Part C: best rank of each relevant
  entity over all Search steps of its question (each step's top 1000 was saved during the run). Of the 11,332
  relevant entities: not in any top 1000 = 6928 (61.1%), ranks 4-1000 = 4256 (37.6%), ranks 1-3 (shown to the
  model) = 148 (1.3%).
- offline_rerank_simulation/: scripts/analysis/simulate_rerank.py on the first 400 test questions of the baseline: the
  same queries, each step's top 1000 re-ranked by a cross-encoder (MiniLM-L-6 or bge-reranker-base), no LLM.

## phase2_round1/  memory, memory_skip, memory_skip_redirect (vs baseline)
First Phase 2 round; these configurations are only reproducible with the code of git tag phase2-v1.
memory_skip_redirect was resumed once (two job logs).

## phase2_rerank/  rerank (vs baseline)
ReAct + cross-encoder/ms-marco-MiniLM-L-6-v2 re-ranking each Search's top 1000 (configuration `rerank` in
cluster/phase2_configs.sh). Paired Wilcoxon signed-rank test vs baseline (as the official
significance_test.py, no correction): all 7 metrics (EM, SM 1/5/10/20/50/90) have p < 0.05.

## phase2_rerank_topk10/  rerank_topk10 (job 12714368)
rerank with 10 shown passages per Search instead of 3 (configuration `rerank_topk10`). Paired Wilcoxon
signed-rank test: vs baseline all 7 metrics p < 0.05 except SM5 (p = 0.07); vs rerank SM90 p = 0.006 (lower),
accumulated recall p < 0.05 (higher), the other metrics not significant.

## phase2_rerank_topk10_compress_cumulative/  rerank_topk10_compress_cumulative (job 12732941)
rerank_topk10 + cumulative compression: one list of facts, updated by the LLM after every Search (configuration
`rerank_topk10_compress_cumulative`). Paired Wilcoxon signed-rank test: vs baseline all 7 metrics p < 0.05; vs
rerank EM p = 0.26, SM 1/5/10/20/50/90 p < 0.05; vs rerank_topk10 EM p = 0.053, SM 1/5/10/20/50/90 p < 0.05,
accumulated recall p = 0.18.

## oracle_react/  oracle_react (job 12722316)
ReAct given all relevant passages of the question, at most 50 (prompt in report appendix A.5). Not tested.
