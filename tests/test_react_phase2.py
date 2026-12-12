"""
Tests for the Phase 2 switches of methods/react.py (memory, skip_seen, controller, compress, max_prompt_tokens),
the oracle, and scripts/tools/make_dev_subset.py.
methods/react.py 的 Phase 2 开关（memory、skip_seen、controller、compress、max_prompt_tokens）、Oracle
和 scripts/tools/make_dev_subset.py 的测试。

With all switches off the prompts must stay exactly the official ones; that is checked against the official
code in tests/test_react.py. Here a fake LLM returns scripted outputs and a fake retriever returns fixed
rankings, and the prompts sent to the LLM are checked.
所有开关关闭时 prompt 必须与官方完全相同，这在 tests/test_react.py 里与官方代码对比。这里用假 LLM 返回预设输出、
假检索器返回固定排序，检查发给 LLM 的 prompt。
"""

import importlib.util
import json

import pytest

from dra import config
from dra.methods.react import ReAct
from dra.prompts import (
    COMPRESS_STEP_FACTS_TEMPLATE,
    REACT_INSTRUCTION,
    REACT_MEMORY_LINE,
    REACT_MEMORY_LINE_V2,
    format_knowledge,
    format_memory,
    format_memory_v2,
    react_instruction,
    redirect_text,
)


class FakeLLM:
    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.prompts = []

    def generate(self, messages, max_new_tokens=1024, temperature=0.7, stop_sequences=None):
        self.prompts.append(messages[1]["content"])
        return self.outputs.pop(0)

    def count_tokens(self, messages):
        # One "token" per character of the user message.   用户消息的每个字符算一个 "token"。
        return len(messages[1]["content"])


# query -> ranking of passage ids ("<entity>-<n>"); every passage of entity E has the title "Title E".
# 查询 -> 段落 id 的排序（"实体-编号"）；实体 E 的每个段落标题都是 "Title E"。
RANKINGS = {
    "a": ["1-1", "2-1", "1-2", "3-1", "3-2", "4-1"],
    "b": ["1-1", "2-1", "1-2", "5-1"],  # same top 3 as "a": no new entity after "a" / 前 3 个与 "a" 相同
    "c": ["6-1", "1-1", "2-1"],  # a new entity / 有新实体
}


class FakeRetriever:
    def __init__(self):
        self.excludes = []

    def search_for_step(self, query, exclude=None, exclude_entities=None):
        self.excludes.append(exclude if exclude_entities is None else ("entities", exclude_entities))
        ids = RANKINGS[query]
        shown = [pid for pid in ids if not exclude or pid not in exclude]
        shown = [pid for pid in shown if not exclude_entities or pid.split("-")[0] not in exclude_entities][:3]
        docs = [{"id": pid, "title": f"Title {pid.split('-')[0]}", "contents": f"text {pid}"} for pid in shown]
        return docs, [(pid, 1.0 - 0.1 * i) for i, pid in enumerate(ids)]


def step(n, action):
    # One scripted LLM output: "<thought>\nAction N: <action>".   一条预设的 LLM 输出。
    return f" thinking {n}\nAction {n}: {action}\nObservation {n}:"


def run(outputs, max_iter=20, **switches):
    llm = FakeLLM(outputs)
    react = ReAct(llm, FakeRetriever(), max_iter=max_iter, **switches)
    path, pred = react.inference("How many?")
    return react, llm.prompts, path, pred


# ---------------------------------------------------------------------------
# All switches off / 所有开关关闭
# ---------------------------------------------------------------------------


def test_switches_off_give_the_default_prompts():
    outputs = [step(1, "Search[a]"), step(2, "Search[b]"), step(3, "Finish[3]")]
    _, default_prompts, _, _ = run(outputs)
    _, off_prompts, _, _ = run(outputs, memory=False, skip_seen="none", controller="none")
    assert off_prompts == default_prompts
    assert all("Memory" not in p and "no new documents" not in p and "Knowledge" not in p for p in default_prompts)


def test_unknown_switch_values_are_rejected():
    with pytest.raises(ValueError):
        ReAct(FakeLLM([]), FakeRetriever(), skip_seen="entity")
    with pytest.raises(ValueError):
        ReAct(FakeLLM([]), FakeRetriever(), controller="stop")


