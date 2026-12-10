# Dev-set results (dev400, AutoDL)

Copies of all Phase 2 round 2 runs on the dev set, grouped by the bottleneck each configuration targets.
Originals on AutoDL: `results/generation/phase2_r2_autodl/`, `results/analysis/autodl_dev_*`,
`results/autodl_logs/`.

**Setup.** 400 questions drawn once with a fixed seed from the TRQA-Wiki2 validation set
(`dev/queries_wiki2_dev400.jsonl`, qrels `dev/trec_qrels_wiki2_dev400.txt`, made by `scripts/make_dev_subset.py`).
One RTX 2080 Ti (22 GB) on AutoDL. Contriever (official index) on the partial corpus; Qwen2.5-7B-Instruct, vLLM,
fp16, seed 42. Every ReAct configuration also uses `--max_prompt_tokens 11000` (forced answer when a prompt is
longer) and `--save_prompts`. The switches of each configuration are in `cluster/phase2_configs.sh`. Compare only
runs from this folder with each other (the test-set runs in `results/cluster_test1258/` use other hardware and
other questions).

**Files.** Each configuration folder has:
- `dev_<config>.jsonl`: one line per question (prediction, scores, reasoning path, shown passage ids, prompts)
- `dev_<config>_summary.json`: EM, SM 1/5/10/20/50/90 %, behaviour, entity recall of the merged ranking
- `dev_<config>.out`: run log (ReAct configurations only; there is none for the two single-step runs)
- single-step runs only: the summary has an extra `lenient` block, scored with answers accepted also without the
  `<answer>` tag (the official scoring does not)

`comparisons/`: `autodl_dev_<A>_vs_<B>.md` = question-by-question comparison of run A and run B with an exact
McNemar test (p-values uncorrected); `.csv` = both runs side by side, one row per question.
`autodl_dev_single_vs_oracle.md` compares single-step retrieval with the oracle.
Further tables (what the model was shown, answer types, accuracy among numeric answers):
`python scripts/analysis_tables.py --qrels dev/trec_qrels_wiki2_dev400.txt name=path ...`

## Groups

Where the relevant entities of the baseline end up (test set, `results/cluster_test1258/bottleneck/`): 61.1% are
never in any Search's top 1000, 37.6% are retrieved at rank 4–1000 but not shown (the model sees the top 3),
1.3% are shown. Groups A–C are compared with `baseline`; group D with `rerank`.

| Folder | Configuration | What it changes |
|---|---|---|
| `0_diagnosis/` | `single_retrieval` | single-step retrieval, top 50 passages, one LLM call |
| | `oracle_single` | single step with all relevant passages given (upper bound) |
| `baseline/` | `baseline` | official ReAct (top 3 per Search) |
| `A_change_queries/` (evidence never retrieved) | `controller` | reminder to search differently after every Search without a new document |
| | `memory_v2` | memory block at the end of the prompt: question, documents found so far, hint (also relevant to group C) |
| `B1_show_more/` (retrieved, not shown) | `topk5`, `topk10` | 5 / 10 passages per Search |
| | `skip_passage` | a passage is never shown twice |
| | `skip_document` | no passage of a document shown in an earlier Search |
| `B2_rerank/` (retrieved, not shown) | `rerank` | MiniLM-L-6 cross-encoder re-ranks each Search's top 1000 |
| `C_change_context/` (shown, not used) | `compress_step` | each Search's passages replaced by an LLM summary |
| | `compress_cumulative` | one knowledge text, updated by the LLM after every Search |
| `D_on_top_of_rerank/` | `rerank_skip` | rerank + skip_passage |
| | `rerank_topk5` | rerank + 5 passages per Search |
| | `rerank_topk5_skip` | rerank + 5 passages + skip_passage |

Not included: `oracle_react` (all relevant passages in ReAct round 1) finished with EM 16.50 and 6.97 s per
question, but its output files were deleted by mistake.
