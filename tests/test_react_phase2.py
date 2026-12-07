"""
Tests for the Phase 2 switches of methods/react.py (memory, skip_seen, controller) and scripts/make_dev_subset.py.
methods/react.py 的 Phase 2 开关（memory、skip_seen、controller）和 scripts/make_dev_subset.py 的测试。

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
from dra.prompts import REACT_INSTRUCTION, REACT_MEMORY_LINE, REACT_REDIRECT, format_memory, react_instruction


class FakeLLM:
    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.prompts = []

    def generate(self, messages, max_new_tokens=1024, temperature=0.7, stop_sequences=None):
        self.prompts.append(messages[1]["content"])
        return self.outputs.pop(0)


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

    def search_for_step(self, query, exclude=None):
        self.excludes.append(exclude)
        ids = RANKINGS[query]
        shown = [pid for pid in ids if not exclude or pid not in exclude][:3]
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
    assert all("Memory" not in p and "no new entities" not in p for p in default_prompts)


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

REDIRECT = REACT_REDIRECT.format(k=2)


def test_redirect_then_stop():
    outputs = [
        step(1, "Search[a]"),  # new entities / 有新实体
        step(2, "Search[b]"),  # none new: 1 / 没有新实体：1
        step(3, "Lookup[text]"),  # not counted / 不计入
        step(4, "Search[b]"),  # none new: 2 -> redirect / 没有新实体：2 -> redirect
        step(5, "Search[b]"),  # after the redirect, none new -> stop / redirect 之后仍没有 -> 停止
        "7]",
    ]
    react, prompts, path, pred = run(outputs, memory=True, controller="redirect")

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
    assert REACT_REDIRECT.format(k=1) in prompts[2]
    assert "Your last 1 searches" in prompts[2]
    assert react.num_redirects == 1


def test_max_iter_still_applies_with_the_controller():
    react, _, _, _ = run([step(1, "Search[a]"), step(2, "Search[c]"), "5]"], max_iter=2, controller="redirect")
    assert react.finish_reason == "max_iter" and react.num_redirects == 0


# ---------------------------------------------------------------------------
# Dev subset / dev 子集
# ---------------------------------------------------------------------------


def load_make_dev_subset():
    spec = importlib.util.spec_from_file_location(
        "make_dev_subset", config.REPO_ROOT / "scripts" / "make_dev_subset.py"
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