def test_last_prompt_is_the_prompt_of_the_last_call():
    react, prompts, _, _ = run([step(1, "Search[a]"), step(2, "Finish[3]")])
    assert react.last_prompt == prompts[-1]
    # Forced finish: the last call is the "Finish[" one.   强制作答：最后一次调用是 "Finish[" 那次。
    react, prompts, _, _ = run([step(1, "Search[a]"), "3]"], max_iter=1)
    assert react.last_prompt == prompts[-1] and react.last_prompt.endswith("Action 2: Finish[")


def test_search_log_is_filled_with_switches_off():
    react, _, _, _ = run([step(1, "Search[a]"), step(2, "Search[b]"), step(3, "Finish[3]")])
    assert [(s["step"], s["new_entities"], s["controller"]) for s in react.search_log] == [
        (1, 2, "none"),
        (2, 0, "none"),
    ]
    assert react.finish_reason == "model"


# ---------------------------------------------------------------------------
# Memory / 记忆
# ---------------------------------------------------------------------------


def test_instruction_gets_the_memory_sentence_only_with_memory():
    assert react_instruction(False) == REACT_INSTRUCTION
    with_memory = react_instruction(True)
    assert with_memory.endswith(REACT_MEMORY_LINE + "Here are some examples.\n")
    assert with_memory.replace(REACT_MEMORY_LINE, "") == REACT_INSTRUCTION


def test_format_memory():
    assert format_memory({}) == ""
    memory = {
        "64500018": {"title": "Coatesia", "passage_ids": ["64500018-0003"]},
        "64500020": {"title": "Rheban, Tasmania", "passage_ids": ["64500020-0001", "64500020-0002"]},
    }
    assert format_memory(memory) == (
        "Memory:\n- Coatesia: 64500018-0003\n- Rheban, Tasmania: 64500020-0001, 64500020-0002\n"
    )


def test_memory_block_is_rebuilt_at_the_end_of_every_prompt():
    outputs = [step(1, "Search[a]"), step(2, "Search[c]"), step(3, "Finish[3]")]
    _, prompts, _, _ = run(outputs, memory=True)

    # Before the first search: no block.   第一次检索之前：没有记忆块。
    assert prompts[0].endswith("Question: How many?\nThought 1:")
    # After search "a": entities in first-shown order, passages grouped by entity.
    # 检索 "a" 之后：实体按首次展示顺序，段落按实体分组。
    assert prompts[1].endswith("Memory:\n- Title 1: 1-1, 1-2\n- Title 2: 2-1\nThought 2:")
    # After search "c": the updated block, and only one block (not kept in the history).
    # 检索 "c" 之后：更新后的记忆块，而且只有一个（不留在历史里）。
    assert prompts[2].endswith("Memory:\n- Title 1: 1-1, 1-2\n- Title 2: 2-1\n- Title 6: 6-1\nThought 3:")
    assert prompts[2].count("Memory:\n") == 1
    assert REACT_MEMORY_LINE in prompts[0]


def test_memory_block_is_in_the_forced_finish_prompt():
    _, prompts, _, pred = run([step(1, "Search[a]"), "42]"], max_iter=1, memory=True)
    assert prompts[-1].endswith("Memory:\n- Title 1: 1-1, 1-2\n- Title 2: 2-1\nAction 2: Finish[")
    assert pred == "42"


def test_memory_block_is_in_the_regenerated_action_prompt():
    # No "Action 2:" in the output -> the action is asked for separately, with the same block.
    # 输出里没有 "Action 2:" -> 单独要 action，带同样的记忆块。
    outputs = [step(1, "Search[a]"), " only a thought", " Finish[3]\n"]
    _, prompts, _, _ = run(outputs, memory=True)
    assert prompts[2].endswith("Memory:\n- Title 1: 1-1, 1-2\n- Title 2: 2-1\nThought 2: only a thought\nAction 2:")


# ---------------------------------------------------------------------------
# skip_seen / 跳过已展示的段落
# ---------------------------------------------------------------------------


