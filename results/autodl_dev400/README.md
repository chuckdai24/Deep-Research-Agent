# Dev-set results (dev400, AutoDL)

Copies of all Phase 2 runs on the dev set, in one folder per group of the report.
Originals on AutoDL: `results/generation/phase2_r2_autodl/`, `results/analysis/autodl_dev_*`,
`results/autodl_logs/`.

**Setup.** 400 questions drawn once with a fixed seed from the TRQA-Wiki2 validation set
(`dev/queries_wiki2_dev400.jsonl`, qrels `dev/trec_qrels_wiki2_dev400.txt`, made by `scripts/tools/make_dev_subset.py`).
One RTX 2080 Ti (22 GB) on AutoDL. Contriever (official index) on the partial corpus; Qwen2.5-7B-Instruct, vLLM,
fp16, seed 42. Every ReAct configuration also uses `--max_prompt_tokens 11000` (forced answer when a prompt is
longer) and `--save_prompts`. The switches of each configuration are in `cluster/phase2_configs.sh`. Compare only
runs from this folder with each other (the test-set runs in `results/cluster_test1258/` use other hardware and
other questions).

**Files.** Each configuration folder has:
- `dev_<config>.jsonl`: one line per question (prediction, scores, reasoning path, shown passage ids, prompts)
- `dev_<config>_summary.json`: EM, SM 1/5/10/20/50/90 %, behaviour, entity recall of the merged ranking
- `dev_<config>.out` or `job_log.out`: run log (ReAct configurations only; there is none for the two single-step
  runs)
- single-step runs only: the summary has an extra `lenient` block, scored with answers accepted also without the
  `<answer>` tag (the official scoring does not)

`comparisons/`: `autodl_dev_<A>_vs_<B>.md` = question-by-question comparison of run A and run B with an exact
McNemar test (p-values uncorrected); `.csv` = both runs side by side, one row per question. Only the first
round of configurations has such a file.

**Significance in the report.** The report follows the official
`external/total-recall-qa/c5_task_evaluation/significance_test.py`: two-sided paired Wilcoxon signed-rank test
over the questions, p < 0.05, no correction for multiple comparisons (plus a 95% bootstrap CI on the test set).
`python report/scripts/report_data.py` computes it for every configuration in this folder and writes
`report/report_data.md` and the tables in `report/tables/`.
`autodl_dev_single_vs_oracle.md` compares single-step retrieval with the oracle.
Further tables (what the model was shown, answer types, accuracy among numeric answers):
`python scripts/analysis/analysis_tables.py --qrels dev/trec_qrels_wiki2_dev400.txt name=path ...`

## Groups

Where the relevant entities of the baseline end up (test set, `results/cluster_test1258/bottleneck/`): 61.1% are
never in any Search's top 1000, 37.6% are retrieved at rank 4–1000 but not shown (the model sees the top 3),
1.3% are shown. Groups 2–4 are compared with `baseline`; group 5 with `rerank`.

| Folder | Configuration | What it changes |
|---|---|---|
| `0_diagnosis/` | `single_retrieval` | single-step retrieval, top 50 passages, one LLM call |
| | `oracle_single` | single step with all relevant passages given (upper bound) |
| `1_baseline/` | `baseline` | official ReAct (top 3 per Search) |
| `2_coverage/` (evidence never retrieved) | `controller` | reminder to search differently after every Search without a new document |
| | `fusion` | every Search also takes BM25's top 1000 (official index) and fuses it with Contriever's by RRF (k 60) |
| | `memory_v2` | memory block at the end of the prompt: question, documents found so far, hint (also relevant to group 4) |
| `3_exposure/` (retrieved, not shown) | `topk5`, `topk10` | 5 / 10 passages per Search |
| | `skip_passage` | a passage is never shown twice |
| | `skip_document` | no passage of a document shown in an earlier Search |
| | `rerank` | MiniLM-L-6 cross-encoder re-ranks each Search's top 1000 |
| `4_aggregation/` (shown, not used) | `compress_step` | each Search's passages replaced by an LLM summary |
| | `compress_cumulative` | one knowledge text, updated by the LLM after every Search |
| | `compress_step_facts` | as `compress_step`, but the LLM writes a list of facts and is told not to answer |
| | `compress_cumulative_facts` | as `compress_cumulative`, with a list of facts instead of a text |
| `5_combinations/` | `rerank_skip` | rerank + skip_passage |
| | `rerank_topk5` | rerank + 5 passages per Search |
| | `rerank_topk5_skip` | rerank + 5 passages + skip_passage |
| | `rerank_topk10` | rerank + 10 passages per Search |
| | `rerank_topk10_compress` | rerank + 10 passages + `compress_step_facts` |
| | `rerank_topk10_compress_cumulative` | rerank + 10 passages + `compress_cumulative_facts` |
| | `rerank_fusion` | rerank on the fused (Contriever + BM25) top 1000 |
| | `rerank_fusion_topk10` | rerank_fusion + 10 passages per Search |
| | `rerank_topk10_compress_cumulative_fusion` | rerank_topk10_compress_cumulative + rank fusion |

Names in the report: `memory_v2` = seen-document memory, `controller` = stagnation controller, `fusion` = rank
fusion. Folders = groups of the report: `2_coverage` = increasing retrieval coverage, `3_exposure` = improving
entity exposure, `4_aggregation` = evidence aggregation (compression; the report shows only the two `_facts`
variants, as step / cumulative compression), `5_combinations` = combining modifications.

Not included: `oracle_react` (all relevant passages in ReAct round 1) finished with EM 16.50 and 6.97 s per
question, but its output files were deleted by mistake.
