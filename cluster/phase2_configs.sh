# Phase 2 round 2: the configurations and their switches, shared by cluster/phase2_submit.sh (SLURM) and
# cloud/run_autodl.sh (AutoDL), so both run exactly the same settings. Sourced, not run.
# Phase 2 第二轮：各配置及其开关，由 cluster/phase2_submit.sh（SLURM）和 cloud/run_autodl.sh（AutoDL）共用，
# 保证两边的设置完全相同。用 source 引入，不单独运行。

# All configurations, in the order they are run when none are named.   不指定配置时，按这个顺序运行全部配置。
P2_ALL=(baseline rerank topk5 topk10 memory_v2 controller skip_passage skip_document compress_step
    compress_cumulative oracle_react)

# Round 3: combinations on top of rerank (compare with rerank, not baseline). Not in P2_ALL: name them.
# 第三轮：在 rerank 基础上的组合（和 rerank 比，不和 baseline 比）。不在 P2_ALL 里，运行时要写出名字。
P2_COMBOS=(rerank_skip rerank_topk5 rerank_topk5_skip rerank_topk10)

# Round 3 controls for compression (group C). The round 2 prompts were flawed: step judged relevance against the
# whole aggregation question and wrote "No relevant information" for passages that held part of the answer;
# cumulative wrote conclusions into the knowledge (most questions answered after one Search) and 22% of its
# outputs hit 512 tokens. *_facts = fact-list prompts (src/dra/prompts.py); compare with baseline and with the
# round 2 version. rerank_topk10_compress: rerank + 10 passages per Search (a question needs about 9 relevant
# entities) + the fact-list step compression, which keeps the 10 passages from making the prompt too long (topk10
# alone forced 16 dev answers at the prompt limit); compare with rerank_topk10 and rerank. Not in P2_ALL: name them.
# 第三轮压缩对照（组 C）。第二轮的 prompt 有缺陷：step 按整道聚合题判断相关性，把含有部分答案的段落也判成
# "No relevant information"；cumulative 把结论写进知识里（多数题搜一次就作答），22% 的输出到了 512 token。
# *_facts = 事实列表式 prompt（src/dra/prompts.py）；和 baseline 以及第二轮版本比。
# rerank_topk10_compress：rerank + 每次 Search 10 个段落（一道题约需 9 个相关实体）+ 事实列表式逐步压缩，压缩让 10 个
# 段落不至于把 prompt 撑得太长（单独 topk10 在 dev 上有 16 题因 prompt 上限被强制作答）；和 rerank_topk10、rerank 比。
# 不在 P2_ALL 里，运行时要写出名字。
P2_FIXES=(compress_step_facts compress_cumulative_facts rerank_topk10_compress)
# rerank_topk10_compress_cumulative: as rerank_topk10_compress, with the cumulative fact list instead of the
# per-step one (compress_cumulative_facts did better than compress_step_facts on dev); compare with
# rerank_topk10_compress and rerank. Not in P2_ALL: name it.
# rerank_topk10_compress_cumulative：和 rerank_topk10_compress 一样，只是用累积事实列表代替逐步事实列表
# （dev 上 compress_cumulative_facts 好于 compress_step_facts）；和 rerank_topk10_compress、rerank 比。
# 不在 P2_ALL 里，运行时要写出名字。

# Round 4: rank fusion (group B3). 61% of the relevant entities are not in Contriever's top 1000 of any Search,
# which re-ranking cannot reach; every Search also asks BM25 (official index, $TRQA_BM25_INDEX) for its top 1000
# and fuses the two with RRF (k 60). fusion: compare with baseline; rerank_fusion: the reranker re-orders the fused
# top 1000, compare with rerank. Not in P2_ALL: name them.
# 第四轮：排名融合（组 B3）。61% 的相关实体不在任何一次 Search 的 Contriever 前 1000 里，重排够不到；每次 Search 再让
# BM25（官方索引，$TRQA_BM25_INDEX）取前 1000，两者用 RRF（k 60）合并。fusion：和 baseline 比；rerank_fusion：
# 重排器给融合后的前 1000 重排，和 rerank 比。不在 P2_ALL 里，运行时要写出名字。
P2_FUSION=(fusion rerank_fusion)
# rerank_fusion_topk10: rerank_fusion with 10 passages per Search (compare with rerank_fusion and rerank_topk10);
# the step between rerank_fusion and rerank_topk10_compress_cumulative_fusion. Not in P2_ALL: name it.
# rerank_fusion_topk10：rerank_fusion 每次 Search 展示 10 个段落（和 rerank_fusion、rerank_topk10 比）；是
# rerank_fusion 和 rerank_topk10_compress_cumulative_fusion 之间的一步。不在 P2_ALL 里，运行时要写出名字。
# rerank_topk10_compress_cumulative_fusion: rerank_topk10_compress_cumulative with rank fusion; rerank_fusion
# raised R@100/R@1000 but hardly the top 3 shown per Search, so fusion is tried where 10 passages are shown.
# Compare with rerank_topk10_compress_cumulative. Not in P2_ALL: name it.
# rerank_topk10_compress_cumulative_fusion：在 rerank_topk10_compress_cumulative 上加排名融合；rerank_fusion
# 提高了 R@100/R@1000，但几乎没提高每次 Search 展示的前 3 个，所以在展示 10 个段落的设置上再试融合。
# 和 rerank_topk10_compress_cumulative 比。不在 P2_ALL 里，运行时要写出名字。