def test_skip_seen_passage_shows_the_next_ranked_passages():
    outputs = [step(1, "Search[a]"), step(2, "Search[a]"), step(3, "Finish[3]")]
    react, _, path, _ = run(outputs, skip_seen="passage")
    assert [d["id"] for d in path[0]["docs"]] == ["1-1", "2-1", "1-2"]
    assert [d["id"] for d in path[1]["docs"]] == ["3-1", "3-2", "4-1"]
    # The full ranking for evaluation is not changed.   用于评估的完整排序不变。
    assert [pid for pid, _ in path[1]["ranked_list"]] == RANKINGS["a"]
    assert react.retriever.excludes == [set(), {"1-1", "2-1", "1-2"}]


def test_without_skip_seen_the_retriever_is_called_as_before():
    react, _, _, _ = run([step(1, "Search[a]"), step(2, "Finish[3]")])
    assert react.retriever.excludes == [None]


# ---------------------------------------------------------------------------
# Controller / 控制器
# ---------------------------------------------------------------------------

REDIRECT = redirect_text(2)


def test_redirect_then_stop():
    outputs = [
        step(1, "Search[a]"),  # new entities / 有新实体
        step(2, "Search[b]"),  # none new: 1 / 没有新实体：1
        step(3, "Lookup[text]"),  # not counted / 不计入
        step(4, "Search[b]"),  # none new: 2 -> redirect / 没有新实体：2 -> redirect
        step(5, "Search[b]"),  # after the redirect, none new -> stop / redirect 之后仍没有 -> 停止
        "7]",
    ]
    react, prompts, path, pred = run(outputs, memory=True, controller="redirect", redirect_stop=True)

    # The redirect text is in the prompt right after the redirect only, after the memory block.
    # redirect 文字只出现在 redirect 之后紧接着的那个 prompt 里，位于记忆块之后。
    assert [REDIRECT in p for p in prompts] == [False, False, False, False, True, False]
    assert prompts[4].endswith("- Title 2: 2-1\n" + REDIRECT + "Thought 5:")
    # Stopped by the controller: the last search is in the prompt, then the forced Finish with the memory.
    # 被控制器停下：最后一次检索在 prompt 里，然后是带记忆块的强制 Finish。
    assert "Action 5: Search[b]\nObservation 5:" in prompts[5]
    assert prompts[5].endswith("- Title 2: 2-1\nAction 6: Finish[")
    assert pred == "7"
    assert react.finish_reason == "controller" and react.forced_finish
    assert react.num_redirects == 1 and react.redirect_successes == 0
    assert [s["controller"] for s in react.search_log] == ["none", "none", "redirect", "stop"]
    assert [s["step"] for s in react.search_log] == [1, 2, 4, 5]


def test_redirect_success_resets_and_can_redirect_again():
    outputs = [
        step(1, "Search[a]"),
        step(2, "Search[b]"),
        step(3, "Search[b]"),  # redirect
        step(4, "Search[c]"),  # new entity 6: success, count reset / 新实体 6：成功，计数清零
        step(5, "Search[b]"),
        step(6, "Search[b]"),  # redirect again / 再次 redirect
        step(7, "Finish[2]"),  # the model may still finish itself / 模型仍然可以自己结束
    ]
    react, prompts, _, pred = run(outputs, controller="redirect")
    assert [REDIRECT in p for p in prompts] == [False, False, False, True, False, False, True]
    assert react.num_redirects == 2 and react.redirect_successes == 1
    assert react.finish_reason == "model" and pred == "2"


def test_stagnation_k_is_used_in_the_count_and_the_text():
    outputs = [step(1, "Search[a]"), step(2, "Search[b]"), step(3, "Finish[1]")]
    react, prompts, _, _ = run(outputs, controller="redirect", stagnation_k=1)
    assert redirect_text(1) in prompts[2]
    assert "Your last search returned no new documents." in prompts[2]
    assert react.num_redirects == 1


def test_max_iter_still_applies_with_the_controller():
    react, _, _, _ = run([step(1, "Search[a]"), step(2, "Search[c]"), "5]"], max_iter=2, controller="redirect")
    assert react.finish_reason == "max_iter" and react.num_redirects == 0


