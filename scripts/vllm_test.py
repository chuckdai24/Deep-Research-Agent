"""
Test whether vLLM runs Qwen2.5-7B-Instruct on the csedu GPUs (2x RTX 2080 Ti), and how fast.
测试 vLLM 能否在 csedu 的 GPU（2 块 RTX 2080 Ti）上运行 Qwen2.5-7B-Instruct，以及速度如何。

A standalone test: it does not change scripts 01-05 or any results. Run it with cluster/vllm_test.sbatch.
独立测试：不改动脚本 01-05，也不改任何结果。用 cluster/vllm_test.sbatch 运行。

Two batches, both with the exact prompts and settings of our HF runs (temperature 0.7, max 1024 new tokens):
两批测试，prompt 和设置都与我们用 HF 的运行完全相同（温度 0.7，最多生成 1024 个 token）：
    A. ReAct, first round only: instruction + 6 examples + question + "Thought 1:", stop at "Observation 1:".
       The same long prefix for every question (prefix caching would help here, but see --prefix_caching).
       ReAct 只做第一轮：说明 + 6 个示例 + 问题 + "Thought 1:"，在 "Observation 1:" 处停止。
       每道题的前缀都相同（前缀缓存在这里会有用，但见 --prefix_caching）。
    B. Single retrieval: the top-50 passages of the step 1.1 run file, as in script 05.
       单次检索：step 1.1 run 文件的前 50 个段落，与脚本 05 相同。

All questions of a batch are given to vLLM at once; vLLM schedules them on the GPUs itself.
每批的所有题目一次性交给 vLLM，由它自己安排在 GPU 上的计算。

Only prints (to the job's .out file); writes no result files.
只打印输出（写进作业的 .out 文件），不写结果文件。
"""

import argparse
import time

from dra import config
from dra.data import load_passages, load_queries, read_trec_run
from dra.llm import extract_tag
from dra.methods.react import REACT_EXAMPLES, build_examples_text
from dra.methods.single_retrieval import build_messages
from dra.prompts import REACT_INSTRUCTION

# Stop strings of the first ReAct round, as in react.py (official ReAct_Model).
# ReAct 第一轮的停止字符串，与 react.py（官方 ReAct_Model）相同。
REACT_STOPS = [
    "\n\nObservation 1:",
    "\nObservation 1:",
    "Observation 1:",
    "Observation 1: ",
    "\nObservation 1: ",
]

# Our HF numbers on the same hardware, printed next to the vLLM numbers for reference.
# 我们在同一硬件上用 HF 得到的数字，打印在 vLLM 结果旁边作参考。
HF_SINGLE_SECONDS_PER_QUESTION = 3.30  # results/generation/single_retrieval_qwen7b_fp16_summary.json
HF_REACT_SECONDS_PER_CALL = 23.0 / 4.59  # react summary: 23.0 s and 4.59 LLM calls per question (incl. search)


def parse_args():
    parser = argparse.ArgumentParser(description="vLLM test on the cluster / 集群上的 vLLM 测试")
    parser.add_argument("--model", default="Qwen/Qwen2.5-7B-Instruct")
    parser.add_argument("--tensor_parallel_size", type=int, default=2, help="number of GPUs / GPU 数量")
    parser.add_argument("--dtype", default="float16", help="the RTX 2080 Ti has no bfloat16 / 2080 Ti 不支持 bf16")
    parser.add_argument("--num_questions", type=int, default=50, help="questions per batch / 每批题数")
    parser.add_argument(
        "--max_model_len",
        type=int,
        default=12800,
        help="prompt + output tokens; our longest single-retrieval prompt is 11,515 tokens, plus 1024 output",
    )
    parser.add_argument("--gpu_memory_utilization", type=float, default=0.90)
    parser.add_argument(
        "--enforce_eager",
        action="store_true",
        help="no CUDA graphs: slower, but uses less memory and starts faster; try it if loading fails",
    )
    parser.add_argument(
        "--prefix_caching",
        action="store_true",
        help="reuse the KV of shared prompt starts; off by default: on the RTX 2080 Ti the Triton kernel it needs "
        "(vllm/attention/ops/prefix_prefill.py) fails to compile (job 12626441: 'LLVM ERROR: Unsupported rounding "
        "mode for conversion')",
    )
    parser.add_argument("--run_file", default="runs/contriever_wiki2_test_official.trec")
    parser.add_argument("--corpus_path", default=None, help="needed for batch B / B 批需要")
    parser.add_argument("--skip_single", action="store_true", help="only run batch A / 只跑 A 批")
    parser.add_argument("--seed", type=int, default=config.SEED)
    return parser.parse_args()


def print_environment():
    # Versions and GPUs, so a failure can be matched to them.   版本和 GPU 信息，出错时可以对照。
    import torch
    import vllm

    print(f"vllm {vllm.__version__} | torch {torch.__version__} | CUDA {torch.version.cuda}")
    for i in range(torch.cuda.device_count()):
        major, minor = torch.cuda.get_device_capability(i)
        print(f"GPU {i}: {torch.cuda.get_device_name(i)}, compute capability {major}.{minor}")


