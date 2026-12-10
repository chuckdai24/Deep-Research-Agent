"""
The reader run with vLLM instead of HuggingFace transformers (script 05 --backend vllm).
用 vLLM 而不是 HuggingFace transformers 运行阅读器（脚本 05 --backend vllm）。

VLLMReader has the same generate() as llm.LLM, so the methods (single retrieval, ReAct) work with either one
unchanged. It adds generate_batch(): many prompts in one call, which is where vLLM is fast (it computes them
together on the GPUs). Single retrieval uses generate_batch; ReAct still calls generate() one at a time.
VLLMReader 的 generate() 与 llm.LLM 相同，所以各方法（单次检索、ReAct）不用改就能用两者中的任一个。
另外加了 generate_batch()：一次调用处理很多 prompt，这正是 vLLM 快的地方（在 GPU 上一起计算）。
单次检索用 generate_batch；ReAct 目前仍然一次调用一个 generate()。

Differences from the HF reader / 与 HF 阅读器的不同：
- Stop sequences are matched on the text (vLLM's stop=), not on token ids as in the official StopOnSequence.
  The stop string is kept in the output, as in the official code.
  停止序列按文字匹配（vLLM 的 stop=），而不是像官方 StopOnSequence 那样按 token id；与官方一致，输出里保留停止字符串。
- Sampling uses vLLM's own random numbers: with the same seed, outputs differ from the HF runs.
  采样用的是 vLLM 自己的随机数：即使种子相同，输出也和 HF 的运行不同。
- Prefix caching is off by default: on the RTX 2080 Ti its Triton kernel fails to compile (job 12626441).
  前缀缓存默认关闭：在 RTX 2080 Ti 上它的 Triton 内核编译失败（作业 12626441）。

vLLM is imported only when a VLLMReader is created, so this module can be imported (and tested) without it.
It is installed in a separate venv on the cluster (cluster/setup_vllm.sh).
只有创建 VLLMReader 时才导入 vLLM，所以没装 vLLM 也能导入（和测试）本模块。集群上它装在单独的 venv 里
（cluster/setup_vllm.sh）。
"""

import os

from . import config