def test_round2_controller_reminds_after_every_search_without_a_new_document():
    # k = 1, no redirect_stop: every Search without a new document gives a reminder in the next prompt only,
    # and the controller never stops the agent.
    # k = 1、不开 redirect_stop：每次没有新文档的 Search 都只在下一个 prompt 里提醒一次，控制器从不让智能体停下。
    outputs = [
        step(1, "Search[a]"),  # new / 有新文档
        step(2, "Search[b]"),  # nothing new -> reminder / 没有新文档 -> 提醒
        step(3, "Search[b]"),  # nothing new again -> another reminder / 仍然没有 -> 再提醒
        step(4, "Search[c]"),  # new document 6: success / 新文档 6：成功
        step(5, "Finish[2]"),
    ]
    react, prompts, _, pred = run(outputs, controller="redirect", stagnation_k=1)
    reminder = redirect_text(1)
    assert [reminder in p for p in prompts] == [False, False, True, True, False]
    assert prompts[2].endswith(reminder + "Thought 3:")
    assert react.num_redirects == 2 and react.redirect_successes == 1
    assert react.finish_reason == "model" and pred == "2"
    assert [s["controller"] for s in react.search_log] == ["none", "redirect", "redirect", "none"]


def test_redirect_text():
    assert redirect_text(1).startswith("Your last search returned no new documents.\nDo not repeat")
    assert redirect_text(2).startswith("Your last 2 searches returned no new documents.\n")
    assert "documents not yet seen" in redirect_text(1) and "entities" not in redirect_text(1)


# ---------------------------------------------------------------------------
# Round 2: memory v2, skip by document, ranks / 第二轮：记忆 v2、按文档跳过、名次
# ---------------------------------------------------------------------------


def test_format_memory_v2():
    assert format_memory_v2("How many?", {}) == ""
    memory = {
        "64500018": {"title": "Coatesia", "passage_ids": ["64500018-0003"]},
        "64500020": {"title": "Rheban, Tasmania", "passage_ids": ["64500020-0001", "64500020-0002"]},
    }
    assert format_memory_v2("How many?", memory) == (
        "Memory:\nQuestion: How many?\nDocuments found: Coatesia; Rheban, Tasmania\n"
        "Search for other relevant documents that are not listed above yet.\n"
    )


def test_memory_v2_in_the_prompts():
    outputs = [step(1, "Search[a]"), step(2, "Search[c]"), "9]"]
    _, prompts, _, _ = run(outputs, max_iter=2, memory=True, memory_format="v2")
    hint = "Search for other relevant documents that are not listed above yet.\n"
    assert REACT_MEMORY_LINE_V2 in prompts[0] and REACT_MEMORY_LINE not in prompts[0]
    assert prompts[0].endswith("Question: How many?\nThought 1:")  # no block before the first search / 第一次检索前没有
    assert prompts[1].endswith(
        "Memory:\nQuestion: How many?\nDocuments found: Title 1; Title 2\n" + hint + "Thought 2:"
    )
    # Forced answer: the block (with document 6 of the last search) before "Finish[".
    # 强制作答："Finish[" 之前是记忆块（含最后一次检索的文档 6）。
    assert prompts[2].endswith("Documents found: Title 1; Title 2; Title 6\n" + hint + "Action 3: Finish[")
    assert "-0" not in prompts[1].split("Memory:")[1]  # no passage ids / 没有段落 id


def test_unknown_round2_switch_values_are_rejected():
    with pytest.raises(ValueError):
        ReAct(FakeLLM([]), FakeRetriever(), memory_format="v3")
    with pytest.raises(ValueError):
        ReAct(FakeLLM([]), FakeRetriever(), compress="all")


def test_skip_seen_document_skips_documents_of_earlier_searches_only():
    outputs = [step(1, "Search[a]"), step(2, "Search[a]"), step(3, "Finish[3]")]
    react, _, path, _ = run(outputs, skip_seen="document")
    # First search unchanged, and one document (1) may appear twice in it.   第一次不变，文档 1 可以出现两次。
    assert [d["id"] for d in path[0]["docs"]] == ["1-1", "2-1", "1-2"]
    # Second search: nothing of documents 1 and 2; document 3 twice is allowed.
    # 第二次：没有文档 1、2；文档 3 两段可以。
    assert [d["id"] for d in path[1]["docs"]] == ["3-1", "3-2", "4-1"]
    assert react.retriever.excludes == [("entities", set()), ("entities", {"1", "2"})]


def test_search_log_has_the_ranks_of_the_shown_passages():
    outputs = [step(1, "Search[a]"), step(2, "Search[a]"), step(3, "Finish[3]")]
    react, _, _, _ = run(outputs, skip_seen="passage")
    assert [s["ranks"] for s in react.search_log] == [[1, 2, 3], [4, 5, 6]]