# Reranker switches, shared by rerank and the combinations (see the comment at "rerank)" below).
# 重排器的开关，rerank 和各组合共用（说明见下面 "rerank)" 处的注释）。
P2_RERANK="--reranker cross-encoder/ms-marco-MiniLM-L-6-v2 --rerank_depth 1000 --gpu_memory_utilization 0.87 --corpus_in_memory"

# The dev subset (400 validation questions, scripts/tools/make_dev_subset.py).   dev 子集（400 道验证集题目）。
P2_DEV=(--queries dev/queries_wiki2_dev400.jsonl --qrels dev/trec_qrels_wiki2_dev400.txt)

# Passed to every configuration: forced answer above 11,000 prompt tokens, and the last prompt saved.
# 每个配置都加：prompt 超过 11,000 token 时强制作答，并保存最后一次的 prompt。
P2_COMMON=(--max_prompt_tokens 11000 --save_prompts)

# Data arguments of a split: smoke = first 3 dev questions, dev = 400, test = 1258 (05's defaults).
# 各划分的数据参数：smoke = dev 前 3 题，dev = 400 题，test = 1258 题（05 的默认值）。
p2_data() {
    case "$1" in
        smoke) echo "${P2_DEV[@]} --limit 3" ;;
        dev)   echo "${P2_DEV[@]}" ;;
        test)  echo "" ;;
        *) echo "unknown split: $1 (smoke|dev|test)" >&2; return 1 ;;
    esac
}

# Switches of a configuration (each changes one thing compared with baseline).   各配置的开关（每个只比 baseline 改一处）。
p2_switches() {
    case "$1" in
        baseline)            echo "" ;;
        # The reranker shares the first GPU with vLLM and the Contriever encoder: vLLM takes a bit less memory
        # (only its KV cache gets smaller, which one question at a time does not need). The KV cache must still
        # hold max_model_len (12,800) tokens: with 2x 11 GB cards 0.85 left room for only 9,984 (job 12676912);
        # 0.87 gives about 18,000.
        # 重排器和 vLLM、Contriever 编码器共用第一块 GPU：vLLM 少占一点显存（只是 KV cache 变小，一次一题用不到）。
        # KV cache 仍须放得下 max_model_len（12,800）个 token：两块 11 GB 卡上 0.85 只够 9,984（作业 12676912）；
        # 0.87 约 18,000。
        # --corpus_in_memory: the 1000 passages per Search are cut from the corpus held in memory (+3.8 GB);
        # read from the cluster's network disk they took 25-55 s per Search (job 12677463).
        # --corpus_in_memory：每次 Search 的 1000 个段落从内存里的语料切出来（多占 3.8 GB）；从集群的网络盘读
        # 时每次 Search 要 25–55 秒（作业 12677463）。
        rerank)              echo "$P2_RERANK" ;;
        topk5)               echo "--topk 5" ;;
        topk10)              echo "--topk 10" ;;
        memory_v2)           echo "--memory --memory_format v2" ;;
        controller)          echo "--controller redirect --stagnation_k 1" ;;
        skip_passage)        echo "--skip_seen passage" ;;
        skip_document)       echo "--skip_seen document" ;;
        compress_step)       echo "--compress step" ;;
        compress_cumulative) echo "--compress cumulative" ;;
        compress_step_facts) echo "--compress step_facts" ;;
        compress_cumulative_facts) echo "--compress cumulative_facts --compress_max_new_tokens 1024" ;;
        rerank_topk10_compress) echo "$P2_RERANK --topk 10 --compress step_facts --compress_max_new_tokens 1024" ;;
        rerank_topk10_compress_cumulative)
            echo "$P2_RERANK --topk 10 --compress cumulative_facts --compress_max_new_tokens 1024" ;;
        oracle_react)        echo "--method oracle_react" ;;
        # Combinations: the reranker re-orders each Search's top 1000 first; skip then drops passages already
        # shown and topk sets how many of the rest are shown (StepRetriever.search_for_step).
        # 组合：先由重排器重排每次 Search 的 top 1000，再由 skip 去掉已展示过的段落，topk 决定展示剩下的前几个
        # （StepRetriever.search_for_step）。
        rerank_skip)         echo "$P2_RERANK --skip_seen passage" ;;
        rerank_topk5)        echo "$P2_RERANK --topk 5" ;;
        rerank_topk5_skip)   echo "$P2_RERANK --topk 5 --skip_seen passage" ;;
        rerank_topk10)       echo "$P2_RERANK --topk 10" ;;
        fusion)              echo "--bm25_index $TRQA_BM25_INDEX --anserini_jar $TRQA_ANSERINI_JAR" ;;
        rerank_fusion)       echo "$P2_RERANK --bm25_index $TRQA_BM25_INDEX --anserini_jar $TRQA_ANSERINI_JAR" ;;
        rerank_fusion_topk10) echo "$P2_RERANK --topk 10 --bm25_index $TRQA_BM25_INDEX --anserini_jar $TRQA_ANSERINI_JAR" ;;
        rerank_topk10_compress_cumulative_fusion)
            echo "$P2_RERANK --topk 10 --compress cumulative_facts --compress_max_new_tokens 1024" \
                "--bm25_index $TRQA_BM25_INDEX --anserini_jar $TRQA_ANSERINI_JAR" ;;
        *) echo "unknown configuration: $1" >&2; return 1 ;;
    esac
}