class VLLMReader:
    """
    A chat LLM run with vLLM. Same generate() and last_usage as llm.LLM.
    用 vLLM 运行的 chat LLM。generate() 和 last_usage 与 llm.LLM 相同。
    """

    def __init__(
        self,
        model_name,
        dtype="float16",
        tensor_parallel_size=1,
        max_model_len=config.VLLM_MAX_MODEL_LEN,
        gpu_memory_utilization=config.VLLM_GPU_MEMORY_UTILIZATION,
        enforce_eager=False,
        prefix_caching=False,
        seed=config.SEED,
        swap_space=4,
    ):
        """
        Load the model with vLLM.
        用 vLLM 加载模型。

        dtype: "float16" on the RTX 2080 Ti (no bfloat16).   2080 Ti 上用 "float16"（不支持 bfloat16）。
        tensor_parallel_size: number of GPUs; every layer is split over them, so they compute at the same time
            (unlike device_map="auto" in llm.LLM, where one GPU waits for the other).
            GPU 数量；每一层都分到这些 GPU 上，所以它们同时计算（不像 llm.LLM 的 device_map="auto"，一块卡要等另一块）。
        enforce_eager: no CUDA graphs: starts faster and uses less memory, generates more slowly.
            不用 CUDA graph：启动更快、占显存更少，但生成更慢。
        swap_space: CPU memory (GiB per GPU) that vLLM reserves to move requests out of GPU memory when it runs
            short; 4 is vLLM's default. ReAct sends one request at a time, which never needs it, so 0 saves
            CPU memory (2 GPUs x 4 GiB).
            vLLM 在显存不够时把请求挪到 CPU 内存所预留的空间（每块 GPU 多少 GiB）；4 是 vLLM 的默认值。ReAct 一次只发
            一个请求，用不到它，所以设为 0 可省下 CPU 内存（2 块 GPU x 4 GiB）。
        """
        # With tensor_parallel_size > 1, vLLM starts a worker process per extra GPU. By default it may "fork"
        # (copy this process), which breaks once CUDA has been touched here, e.g. by set_seed in script 05:
        # "Cannot re-initialize CUDA in forked subprocess" (jobs 12626985, 12626987). "spawn" starts a fresh
        # Python process instead. Must be set before vLLM starts; a value set outside is kept.
        # tensor_parallel_size > 1 时，vLLM 为每块额外的 GPU 启动一个工作进程。默认可能用 "fork"（复制当前进程），
        # 而当前进程一旦用过 CUDA（例如脚本 05 里的 set_seed），复制出的进程就不能再用 CUDA：
        # "Cannot re-initialize CUDA in forked subprocess"（作业 12626985、12626987）。"spawn" 则启动一个全新的
        # Python 进程。必须在 vLLM 启动前设置；外面已经设置的值会保留。
        os.environ.setdefault("VLLM_WORKER_MULTIPROC_METHOD", "spawn")
        from vllm import LLM as VLLMEngine

        self.engine = VLLMEngine(
            model=model_name,
            dtype=dtype,
            tensor_parallel_size=tensor_parallel_size,
            max_model_len=max_model_len,
            gpu_memory_utilization=gpu_memory_utilization,
            enforce_eager=enforce_eager,
            enable_prefix_caching=prefix_caching,
            seed=seed,
            swap_space=swap_space,
        )
        self.tokenizer = self.engine.get_tokenizer()
        # Token counts of the last generate call, as in llm.LLM.   最近一次 generate 的 token 数，与 llm.LLM 相同。
        self.last_usage = None

    def _prompt(self, messages):
        # Chat messages -> one string in the model's chat format, exactly as llm.LLM does (step 1 there).
        # 对话消息 -> 模型对话格式的一串文字，与 llm.LLM 的做法完全相同（见那里的第 1 步）。
        return self.tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)

    def _sampling_params(self, max_new_tokens, temperature, stop_sequences):
        from vllm import SamplingParams

        return SamplingParams(
            max_tokens=max_new_tokens,
            temperature=temperature,
            stop=list(stop_sequences) if stop_sequences else None,
            include_stop_str_in_output=True,
        )

    def generate_batch(self, messages_list, max_new_tokens=config.MAX_NEW_TOKENS, temperature=0.7, stop_sequences=None):
        """
        Generate a reply for every conversation in one vLLM call.
        Returns [(text, usage), ...] in the same order; usage has the keys of llm.LLM.last_usage.
        用一次 vLLM 调用为每段对话生成回复。按相同顺序返回 [(文字, usage), ...]；usage 的键与 llm.LLM.last_usage 相同。
        """
        prompts = [self._prompt(m) for m in messages_list]
        params = self._sampling_params(max_new_tokens, temperature, stop_sequences)
        # use_tqdm=False: script 05 shows its own progress.   use_tqdm=False：脚本 05 有自己的进度显示。
        outputs = self.engine.generate(prompts, params, use_tqdm=False)
        results = []
        for out in outputs:
            completion = out.outputs[0]
            usage = {
                "prompt_tokens": len(out.prompt_token_ids),
                "output_tokens": len(completion.token_ids),
                # "length" = stopped by max_tokens, i.e. cut off.   "length" = 因 max_tokens 停止，即被截断。
                "hit_max_new_tokens": completion.finish_reason == "length",
            }
            results.append((completion.text, usage))
        return results

    def count_tokens(self, messages):
        """
        Number of prompt tokens generate() would send for these messages, without generating (same as llm.LLM).
        generate() 对这些消息会送入的 prompt token 数，不生成（与 llm.LLM 相同）。
        """
        return len(self.tokenizer(self._prompt(messages))["input_ids"])

    def generate(self, messages, max_new_tokens=config.MAX_NEW_TOKENS, temperature=0.7, stop_sequences=None):
        """
        One conversation; same arguments and return value as llm.LLM.generate.
        一段对话；参数和返回值与 llm.LLM.generate 相同。
        """
        text, self.last_usage = self.generate_batch([messages], max_new_tokens, temperature, stop_sequences)[0]
        return text