# ---------------------------------------------------------------------------
# Round 2: prompt length limit / 第二轮：prompt 长度上限
# ---------------------------------------------------------------------------


def test_max_prompt_tokens_forces_the_answer():
    _, prompts, _, _ = run([step(1, "Search[a]"), step(2, "Finish[3]")])
    # A limit just below the length of the second prompt: round 2 is not generated, the answer is forced with
    # round 1 in the prompt.
    # 上限刚好低于第二个 prompt 的长度：第 2 轮不再生成，强制作答的 prompt 里有第 1 轮。
    react, limited, _, pred = run([step(1, "Search[a]"), "4]"], max_prompt_tokens=len(prompts[1]) - 1)
    assert limited[0] == prompts[0]
    assert limited[1] == prompts[1][: -len("Thought 2:")] + "Action 2: Finish["
    assert pred == "4" and react.finish_reason == "max_prompt" and react.forced_finish
    assert not react.forced_prompt_without_last_round


def test_forced_answer_leaves_out_the_last_round_if_it_does_not_fit():
    _, prompts, _, _ = run([step(1, "Search[a]"), step(2, "Finish[3]")])
    base = prompts[0][: -len("Thought 1:")]  # instruction + examples + question / 指令 + 示例 + 问题
    short = base + "Action 1: Finish["
    # context_limit leaves room for exactly the short prompt and the 32 answer tokens (FINISH_MAX_NEW_TOKENS).
    # context_limit 正好放得下短 prompt 和 32 个答案 token（FINISH_MAX_NEW_TOKENS）。
    react, limited, _, _ = run(
        [step(1, "Search[a]"), "4]"], max_prompt_tokens=len(prompts[1]) - 1, context_limit=len(short) + 32
    )
    assert limited[-1] == short
    assert react.forced_prompt_without_last_round and react.finish_reason == "max_prompt"


def test_prompt_tokens_per_call_is_recorded():
    class CountingLLM(FakeLLM):
        def generate(self, messages, **kwargs):
            text = super().generate(messages, **kwargs)
            self.last_usage = {"prompt_tokens": len(messages[1]["content"]), "output_tokens": 1}
            return text

    llm = CountingLLM([step(1, "Search[a]"), step(2, "Finish[3]")])
    react = ReAct(llm, FakeRetriever())
    react.inference("How many?")
    assert react.prompt_tokens_per_call == [len(p) for p in llm.prompts]
    assert react.usage["prompt_tokens"] == max(react.prompt_tokens_per_call)


# ---------------------------------------------------------------------------
# Round 2: compression / 第二轮：压缩
# ---------------------------------------------------------------------------


def test_compress_step_replaces_the_passages_with_the_summary():
    outputs = [step(1, "Search[a]"), "Summary of a.", step(2, "Search[c]"), "  ", step(3, "Finish[3]")]
    react, prompts, _, pred = run(outputs, compress="step")
    # The compression call: question, the passages in the Observation format, the instruction.
    # 压缩调用：问题、按 Observation 格式的段落、指令。
    assert prompts[1].startswith(
        "Question: How many?\nPassages:\nDoc 1 (Title: Title 1) text 1-1\nDoc 2 (Title: Title 2) text 2-1\n"
        "Doc 3 (Title: Title 1) text 1-2\nSummarize the information"
    )
    assert "Observation 1: Summary of a.\n" in prompts[2] and "text 1-1" not in prompts[2]
    # An empty summary -> "No relevant information."   摘要为空 -> "No relevant information."
    assert "Observation 2: No relevant information.\n" in prompts[4]
    # The compression calls are logged apart from the ReAct outputs.   压缩调用和 ReAct 的输出分开记录。
    assert react.llm_outputs == [outputs[0], outputs[2], outputs[4]]
    assert [(c["step"], c["doc_ids"], c["output"]) for c in react.compress_log] == [
        (1, ["1-1", "2-1", "1-2"], "Summary of a."),
        (2, ["6-1", "1-1", "2-1"], "  "),
    ]
    assert pred == "3"


