"""
Tests for dra.llm_vllm with a fake vllm module (vLLM itself is not installed locally).
用一个假的 vllm 模块测试 dra.llm_vllm（本地没有安装 vLLM）。
"""

import os
import sys
import types

import pytest

from dra.llm_vllm import VLLMReader


class FakeTokenizer:
    def apply_chat_template(self, messages, tokenize, add_generation_prompt):
        assert tokenize is False and add_generation_prompt is True
        return "|".join(f"{m['role']}:{m['content']}" for m in messages) + "|assistant:"


class FakeSamplingParams:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


class FakeEngine:
    """Records what it is given; answers every prompt with a canned completion."""

    instances = []

    def __init__(self, **kwargs):
        self.init_kwargs = kwargs
        self.calls = []
        FakeEngine.instances.append(self)

    def get_tokenizer(self):
        return FakeTokenizer()

    def generate(self, prompts, params, use_tqdm=True):
        self.calls.append((prompts, params))
        outputs = []
        for i, prompt in enumerate(prompts):
            completion = types.SimpleNamespace(
                text=f"answer {i}", token_ids=[0] * (i + 1), finish_reason="length" if i == 1 else "stop"
            )
            outputs.append(types.SimpleNamespace(prompt_token_ids=[0] * len(prompt), outputs=[completion]))
        return outputs


@pytest.fixture
def reader(monkeypatch):
    fake_vllm = types.ModuleType("vllm")
    fake_vllm.LLM = FakeEngine
    fake_vllm.SamplingParams = FakeSamplingParams
    monkeypatch.setitem(sys.modules, "vllm", fake_vllm)
    monkeypatch.delenv("VLLM_WORKER_MULTIPROC_METHOD", raising=False)
    FakeEngine.instances.clear()
    return VLLMReader("some/model", dtype="float16", tensor_parallel_size=2, seed=7)


def test_engine_settings(reader):
    kwargs = FakeEngine.instances[0].init_kwargs
    assert kwargs["model"] == "some/model"
    assert kwargs["dtype"] == "float16"
    assert kwargs["tensor_parallel_size"] == 2
    assert kwargs["seed"] == 7
    # Off by default: its Triton kernel fails on the RTX 2080 Ti.   默认关闭：其 Triton 内核在 2080 Ti 上失败。
    assert kwargs["enable_prefix_caching"] is False
    # Workers are spawned, not forked (fork fails once CUDA is in use).   工作进程用 spawn 而不是 fork。
    assert os.environ["VLLM_WORKER_MULTIPROC_METHOD"] == "spawn"


def test_generate_batch_keeps_order_and_reports_usage(reader):
    messages = [
        [{"role": "system", "content": "s"}, {"role": "user", "content": "q1"}],
        [{"role": "system", "content": "s"}, {"role": "user", "content": "q2"}],
    ]
    results = reader.generate_batch(messages, max_new_tokens=16, temperature=0.7)

    prompts, params = FakeEngine.instances[0].calls[0]
    assert prompts == ["system:s|user:q1|assistant:", "system:s|user:q2|assistant:"]
    assert params.kwargs == {
        "max_tokens": 16,
        "temperature": 0.7,
        "stop": None,
        "include_stop_str_in_output": True,
    }
    assert [text for text, _ in results] == ["answer 0", "answer 1"]
    assert results[0][1] == {"prompt_tokens": len(prompts[0]), "output_tokens": 1, "hit_max_new_tokens": False}
    assert results[1][1]["hit_max_new_tokens"] is True


def test_generate_single_sets_last_usage_and_passes_stops(reader):
    stops = ["\nObservation 1:", "Observation 1:"]
    text = reader.generate([{"role": "user", "content": "q"}], max_new_tokens=8, stop_sequences=stops)

    _, params = FakeEngine.instances[0].calls[0]
    assert text == "answer 0"
    assert params.kwargs["stop"] == stops
    # The stop string stays in the output, as in the official code.   与官方一致，输出保留停止字符串。
    assert params.kwargs["include_stop_str_in_output"] is True
    assert reader.last_usage == {
        "prompt_tokens": len("user:q|assistant:"),
        "output_tokens": 1,
        "hit_max_new_tokens": False,
    }
