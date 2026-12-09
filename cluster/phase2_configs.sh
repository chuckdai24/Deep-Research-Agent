# Phase 2 round 2: the configurations and their switches, shared by cluster/phase2_submit.sh (SLURM) and
# cloud/run_autodl.sh (AutoDL), so both run exactly the same settings. Sourced, not run.
# Phase 2 第二轮：各配置及其开关，由 cluster/phase2_submit.sh（SLURM）和 cloud/run_autodl.sh（AutoDL）共用，
# 保证两边的设置完全相同。用 source 引入，不单独运行。

# All configurations, in the order they are run when none are named.   不指定配置时，按这个顺序运行全部配置。
P2_ALL=(baseline rerank topk5 topk10 memory_v2 controller skip_passage skip_document compress_step
    compress_cumulative oracle_react)

# The dev subset (400 validation questions, scripts/make_dev_subset.py).   dev 子集（400 道验证集题目）。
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
        rerank)              echo "--reranker cross-encoder/ms-marco-MiniLM-L-6-v2 --rerank_depth 1000 --gpu_memory_utilization 0.87 --corpus_in_memory" ;;
        topk5)               echo "--topk 5" ;;
        topk10)              echo "--topk 10" ;;
        memory_v2)           echo "--memory --memory_format v2" ;;
        controller)          echo "--controller redirect --stagnation_k 1" ;;
        skip_passage)        echo "--skip_seen passage" ;;
        skip_document)       echo "--skip_seen document" ;;
        compress_step)       echo "--compress step" ;;
        compress_cumulative) echo "--compress cumulative" ;;
        oracle_react)        echo "--method oracle_react" ;;
        *) echo "unknown configuration: $1" >&2; return 1 ;;
    esac
}