def test_compress_step_facts_uses_the_fact_list_prompt():
    outputs = [step(1, "Search[a]"), "[Title 1] fact.", step(2, "Finish[3]")]
    react, prompts, _, pred = run(outputs, compress="step_facts")
    # Same passages as step, but the fact-list instruction.   段落与 step 相同，但指令是列事实。
    assert prompts[1].startswith("Question: How many?\nPassages:\nDoc 1 (Title: Title 1) text 1-1\n")
    assert "List every fact in these passages" in prompts[1] and "Summarize the information" not in prompts[1]
    assert "Observation 1: [Title 1] fact.\n" in prompts[2] and "text 1-1" not in prompts[2]
    assert [c["output"] for c in react.compress_log] == ["[Title 1] fact."]
    assert pred == "3"


def test_compress_cumulative_keeps_one_knowledge_text_at_the_end():
    outputs = [step(1, "Search[a]"), "K1", step(2, "Search[c]"), "K2", step(3, "Finish[3]")]
    react, prompts, _, _ = run(outputs, compress="cumulative")
    assert "Known information: \nNew passages:\nDoc 1 (Title: Title 1)" in prompts[1]
    assert prompts[2].endswith("Observation 1: Knowledge updated.\nKnowledge so far:\nK1\nThought 2:")
    assert "Known information: K1\nNew passages:\nDoc 1 (Title: Title 6)" in prompts[3]
    assert prompts[4].endswith("Knowledge so far:\nK2\nThought 3:") and prompts[4].count("Knowledge so far:") == 1
    assert format_knowledge("") == ""


def test_compress_cumulative_facts_uses_the_fact_list_prompt():
    outputs = [step(1, "Search[a]"), "[Title 1] f1", step(2, "Search[c]"), "[Title 1] f1\n[Title 6] f6"]
    outputs.append(step(3, "Finish[3]"))
    react, prompts, _, _ = run(outputs, compress="cumulative_facts")
    assert "Known facts:\n\nNew passages:\nDoc 1 (Title: Title 1)" in prompts[1]
    assert "Do not answer the question" in prompts[1] and "Update the known information" not in prompts[1]
    assert prompts[2].endswith("Observation 1: Knowledge updated.\nKnowledge so far:\n[Title 1] f1\nThought 2:")
    assert "Known facts:\n[Title 1] f1\nNew passages:\nDoc 1 (Title: Title 6)" in prompts[3]
    assert prompts[4].endswith("Knowledge so far:\n[Title 1] f1\n[Title 6] f6\nThought 3:")


def test_compression_drops_passages_that_do_not_fit():
    # FakeLLM counts characters as tokens; the limit leaves room for the first passage only.
    # FakeLLM 把字符数当 token 数；上限只放得下第一个段落。
    outputs = [step(1, "Search[a]"), "[Title 1] f", step(2, "Finish[3]")]
    llm = FakeLLM(outputs)
    react = ReAct(llm, FakeRetriever(), compress="step_facts", compress_max_new_tokens=0)
    first_only = COMPRESS_STEP_FACTS_TEMPLATE.format(question="How many?", passages="Doc 1 (Title: Title 1) text 1-1\n")
    react.context_limit = len(first_only)
    react.inference("How many?")
    assert llm.prompts[1] == first_only
    assert react.compress_log[0]["doc_ids"] == ["1-1"] and react.compress_log[0]["passages_dropped"] == 2


# ---------------------------------------------------------------------------
# Oracle / Oracle
# ---------------------------------------------------------------------------

GOLD = [{"id": f"{n}-1", "title": f"Title {n}", "contents": f"text {n}"} for n in (1, 2)]


def oracle(outputs, gold=GOLD, **switches):
    llm = FakeLLM(outputs)
    react = ReAct(llm, None, **switches)
    path, pred = react.oracle_inference("How many?", gold)
    return react, llm.prompts, path, pred


def test_oracle_model_finishes():
    react, prompts, path, pred = oracle([" There are two.\nAction 2: Finish[2]\nObservation 2:"])
    assert prompts[0].endswith(
        "Question: How many?\nThought 1: I need to find the documents relevant to the question.\n"
        "Action 1: Search[How many?]\n"
        "Observation 1: Doc 1 (Title: Title 1) text 1\nDoc 2 (Title: Title 2) text 2\n"
        "All documents relevant to the question are given in Observation 1 above; no more searching is needed.\n"
        "Question: How many?\n"
        "Using only these documents, write your reasoning in Thought 2, then give the final answer as "
        "Action 2: Finish[answer].\nThought 2:"
    )
    assert pred == "2" and react.finish_reason == "model" and not react.forced_finish
    assert react.oracle_info == {"given": 2, "dropped_for_length": 0, "replaced_action": None}
    assert [d["id"] for d in path[0]["docs"]] == ["1-1", "2-1"] and path[1] == {
        "think": "There are two.",
        "prediction": "2",
    }