def run_batch(llm, prompts, sampling_params, name):
    """
    Generate all prompts in one call and print timing and token counts. Returns the vLLM outputs.
    一次调用生成全部 prompt，打印用时和 token 数。返回 vLLM 的输出。
    """
    start = time.perf_counter()
    outputs = llm.generate(prompts, sampling_params)
    seconds = time.perf_counter() - start

    prompt_tokens = [len(o.prompt_token_ids) for o in outputs]
    output_tokens = [len(o.outputs[0].token_ids) for o in outputs]
    print(f"\n== {name}: {len(prompts)} prompts in {seconds:.1f} s ({seconds / len(prompts):.2f} s per prompt)")
    print(f"   prompt tokens: max {max(prompt_tokens)}, mean {sum(prompt_tokens) / len(prompts):.0f}")
    print(f"   output tokens: max {max(output_tokens)}, mean {sum(output_tokens) / len(prompts):.0f}")
    print(f"   output tokens per second (all prompts together): {sum(output_tokens) / seconds:.0f}")
    reasons = {}
    for o in outputs:
        reason = o.outputs[0].finish_reason
        reasons[reason] = reasons.get(reason, 0) + 1
    print(f"   finish reasons: {reasons}  (stop = end-of-turn or stop string, length = hit max_tokens)")
    return outputs, seconds


def main():
    args = parse_args()

    # Imported here, so --help works without vLLM.   在这里导入，这样没装 vLLM 时 --help 也能用。
    from vllm import LLM, SamplingParams

    print_environment()
    queries = load_queries(config.QUERIES_PATH)[: args.num_questions]

    # 1. Load the model. tensor_parallel_size=2 splits every layer over both GPUs (both compute at once).
    #    enable_prefix_caching: the KV of a prompt start seen before is reused instead of recomputed.
    #    Off by default, see --prefix_caching.
    #    加载模型。tensor_parallel_size=2 把每一层分到两块 GPU 上（两块卡同时计算）。
    #    enable_prefix_caching：见过的 prompt 开头直接复用其 KV，不重新计算。默认关闭，见 --prefix_caching。
    start = time.perf_counter()
    llm = LLM(
        model=args.model,
        tensor_parallel_size=args.tensor_parallel_size,
        dtype=args.dtype,
        max_model_len=args.max_model_len,
        gpu_memory_utilization=args.gpu_memory_utilization,
        enforce_eager=args.enforce_eager,
        enable_prefix_caching=args.prefix_caching,
        seed=args.seed,
    )
    print(f"\nModel loaded in {time.perf_counter() - start:.0f} s")
    tokenizer = llm.get_tokenizer()

    def to_prompt(messages):
        # The same chat template as our HF code (llm.py, step 1).   与我们的 HF 代码使用相同的对话模板。
        return tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)

    # 2. Batch A: first ReAct round, as in react.py lines 403-425 (empty system message).
    #    A 批：ReAct 第一轮，与 react.py 第 403-425 行相同（system 消息为空）。
    head = REACT_INSTRUCTION + build_examples_text(REACT_EXAMPLES)
    react_prompts = [
        to_prompt(
            [
                {"role": "system", "content": ""},
                {"role": "user", "content": head + f"Question: {q['question']}\n" + "Thought 1:"},
            ]
        )
        for q in queries
    ]
    # include_stop_str_in_output: keep "Observation 1:" in the text, as the official code does.
    # include_stop_str_in_output：与官方一致，输出文字里保留 "Observation 1:"。
    react_params = SamplingParams(temperature=0.7, max_tokens=1024, stop=REACT_STOPS, include_stop_str_in_output=True)
    outputs, seconds = run_batch(llm, react_prompts, react_params, "A. ReAct first round")
    ended_at_stop = sum(any(o.outputs[0].text.endswith(s) for s in REACT_STOPS) for o in outputs)
    with_action = sum("Action 1:" in o.outputs[0].text for o in outputs)
    print(f"   ended with 'Observation 1:': {ended_at_stop}/{len(outputs)}; contain 'Action 1:': {with_action}")
    print(f"   HF reference: about {HF_REACT_SECONDS_PER_CALL:.1f} s per ReAct LLM call (one at a time, incl. search)")
    print("   example output 1:\n" + outputs[0].outputs[0].text)
    if len(outputs) > 1:
        print("   example output 2:\n" + outputs[1].outputs[0].text)

    # 3. Batch B: single retrieval with the top-50 passages, built exactly as in script 05.
    #    B 批：单次检索，前 50 个段落，构造方式与脚本 05 完全相同。
    if args.skip_single:
        return
    if args.corpus_path is None:
        print("\nBatch B skipped: no --corpus_path")
        return
    run = read_trec_run(args.run_file)
    needed = {d for q in queries for d in run.get(q["id"], [])[: config.READER_TOPK]}
    id_to_passage = load_passages(args.corpus_path, wanted_ids=needed)
    single_prompts = []
    for q in queries:
        passages = [id_to_passage[d] for d in run.get(q["id"], [])[: config.READER_TOPK] if d in id_to_passage]
        single_prompts.append(to_prompt(build_messages(q["question"], passages)))

    single_params = SamplingParams(temperature=0.7, max_tokens=1024)
    outputs, seconds = run_batch(llm, single_prompts, single_params, "B. Single retrieval (top-50)")
    with_tag = sum(extract_tag(o.outputs[0].text, "answer") is not None for o in outputs)
    print(f"   outputs with an <answer> tag: {with_tag}/{len(outputs)}")
    print(f"   HF reference: {HF_SINGLE_SECONDS_PER_QUESTION:.2f} s per question (one at a time)")
    print("   example output:\n" + outputs[0].outputs[0].text)


if __name__ == "__main__":
    # The guard matters: with 2 GPUs vLLM starts worker processes that import this file again.
    # 这个判断是必要的：用 2 块 GPU 时 vLLM 会启动子进程，子进程会重新导入本文件。
    main()