def test_oracle_other_action_is_replaced_by_the_forced_answer():
    react, prompts, _, pred = oracle([" Let me check.\nAction 2: Search[more]\nObservation 2:", "2]"])
    assert prompts[1].endswith("Finish[answer].\nThought 2: Let me check.\nAction 2: Finish[")
    assert pred == "2" and react.finish_reason == "forced" and react.forced_finish
    assert react.oracle_info["replaced_action"] == "search"
    # No "Action 2:" at all: the first line is the thought, then the forced answer.
    # 完全没有 "Action 2:"：第一行当作 thought，然后强制作答。
    react, prompts, _, _ = oracle([" Just thinking\nmore", "3]"])
    assert prompts[1].endswith("Thought 2: Just thinking\nAction 2: Finish[")
    assert react.oracle_info["replaced_action"] == "invalid"


def test_oracle_long_prompts():
    _, prompts, _, _ = oracle([" x\nAction 2: Finish[2]"])
    # Longer than max_prompt_tokens: no thought, the answer is forced right after Observation 1.
    # 超过 max_prompt_tokens：不生成 thought，紧接 Observation 1 强制作答。
    react, limited, _, pred = oracle(["5]"], max_prompt_tokens=len(prompts[0]) - 1)
    assert len(limited) == 1 and limited[0].endswith("Finish[answer].\nAction 2: Finish[")
    assert react.finish_reason == "max_prompt" and pred == "5"
    # Does not fit in the context: passages are dropped from the end.   放不进上下文：从末尾去掉段落。
    react, _, path, _ = oracle([" x\nAction 2: Finish[1]"], context_limit=len(prompts[0]) - 1 + 1024)
    assert react.oracle_info["given"] == 1 and react.oracle_info["dropped_for_length"] == 1
    assert [d["id"] for d in path[0]["docs"]] == ["1-1"]


# ---------------------------------------------------------------------------
# Dev subset / dev 子集
# ---------------------------------------------------------------------------


def load_make_dev_subset():
    spec = importlib.util.spec_from_file_location(
        "make_dev_subset", config.REPO_ROOT / "scripts" / "tools" / "make_dev_subset.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.make_dev_subset


def test_make_dev_subset_leaves_out_duplicate_ids_and_test_questions():
    make_dev_subset = load_make_dev_subset()
    rows = [
        {"id": "q1", "question": "one?"},
        {"id": "dup", "question": "two?"},
        {"id": "q3", "question": "in the test set?"},
        {"id": "dup", "question": "another two?"},
        {"id": "q5", "question": "five?"},
        {"id": "q6", "question": "six?"},
    ]
    query_lines = [json.dumps(r) + "\n" for r in rows]
    qrels_lines = ["q1 0 1-1 1\n", "dup 0 2-1 1\n", "q5 0 5-1 1\n", "q6 0 6-1 1\n", "q6 0 7-1 1\n"]

    queries, qrels = make_dev_subset(query_lines, qrels_lines, size=3, seed=0, test_questions=["in the test set?"])
    assert sorted(json.loads(line)["id"] for line in queries) == ["q1", "q5", "q6"]
    assert qrels == ["q1 0 1-1 1\n", "q5 0 5-1 1\n", "q6 0 6-1 1\n", "q6 0 7-1 1\n"]
    # Same seed, same draw.   同样的种子，同样的结果。
    assert make_dev_subset(query_lines, qrels_lines, 3, 0, ["in the test set?"]) == (queries, qrels)


def test_committed_dev_subset():
    queries = [json.loads(line) for line in config.DEV_QUERIES_PATH.read_text(encoding="utf-8").splitlines()]
    qrels_ids = {line.split()[0] for line in config.DEV_QRELS_PATH.read_text(encoding="utf-8").splitlines()}
    ids = [q["id"] for q in queries]
    assert len(ids) == len(set(ids)) == config.DEV_SIZE
    assert set(ids) == qrels_ids
