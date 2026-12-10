"""
ReAct: the LLM alternates Thought / Action / Observation steps and decides itself when and what to search.
ReAct：LLM 交替写出 Thought / Action / Observation，自己决定什么时候检索、检索什么。

Copied from the official ReAct_Model (external/total-recall-qa/c5_task_evaluation/methods/
retrieval_augmented_models.py, lines 268-623): the same instruction, the same 6 few-shot examples, the same
parsing, loop and stop strings, so the reproduction behaves like the paper's code, including its quirks
(listed below). Only the infrastructure is ours: the LLM (dra.llm.LLM) and the retriever
(dra.retrieval.StepRetriever). tests/test_react.py runs this class and the official one side by side with
the same scripted LLM outputs and checks that every prompt and every result is identical.
照搬官方 ReAct_Model（retrieval_augmented_models.py 第 268-623 行）：同样的指令、同样的 6 个示例、同样的解析方式、
循环和停止字符串，使复现的行为和论文代码一致，连它的特殊之处也一样（见下）。只有基础设施是我们自己的：
LLM（dra.llm.LLM）和检索器（dra.retrieval.StepRetriever）。tests/test_react.py 用同一组预设的 LLM 输出
同时运行本类和官方类，检查每一个 prompt 和每一个结果都完全相同。

One round (at most max_iter = 20) / 每一轮（最多 max_iter = 20 轮）：
    1. the LLM continues the prompt from "Thought N:" and is stopped at "Observation N:"
       LLM 从 "Thought N:" 接着写，写到 "Observation N:" 时被停下
    2. the text is split at "Action N:" into thought and action; if that fails, the LLM is asked again
       for the action alone
       按 "Action N:" 把文字切成 thought 和 action；切不开时，让 LLM 单独再写一次 action
    3. a regular expression finds "Word[...]" in the action:
         Search[x]  -> retrieve x, the top 3 passages become the observation
         Lookup[x]  -> the next sentence containing x in the passages of the last search (no retrieval)
         Finish[x]  -> x is the answer, stop
       用正则表达式在 action 里找 "单词[...]"：
         Search[x]  -> 检索 x，前 3 个段落作为 observation
         Lookup[x]  -> 在上次检索到的段落里找下一句含 x 的句子（不检索）
         Finish[x]  -> x 就是答案，结束
    4. "Thought N / Action N / Observation N" is appended to the prompt, next round
       把 "Thought N / Action N / Observation N" 接到 prompt 后面，进入下一轮
    No Finish after the last round -> "Action N+1: Finish[" is appended and the LLM writes only the answer.
    最后一轮结束还没有 Finish -> 在 prompt 后面加上 "Action N+1: Finish["，让 LLM 只写答案。

Quirks of the official code that are kept on purpose / 有意保留的官方代码特点：
    - A round whose action has no "Word[...]" is skipped: nothing is added to the prompt, but the round counts.
      action 里找不到 "单词[...]" 的一轮被跳过：不往 prompt 里加任何东西，但轮数照样计算。
    - If no round of a question has a valid action, the final check reads an unassigned variable and raises
      an error (UnboundLocalError, a kind of NameError), which stops the whole run, as in the official code.
      The run can then be resubmitted: 05 resumes after the questions already finished.
      如果一道题的所有轮都没有有效的 action，最后的检查会读取一个没有赋值的变量而报错
      （UnboundLocalError，NameError 的一种），整个运行停止，与官方一致。之后可以重新提交：05 会接着已完成的题往下跑。
    - The instruction says Search "returns the first paragraph"; in fact it returns the top 3 passages.
      指令里说 Search "返回第一段"；实际返回的是前 3 个段落。
    - The final forced Finish uses the LLM's default temperature (0.7), not the temperature argument.
      最后强制 Finish 用的是 LLM 的默认温度（0.7），而不是 temperature 参数。
"""

import re
import time

from ..evaluation import entity_id
from ..prompts import (
    COMPRESS_CUMULATIVE_FACTS_TEMPLATE,
    COMPRESS_CUMULATIVE_OBSERVATION,
    COMPRESS_CUMULATIVE_TEMPLATE,
    COMPRESS_STEP_FACTS_TEMPLATE,
    COMPRESS_STEP_TEMPLATE,
    ORACLE_REACT_REMINDER,
    ORACLE_THOUGHT,
    format_knowledge,
    format_memory,
    format_memory_v2,
    format_passages,
    passage_title,
    react_instruction,
    redirect_text,
)

SKIP_SEEN = ("none", "passage", "document")
CONTROLLERS = ("none", "redirect")
MEMORY_FORMATS = ("v1", "v2")
COMPRESS = ("none", "step", "step_facts", "cumulative", "cumulative_facts")

# The forced answer writes at most this many tokens (official: 32), so its prompt must leave room for them.
# 强制作答最多写这么多个 token（官方：32），所以它的 prompt 要给它们留出位置。
FINISH_MAX_NEW_TOKENS = 32

# The 6 few-shot examples ("webthink_simple6", from the original ReAct HotpotQA notebook),
# copied character for character from the official ReAct_Model.__init__ (lines 277-405).
# 6 个示例（"webthink_simple6"，来自 ReAct 原作者的 HotpotQA notebook），
# 从官方 ReAct_Model.__init__（第 277-405 行）逐字复制。
# Long lines and quote style are kept as in the official file: no reformatting here, and the line-length
# check is switched off for this file in pyproject.toml.
# 长行和引号风格保持官方文件的原样：这里不重新格式化，pyproject.toml 里也对本文件关闭了行长检查。
# fmt: off
REACT_EXAMPLES = {
    "webthink_simple6": [
        {
            "question": 'What is the elevation range for the area that the eastern sector of the Colorado orogeny extends into?',
            "steps": [
                {
                    "Thought": 'I need to search Colorado orogeny, find the area that the eastern sector of the Colorado orogeny extends into, then find the elevation range of the area.',
                    "Action": 'Search[Colorado orogeny]',
                    "Observation": 'The Colorado orogeny was an episode of mountain building (an orogeny) in Colorado and surrounding areas.'
                },
                {
                    "Thought": 'It does not mention the eastern sector. So I need to look up eastern sector.',
                    "Action": 'Lookup[eastern sector]',
                    "Observation": '(Result 1 / 1) The eastern sector extends into the High Plains and is called the Central Plains orogeny.',
                },
                {
                    "Thought": 'The eastern sector of Colorado orogeny extends into the High Plains. So I need to search High Plains and find its elevation range.',
                    "Action": 'Search[High Plains]',
                    "Observation": 'High Plains refers to one of two distinct land regions:',
                },
                {
                    "Thought": 'I need to instead search High Plains (United States).',
                    "Action": 'Search[High Plains (United States)]',
                    "Observation": 'The High Plains are a subregion of the Great Plains. From east to west, the High Plains rise in elevation from around 1,800 to 7,000 ft (550 to 2,130 m).',
                },
                {
                    "Thought": 'High Plains rise in elevation from around 1,800 to 7,000 ft, so the answer is 1,800 to 7,000 ft.',
                    "Action": 'Finish[1,800 to 7,000 ft]',
                }
            ]
        },
        {
            "question": 'Musician and satirist Allie Goertz wrote a song about the \"The Simpsons\" character Milhouse, who Matt Groening named after who?',
            "steps": [
                {
                    "Thought": 'The question simplifies to \"The Simpsons\" character Milhouse is named after who. I only need to search Milhouse and find who it is named after.',
                    "Action": 'Search[Milhouse]',
                    "Observation": 'Milhouse Mussolini Van Houten is a recurring character in the Fox animated television series The Simpsons voiced by Pamela Hayden and created by Matt Groening.',
                },
                {
                    "Thought": 'The paragraph does not tell who Milhouse is named after, maybe I can look up \"named after\".',
                    "Action": 'Lookup[named after]',
                    "Observation": '(Result 1 / 1) Milhouse was named after U.S. president Richard Nixon, whose middle name was Milhous.',
                },
                {
                    "Thought": 'Milhouse was named after U.S. president Richard Nixon, so the answer is Richard Nixon.',
                    "Action": 'Finish[Richard Nixon]',
                }
            ]
        },
        {
            "question": 'Which documentary is about Finnish rock groups, Adam Clayton Powell or The Saimaa Gesture?',
            "steps": [
                {
                    "Thought": 'I need to search Adam Clayton Powell and The Saimaa Gesture, and find which documentary is about Finnish rock groups.',
                    "Action": 'Search[Adam Clayton Powell]',
                    "Observation": "Could not find [Adam Clayton Powell]. Similar: ['Adam Clayton Powell III', 'Seventh Avenue (Manhattan)', 'Adam Clayton Powell Jr. State Office Building', 'Isabel Washington Powell', 'Adam Powell', 'Adam Clayton Powell (film)', 'Giancarlo Esposito'].",
                },
                {
                    "Thought": 'To find the documentary, I can search Adam Clayton Powell (film).',
                    "Action": 'Search[Adam Clayton Powell (film)]',
                    "Observation": 'Adam Clayton Powell is a 1989 American documentary film directed by Richard Kilberg.\nThe film is about the rise and fall of influential African-American politician Adam Clayton Powell Jr.[3][4] It was later aired as part of the PBS series The American Experience.',
                },
                {
                    "Thought": 'Adam Clayton Powell (film) is a documentary about an African-American politician, not Finnish rock groups. So the documentary about Finnish rock groups must instead be The Saimaa Gesture.',
                    "Action": 'Finish[The Saimaa Gesture]',
                },
            ]

        },
        {
            "question": 'What profession does Nicholas Ray and Elia Kazan have in common?',
            "steps": [
                {
                    "Thought": 'I need to search Nicholas Ray and Elia Kazan, find their professions, then find the profession they have in common.',
                    "Action": 'Search[Nicholas Ray]',
                    "Observation": 'Nicholas Ray (born Raymond Nicholas Kienzle Jr., August 7, 1911 \u2013 June 16, 1979) was an American film director, screenwriter, and actor best known for the 1955 film Rebel Without a Cause.',
                },
                {
                    "Thought": 'Professions of Nicholas Ray are director, screenwriter, and actor. I need to search Elia Kazan next and find his professions.',
                    "Action": 'Search[Elia Kazan]',
                    "Observation": 'Elia Kazan was an American film and theatre director, producer, screenwriter and actor.',
                },
                {
                    "Thought": 'Professions of Elia Kazan are director, producer, screenwriter, and actor. So profession Nicholas Ray and Elia Kazan have in common is director, screenwriter, and actor.',
                    "Action": 'Finish[director, screenwriter, actor]',
                },
            ]
        },
        {
            "question": "Which magazine was started first Arthur's Magazine or First for Women?",
            "steps": [
                {
                    "Thought": "I need to search Arthur's Magazine and First for Women, and find which was started first.",
                    "Action": "Search[Arthur's Magazine]",
                    "Observation": "Arthur's Magazine (1844-\u0080\u00931846) was an American literary periodical published in Philadelphia in the 19th century.",
                },
                {
                    "Thought": "Arthur's Magazine was started in 1844. I need to search First for Women next.",
                    "Action": 'Search[First for Women]',
                    "Observation": "First for Women is a woman's magazine published by Bauer Media Group in the USA.[1] The magazine was started in 1989.",
                },
                {
                    "Thought": "First for Women was started in 1989. 1844 (Arthur's Magazine) < 1989 (First for Women), so Arthur's Magazine was started first.",
                    "Action": "Finish[Arthur's Magazine]",
                },
            ]
        },
        {
            "question": 'Were Pavel Urysohn and Leonid Levin known for the same type of work?',
            "steps": [
                {
                    "Thought": 'I need to search Pavel Urysohn and Leonid Levin, find their types of work, then find if they are the same.',
                    "Action": 'Search[Pavel Urysohn]',
                    "Observation": 'Pavel Samuilovich Urysohn (February 3, 1898 \u00e2\u0080\u0093 August 17, 1924) was a Soviet mathematician who is best known for his contributions in dimension theory.',
                },
                {
                    "Thought": 'Pavel Urysohn is a mathematician. I need to search Leonid Levin next and find its type of work.',
                    "Action": 'Search[Leonid Levin]',
                    "Observation": 'Leonid Anatolievich Levin is a Soviet-American mathematician and computer scientist.',
                },
                {
                    "Thought": 'Leonid Levin is a mathematician and computer scientist. So Pavel Urysohn and Leonid Levin have the same type of work.',
                    "Action": 'Finish[yes]',
                },
            ]
        },
    ]
}
# fmt: on


def build_examples_text(examples):
    """
    Turn the examples into prompt text, as the official __init__ does (lines 406-412):
        Question: ...
        Thought 1: ...
        Action 1: ...
        Observation 1: ...
        (empty line after every example)
    把示例拼成 prompt 文字，与官方 __init__（第 406-412 行）相同（格式见上，每个示例后空一行）。
    """
    examples_text = ""
    for example in examples["webthink_simple6"]:
        examples_text += f"Question: {example['question']}\n"
        for step_i, think_step in enumerate(example["steps"]):
            for step_key, step_val in think_step.items():
                examples_text += f"{step_key} {step_i + 1}: {step_val}\n"
        examples_text += "\n"
    return examples_text


class ReAct:
    """
    ReAct deep research agent. / ReAct 深度研究智能体。

    llm:       dra.llm.LLM (or anything with generate(messages, max_new_tokens=..., temperature=...,
               stop_sequences=...) -> text)
    retriever: dra.retrieval.StepRetriever (or anything with search_for_step(query) -> (docs, ranked))
    max_iter:  maximum number of rounds (official default 20)   最多轮数（官方默认 20）

    Phase 2 switches (all off = the official ReAct, prompt for prompt; see tests/test_react.py).
    An "entity" / "document" is a Wikipedia article (passage id prefix, evaluation.entity_id).
    Phase 2 的开关（全部关闭 = 官方 ReAct，prompt 逐字相同；见 tests/test_react.py）。
    "实体" / "文档" 指一篇维基百科文章（段落 id 前缀，evaluation.entity_id）。
    memory:        a "Memory:" block at the end of every prompt, plus one sentence in the instruction. Rebuilt for
                   every LLM call, not kept in the history; absent before the first search.
                   每个 prompt 末尾加 "Memory:" 块，并在指令里加一句。每次调用 LLM 时重新生成，不留在历史里；
                   第一次检索前没有。
    memory_format: "v1" (phase2-v1): the passages shown so far, grouped by document ("- <title>: <passage ids>");
                   "v2" (round 2): the question, the titles of the documents shown so far and a hint
                   (prompts.format_memory_v2).
                   "v1"（phase2-v1）：到目前为止展示过的段落，按文档分组（"- 标题: 段落 id"）；
                   "v2"（第二轮）：问题、到目前为止展示过的文档标题和一句提示（prompts.format_memory_v2）。
    skip_seen:     "none" (official); "passage": a Search never shows a passage already shown for this question;
                   "document": a Search never shows a passage of a document shown in an earlier Search (the
                   first Search is unchanged; several passages of one new document may appear in one Search).
                   The next-ranked passages are shown instead.
                   "none"（官方）；"passage"：Search 不再展示这道题已经展示过的段落；"document"：Search 不再展示之前的
                   Search 里出现过的文档的段落（第一次 Search 不变；同一次 Search 里一篇新文档可以出现多个段落）。
                   改为展示排名靠后的段落。
    controller:    "none" (official) or "redirect": after stagnation_k Search steps in a row without a new
                   document, the reminder (prompts.redirect_text) is added once at the end of the next prompt.
                   A Search with a new document resets the count. Only Search steps count (Lookup, Finish and
                   invalid rounds do not).
                   "none"（官方）或 "redirect"：连续 stagnation_k 次 Search 都没有新文档后，在下一次的 prompt 末尾加一次
                   提醒（prompts.redirect_text）。有新文档的 Search 会把计数清零。只计 Search（Lookup、Finish、无效的轮不算）。
    stagnation_k:  see controller (default 2; round 2 uses 1)   见 controller（默认 2；第二轮用 1）
    redirect_stop: phase2-v1 behaviour: if the Search right after a reminder again has no new document, stop
                   and force the answer. Off by default (round 2: the controller only reminds).
                   phase2-v1 的行为：提醒之后紧接着的 Search 仍然没有新文档，就停止并强制作答。默认关闭
                   （第二轮：控制器只提醒）。
    compress:      "none" (official); "step": after every Search one extra LLM call summarises its passages and
                   the summary replaces them in the Observation; "cumulative": the extra call merges the old
                   knowledge and the new passages into new knowledge, put at the end of every prompt
                   ("Knowledge so far:"), and the Observation is only "Knowledge updated."; "step_facts": like
                   "step", but the call lists the facts about the question's entities instead of summarising
                   (prompts.COMPRESS_STEP_FACTS_TEMPLATE); "cumulative_facts": like "cumulative", with a fact
                   list and no conclusions (prompts.COMPRESS_CUMULATIVE_FACTS_TEMPLATE). Lookup still works on
                   the original passages. Outputs are logged in self.compress_log.
                   "none"（官方）；"step"：每次 Search 之后多调用一次 LLM 总结这些段落，摘要代替 Observation 里的段落；
                   "cumulative"：多出的这次调用把旧知识和新段落合并成新的知识，放在每个 prompt 的末尾
                   （"Knowledge so far:"），Observation 只写 "Knowledge updated."；"step_facts"：和 "step" 一样，
                   但这次调用列出与问题中实体有关的事实，而不是总结（prompts.COMPRESS_STEP_FACTS_TEMPLATE）；
                   "cumulative_facts"：和 "cumulative" 一样，但知识是事实列表、不写结论
                   （prompts.COMPRESS_CUMULATIVE_FACTS_TEMPLATE）。
                   Lookup 仍然查原始段落。
                   输出记在 self.compress_log 里。
    max_prompt_tokens: if a round's prompt has more tokens than this (llm.count_tokens), the agent stops and
                   must answer (finish_reason "max_prompt"). None (default, official) = no check.
                   如果某一轮的 prompt 超过这么多 token（llm.count_tokens），就停止并强制作答（finish_reason
                   "max_prompt"）。None（默认，官方）= 不检查。
    context_limit: tokens the LLM can take (prompt + output, e.g. vLLM max_model_len). If the forced-answer
                   prompt would not fit, the last round is left out of it. None = no check.
                   LLM 能接受的 token 数（prompt + 输出，例如 vLLM 的 max_model_len）。如果强制作答的 prompt 放不下，
                   就不把最后一轮放进去。None = 不检查。

    "New entity" / new document: an entity of a shown passage that was not among the entities of the passages
    shown before in this question. Computed for every Search, whatever the switches, and logged in
    self.search_log with the ranks (1 = top) of the shown passages in that Search's ranking.
    "新实体" / 新文档：展示的段落里，有实体不在这道题之前展示过的段落的实体里。不论开关如何，每次 Search 都会计算，
    并和展示的段落在这次 Search 排序里的名次（1 = 第一名）一起记在 self.search_log 里。
    """

    def __init__(
        self,
        llm,
        retriever,
        max_iter=20,
        memory=False,
        skip_seen="none",
        controller="none",
        stagnation_k=2,
        memory_format="v1",
        redirect_stop=False,
        compress="none",
        compress_max_new_tokens=512,
        max_prompt_tokens=None,
        context_limit=None,
    ):
        if (
            skip_seen not in SKIP_SEEN
            or controller not in CONTROLLERS
            or memory_format not in MEMORY_FORMATS
            or compress not in COMPRESS
        ):
            raise ValueError(
                f"skip_seen must be one of {SKIP_SEEN}, controller one of {CONTROLLERS}, "
                f"memory_format one of {MEMORY_FORMATS}, compress one of {COMPRESS}"
            )
        self.llm = llm
        self.retriever = retriever
        self.max_iter = max_iter
        self.memory = memory
        self.memory_format = memory_format
        self.skip_seen = skip_seen
        self.controller = controller
        self.stagnation_k = stagnation_k
        self.redirect_stop = redirect_stop
        self.compress = compress
        self.compress_max_new_tokens = compress_max_new_tokens
        self.max_prompt_tokens = max_prompt_tokens
        self.context_limit = context_limit
        self.instruction = react_instruction(memory, memory_format)
        self.pattern_action = r"^(\w+)\[(.+?)\]$"
        self.current_step_template = (
            "Thought {iter_num}: {think}\nAction {iter_num}: {action_text}\nObservation {iter_num}: {observation}\n"
        )
        self.examples_text = build_examples_text(REACT_EXAMPLES)
        # Raw LLM outputs, token counts and whether the answer came from the forced Finish, for the current
        # question (ours, for analysis; not in the official code).
        # 当前这道题的 LLM 原始输出、token 数，以及答案是否来自强制 Finish（我们加的，用于分析；官方代码没有）。
        self.llm_outputs = []
        self.usage = None
        self.prompt_tokens_per_call = []
        self.forced_finish = None
        # Phase 2, per question (reset in inference).   Phase 2，每题的状态（在 inference 里重置）。
        self.search_log = []  # one entry per Search: shown ids, new entities, controller action / 每次 Search 一条
        self.finish_reason = None  # "model", "max_iter", "max_prompt" or "controller"
        self.num_redirects = 0
        self.redirect_successes = 0  # redirects followed by a Search with a new entity / redirect 后找到了新实体
        self.compress_log = []  # one entry per compression call / 每次压缩调用一条
        self.forced_prompt_without_last_round = False  # see context_limit / 见 context_limit
        self.oracle_info = None  # oracle_inference only / 仅 oracle_inference

    # ------------------------------------------------------------------
    # Phase 2: memory, seen passages and the controller
    # Phase 2：记忆、已展示的段落和控制器
    # ------------------------------------------------------------------

    def _reset_question_state(self):
        self.shown_ids = set()  # passage ids shown so far / 已展示过的段落 id
        self.seen_entities = set()  # their entities / 它们的实体
        self.memory_entries = {}  # entity id -> {"title", "passage_ids"}, in first-shown order / 按首次展示顺序
        self.stagnant = 0  # Search steps in a row without a new entity / 连续没有新实体的 Search 次数
        self.redirect_pending = False  # add the redirect text to the next prompt / 下一次 prompt 要加 redirect
        self.awaiting_redirect_result = (
            False  # the next Search decides: continue or stop / 下一次 Search 决定继续还是停
        )
        self.search_log = []
        self.num_redirects = 0
        self.redirect_successes = 0
        self.knowledge = ""  # --compress cumulative / 累积压缩的知识
        self.compress_log = []
        self.forced_prompt_without_last_round = False
        self.oracle_info = None

    def _start_question(self, question, generation_temp):
        """
        Reset everything kept per question (official state and Phase 2 state).
        重置每道题的所有状态（官方的状态和 Phase 2 的状态）。
        """
        self.question = question
        self.generation_temp = generation_temp
        self.page = None  # passages of the last Search / 上次 Search 得到的段落正文
        self.lookup_keyword = None  # current Lookup keyword / 当前 Lookup 的关键词
        self.lookup_list = None  # sentences containing it / 含该关键词的句子
        self.lookup_cnt = None  # how many of them were shown / 已经给出了几句
        self.llm_outputs = []
        self.last_prompt = None
        # usage["prompt_tokens"]: the longest prompt; prompt_tokens_per_call: every ReAct call in order (not the
        # compression calls).   usage["prompt_tokens"]：最长的 prompt；prompt_tokens_per_call：按顺序记录每次
        # ReAct 调用（不含压缩调用）。
        self.usage = {"llm_calls": 0, "prompt_tokens": 0, "output_tokens": 0}
        self.prompt_tokens_per_call = []
        self.forced_finish = False
        self.finish_reason = None
        self._reset_question_state()

    def _prompt_end(self, redirect=False):
        """
        Text added at the end of the prompt of an LLM call, before "Thought N:" or "Action N: Finish[": the memory
        block (if memory is on), the knowledge (--compress cumulative) and the reminder (only in the round right
        after a redirect). Empty with all switches off.
        每次调用 LLM 时加在 prompt 末尾（"Thought N:" 或 "Action N: Finish[" 之前）的文字：记忆块（开了记忆时）、
        知识（--compress cumulative）和提醒（只在 redirect 之后紧接着的那一轮）。所有开关关闭时为空。
        """
        text = ""
        if self.memory:
            if self.memory_format == "v2":
                text += format_memory_v2(self.question, self.memory_entries)
            else:
                text += format_memory(self.memory_entries)
        if self.compress in ("cumulative", "cumulative_facts"):
            text += format_knowledge(self.knowledge)
        if redirect:
            text += redirect_text(self.stagnation_k)
        return text

    def _too_long(self, messages, limit):
        # True if the messages have more than limit tokens (no check without a limit). / 超过 limit 个 token 时为 True。
        return limit is not None and self.llm.count_tokens(messages) > limit

    def _compress_passages(self, iter_num, docs):
        """
        --compress: one extra LLM call on this Search's passages (and, cumulative, the old knowledge). Returns the
        stripped output; the call is logged in self.compress_log (not in llm_outputs).
        --compress：对这次 Search 的段落（累积压缩时还有旧知识）多调用一次 LLM。返回去掉首尾空白的输出；
        这次调用记在 self.compress_log 里（不在 llm_outputs 里）。
        """
        # With many passages (e.g. --topk 10 or more) the call may not fit in context_limit: passages are dropped from the
        # end until it does (logged as passages_dropped).
        # 段落很多时（例如 --topk 10 或更多），这次调用可能放不进 context_limit：从末尾去掉段落直到放得下（记为 passages_dropped）。
        limit = None if self.context_limit is None else self.context_limit - self.compress_max_new_tokens
        given = list(docs)
        while True:
            passages = format_passages(given)
            if self.compress in ("step", "step_facts"):
                template = COMPRESS_STEP_TEMPLATE if self.compress == "step" else COMPRESS_STEP_FACTS_TEMPLATE
                content = template.format(question=self.question, passages=passages)
            else:
                template = (
                    COMPRESS_CUMULATIVE_TEMPLATE
                    if self.compress == "cumulative"
                    else COMPRESS_CUMULATIVE_FACTS_TEMPLATE
                )
                content = template.format(question=self.question, knowledge=self.knowledge, passages=passages)
            messages = [{"role": "system", "content": ""}, {"role": "user", "content": content}]
            if len(given) <= 1 or not self._too_long(messages, limit):
                break
            given.pop()
        start = time.perf_counter()
        text = self.llm.generate(
            messages, max_new_tokens=self.compress_max_new_tokens, temperature=self.generation_temp
        )
        entry = {
            "step": iter_num,
            "doc_ids": [d["id"] for d in given],
            "passages_dropped": len(docs) - len(given),
            "output": text,
            "seconds": round(time.perf_counter() - start, 2),
        }
        entry.update(getattr(self.llm, "last_usage", None) or {})
        self.compress_log.append(entry)
        return text.strip()

    def _after_search(self, iter_num, docs, ranked_list=None):
        """
        Update the seen passages, the memory and the controller after a Search; returns the controller's action:
        "none", "redirect" (add the reminder to the next prompt) or "stop" (force the answer now; only with
        redirect_stop).
        每次 Search 之后更新已展示段落、记忆和控制器；返回控制器的动作："none"、"redirect"（下一次 prompt 加提醒）
        或 "stop"（现在就强制作答；只在 redirect_stop 时）。
        """
        ids = [d["id"] for d in docs]
        # Rank (1 = top) of each shown passage in this Search's ranking, None if not in it.
        # 每个展示的段落在这次 Search 排序里的名次（1 = 第一名），不在排序里时为 None。
        rank_of = {pid: r for r, (pid, _score) in enumerate(ranked_list or [], start=1)}
        ranks = [rank_of.get(pid) for pid in ids]
        new_entities = []
        for doc in docs:
            ent = entity_id(doc["id"])
            if ent not in self.seen_entities and ent not in new_entities:
                new_entities.append(ent)
            entry = self.memory_entries.setdefault(ent, {"title": passage_title(doc), "passage_ids": []})
            if doc["id"] not in entry["passage_ids"]:
                entry["passage_ids"].append(doc["id"])
        self.shown_ids.update(ids)
        self.seen_entities.update(new_entities)

        action = "none"
        if self.controller == "redirect":
            if new_entities:
                if self.awaiting_redirect_result:
                    self.redirect_successes += 1
                self.awaiting_redirect_result = False
                self.stagnant = 0
            elif self.awaiting_redirect_result and self.redirect_stop:
                action = "stop"
            else:
                # Without redirect_stop, a Search right after a reminder that again finds nothing new simply
                # counts again (with k = 1: another reminder).
                # 不开 redirect_stop 时，提醒之后紧接着的 Search 仍然没有新文档，就照常再计数（k = 1 时：再提醒一次）。
                self.awaiting_redirect_result = False
                self.stagnant += 1
                if self.stagnant >= self.stagnation_k:
                    action = "redirect"
                    self.num_redirects += 1
                    self.redirect_pending = True
                    self.awaiting_redirect_result = True
                    self.stagnant = 0
        self.search_log.append(
            {
                "step": iter_num,
                "doc_ids": ids,
                "ranks": ranks,
                "new_entities": len(new_entities),
                "stagnant": self.stagnant,
                "controller": action,
                # With a reranker (experiment 1): dense ranks of the shown passages and re-ranking seconds.
                # 有重排器时（实验 1）：展示的段落在稠密检索中的名次，以及重排用的秒数。
                **getattr(self.retriever, "last_info", {}),
            }
        )
        return action

    def _generate(self, messages, stop_sequences, **gen_kwargs):
        """
        Call the LLM and record its output and token counts for this question.
        调用 LLM，并记下这道题的输出和 token 数。
        """
        text = self.llm.generate(messages, stop_sequences=stop_sequences, **gen_kwargs)
        self.llm_outputs.append(text)
        # Prompt of the latest call (the user message), for --save_prompts in script 05.
        # 最近一次调用的 prompt（user 消息），供脚本 05 的 --save_prompts 使用。
        self.last_prompt = messages[-1]["content"]
        last = getattr(self.llm, "last_usage", None)
        if last:
            self.usage["llm_calls"] += 1
            self.usage["prompt_tokens"] = max(self.usage["prompt_tokens"], last["prompt_tokens"])
            self.usage["output_tokens"] += last["output_tokens"]
            self.prompt_tokens_per_call.append(last["prompt_tokens"])
        return text

    # ------------------------------------------------------------------
    # Parsing helpers, unchanged from the official code (lines 421-456)
    # 解析用的辅助函数，与官方代码相同（第 421-456 行）
    # ------------------------------------------------------------------

    @staticmethod
    def get_page_obs(page):
        # Not used by the retriever version, kept for completeness. / 检索器版本用不到，为完整保留。
        paragraphs = page.split("\n")
        paragraphs = [p.strip() for p in paragraphs if p.strip()]
        sentences = []
        for p in paragraphs:
            sentences += p.split(". ")
        sentences = [s.strip() + "." for s in sentences if s.strip()]
        return " ".join(sentences[:5])

    @staticmethod
    def clean_action(text):
        """
        Cut the text at "Observation N:" (in case the model kept writing).
        在 "Observation N:" 处截断（以防模型继续往下写）。
        """
        pattern = r"Observation \d+:\s*"
        match = re.search(pattern, text)
        return text[: match.start()].strip() if match else text.strip()

    @staticmethod
    def extract_action_text(text):
        """
        First "Word[...]" in the text, e.g. "Search[Leonid Levin]"; None if there is none.
        文字里第一个 "单词[...]"，例如 "Search[Leonid Levin]"；没有就返回 None。
        """
        pattern = r"\w+\[[^\]]*?\]"
        match = re.search(pattern, text)
        return match.group(0) if match else None

    def extract_action_type_entity(self, action_text):
        """
        "Search[Leonid Levin]" -> ("search", "Leonid Levin"); ("", "") if it does not match.
        "Search[Leonid Levin]" -> ("search", "Leonid Levin")；不匹配时返回 ("", "")。
        """
        match = re.match(self.pattern_action, action_text)
        if match:
            action_type = match.group(1).lower()
            action_entity = match.group(2)
        else:
            action_type, action_entity = "", ""
        return action_type, action_entity

    # ------------------------------------------------------------------
    # Actions (official lines 483-541; the Wikipedia web search of the original ReAct is not used)
    # 动作（官方第 483-541 行；原版 ReAct 的维基百科网页搜索不使用）
    # ------------------------------------------------------------------

    def retriever_search(self, search_query):
        """
        Search: retrieve, and keep the text of the passages as the "current page" for Lookup.
        As in the official code, the first line of each "contents" is treated as a title and dropped,
        and the passages are joined without a separator.
        Search：检索，并把段落正文存为 Lookup 用的"当前页面"。与官方一致，每个 "contents" 的第一行
        被当作标题去掉，各段落直接拼接、中间不加分隔。
        """
        if self.skip_seen == "passage":
            # Phase 2: do not show a passage again; the official call (below) is unchanged.
            # Phase 2：不再展示已展示过的段落；官方的调用（下面）保持不变。
            search_docs, ranked_list = self.retriever.search_for_step(search_query, exclude=set(self.shown_ids))
        elif self.skip_seen == "document":
            # Phase 2: no passage of a document shown in an earlier Search.   Phase 2：不展示之前出现过的文档的段落。
            search_docs, ranked_list = self.retriever.search_for_step(
                search_query, exclude_entities=set(self.seen_entities)
            )
        else:
            search_docs, ranked_list = self.retriever.search_for_step(search_query)
        self.page = ""
        for doc in search_docs:
            content = doc["contents"]
            text = "\n".join(content.split("\n")[1:])
            self.page += text
        self.lookup_keyword = self.lookup_list = self.lookup_cnt = None
        return search_docs, ranked_list

    def construct_lookup_list(self, keyword):
        """
        All sentences of the current page that contain the keyword (case-insensitive).
        当前页面里所有含关键词的句子（不区分大小写）。
        """
        if self.page is None:
            return []
        paragraphs = self.page.split("\n")
        paragraphs = [p.strip() for p in paragraphs if p.strip()]
        sentences = []
        for p in paragraphs:
            sentences += p.split(". ")
        sentences = [s.strip() + "." for s in sentences if s.strip()]
        return [p for p in sentences if keyword.lower() in p.lower()]

    def get_observation(self, action_text):
        """
        Carry out the action; returns (action_type, action_entity, docs, ranked_list, obs, done).
        执行动作；返回 (动作类型, 动作内容, 段落, 完整排序, observation, 是否结束)。
        """
        done, docs, ranked_list, obs = False, None, None, None

        action_type, action_entity = self.extract_action_type_entity(action_text)
        if action_type == "search":
            docs, ranked_list = self.retriever_search(action_entity)
            # Passages in the same format as the single-retrieval prompt: "Doc 1 (Title: ...) text\n..."
            # 段落格式与单次检索的 prompt 相同："Doc 1 (Title: ...) 正文\n..."
            obs = format_passages(docs)
        elif action_type == "lookup":
            keyword = action_entity
            if self.lookup_keyword != keyword:  # new keyword: start from its first sentence / 新关键词：从第一句开始
                self.lookup_keyword = keyword
                self.lookup_list = self.construct_lookup_list(keyword)
                self.lookup_cnt = 0
            if self.lookup_cnt >= len(self.lookup_list):
                obs = "No more results.\n"
            else:
                obs = f"(Result {self.lookup_cnt + 1} / {len(self.lookup_list)}) " + self.lookup_list[self.lookup_cnt]
                self.lookup_cnt += 1
        elif action_type == "finish":
            done = True
        elif action_type == "think":
            obs = "Nice thought."
        else:
            obs = f"Invalid action: {action_text}"

        return action_type, action_entity, docs, ranked_list, obs, done

    # ------------------------------------------------------------------
    # Main loop (official inference, lines 543-623)
    # 主循环（官方 inference，第 543-623 行）
    # ------------------------------------------------------------------

    def inference(self, question, generation_temp=0.7):
        """
        Answer one question. Returns (reasoning_path, pred_answer).
        回答一道题。返回 (推理过程, 答案)。

        reasoning_path: one dict per valid round, as in the official code:
            Search  {"think", "action_type": "search", "search_query", "docs", "ranked_list"}
            Lookup  {"think", "action_type": "lookup", "entity", "observation"}
            Finish  {"think", "prediction"}   (forced Finish: think = "")
        reasoning_path：每个有效轮次一个字典，与官方相同（见上；强制 Finish 时 think 为空字符串）。

        After the call, self.llm_outputs holds every raw LLM output of this question, self.usage the
        number of LLM calls, the longest prompt and the total output tokens, and self.forced_finish
        whether the answer came from the forced Finish.
        调用之后，self.llm_outputs 是这道题每一次 LLM 的原始输出，self.usage 是 LLM 调用次数、
        最长的 prompt 和输出 token 总数，self.forced_finish 表示答案是否来自强制 Finish。
        """
        self._start_question(question, generation_temp)
        controller_stop = False
        prompt_full = False  # Phase 2: max_prompt_tokens reached / 达到 max_prompt_tokens

        input_prompt = self.instruction + self.examples_text + f"Question: {question}\n"
        # The prompt before the last appended round, for the forced answer when the full one is too long.
        # 接上最后一轮之前的 prompt，强制作答时如果完整的 prompt 太长就用它。
        prev_input_prompt, prev_finish_num = input_prompt, 1

        reasoning_path = []
        for iter_num in range(1, self.max_iter + 1):
            # Phase 2: memory block / knowledge / reminder for this round's LLM calls ("" with all switches off).
            # The reminder is used in this round only.
            # Phase 2：这一轮 LLM 调用用的记忆块 / 知识 / 提醒（所有开关关闭时为 ""）。提醒只用于这一轮。
            prompt_end = self._prompt_end(redirect=self.redirect_pending)
            self.redirect_pending = False

            # 1. Generate "Thought N: ... Action N: ...". The system message is empty, as in the official code
            #    (with no system message at all, Qwen's chat template would insert its default one).
            #    生成 "Thought N: ... Action N: ..."。与官方一致，system 消息为空
            #    （完全不给 system 消息的话，Qwen 的对话模板会自动加上它默认的那一句）。
            messages = [
                {"role": "system", "content": ""},
                {"role": "user", "content": input_prompt + prompt_end + f"Thought {iter_num}:"},
            ]
            # Phase 2: prompt too long -> stop here and force the answer (this round is not generated).
            # Phase 2：prompt 太长 -> 在这里停下并强制作答（这一轮不再生成）。
            if self._too_long(messages, self.max_prompt_tokens):
                prompt_full = True
                break
            thought_action = self._generate(
                messages,
                [
                    f"\n\nObservation {iter_num}:",
                    f"\nObservation {iter_num}:",
                    f"Observation {iter_num}:",
                    f"Observation {iter_num}: ",
                    f"\nObservation {iter_num}: ",
                ],
                temperature=generation_temp,
            )
            # 2. Split into thought and action. If "Action N:" is missing (or appears more than once),
            #    keep the first line as the thought and ask the LLM for the action alone.
            #    切成 thought 和 action。如果没有 "Action N:"（或出现了不止一次），
            #    把第一行当作 thought，再让 LLM 单独写 action。
            try:
                thought, action = thought_action.strip().split(f"Action {iter_num}:")
            except ValueError:
                thought = thought_action.strip().split("\n")[0]
                messages = [
                    {"role": "system", "content": ""},
                    {
                        "role": "user",
                        "content": input_prompt + prompt_end + f"Thought {iter_num}: {thought}\nAction {iter_num}:",
                    },
                ]
                action = self._generate(messages, ["]\n", "]\n\n", " ]\n", " ]\n\n"], temperature=generation_temp)

            # 3. Find "Word[...]" in the action.   在 action 里找 "单词[...]"。
            thought = thought.replace("\n", " ").strip()
            action_text = self.clean_action(action).replace("\n", " ").strip()
            action_text = self.extract_action_text(action_text)

            if action_text:  # a valid action; otherwise this round is skipped / 有效动作；否则这一轮被跳过
                action_type, action_entity, docs, ranked_list, obs, done = self.get_observation(action_text)
                # Phase 2, --compress: the passages are replaced by a summary (step) or merged into the knowledge
                # (cumulative). An empty output keeps the old knowledge.
                # Phase 2，--compress：段落换成摘要（step），或合并进知识（cumulative）。输出为空时保留原来的知识。
                if action_type == "search" and self.compress != "none" and docs:
                    summary = self._compress_passages(iter_num, docs)
                    if self.compress in ("step", "step_facts"):
                        obs = summary or "No relevant information."
                    else:
                        self.knowledge = summary or self.knowledge
                        obs = COMPRESS_CUMULATIVE_OBSERVATION
                # As in the official code: this replaces the two characters "\" + "n", not real newlines.
                # 与官方一致：这里替换的是 "\" 和 "n" 两个字符，而不是真正的换行。
                obs = obs.replace("\\n", " ").strip() if obs else None

                if action_type == "search":
                    step_entry = {
                        "think": thought,
                        "action_type": action_type,
                        "search_query": action_entity,
                        "docs": docs,
                    }
                    if ranked_list is not None:
                        step_entry["ranked_list"] = ranked_list
                    reasoning_path.append(step_entry)
                    controller_stop = self._after_search(iter_num, docs, ranked_list) == "stop"  # Phase 2
                elif action_type == "lookup":
                    reasoning_path.append(
                        {"think": thought, "action_type": action_type, "entity": action_entity, "observation": obs}
                    )
                elif action_type == "finish":
                    reasoning_path.append({"think": thought, "prediction": action_entity})
                    pred_answer = action_entity

                if done or (iter_num == self.max_iter):
                    break

                # 4. Append this round to the prompt.   把这一轮接到 prompt 后面。
                prev_input_prompt, prev_finish_num = input_prompt, iter_num
                input_prompt += self.current_step_template.format(
                    iter_num=iter_num, think=thought, action_text=action_text, observation=obs
                )

                # Phase 2: the controller stops the agent. This round is already in the prompt, so the forced
                # answer below sees the last search.
                # Phase 2：控制器让智能体停下。这一轮已经接进 prompt，所以下面的强制作答能看到最后一次检索。
                if controller_stop:
                    break

        # No Finish: make the LLM write only the answer after "Finish[" (at most 32 tokens, stops at "]").
        # If no round had a valid action, action_type was never assigned and this line raises an error,
        # as in the official code (see the module docstring).
        # 没有 Finish：让 LLM 在 "Finish[" 后面只写答案（最多 32 个 token，写到 "]" 停下）。
        # 如果没有任何一轮有有效动作，action_type 从未赋值，这一行会报错，与官方一致（见文件开头的说明）。
        if prompt_full or action_type != "finish":
            # Action number: as in the official code iter_num + 1, except when the loop stopped before generating
            # round iter_num (prompt full): then that round is not in the prompt, so it is iter_num.
            # 动作编号：与官方一致为 iter_num + 1；只有在生成第 iter_num 轮之前就停下时（prompt 已满），这一轮不在
            # prompt 里，所以是 iter_num。
            finish_num = iter_num if prompt_full else iter_num + 1
            messages = [
                {"role": "system", "content": ""},
                {"role": "user", "content": input_prompt + self._prompt_end() + f"Action {finish_num}: Finish["},
            ]
            # Phase 2: if that does not fit in the context, leave out the last round.
            # Phase 2：如果放不进上下文，就去掉最后一轮。
            if self._too_long(
                messages, None if self.context_limit is None else self.context_limit - FINISH_MAX_NEW_TOKENS
            ):
                messages[1]["content"] = prev_input_prompt + self._prompt_end() + f"Action {prev_finish_num}: Finish["
                self.forced_prompt_without_last_round = True
            output_text = self._generate(
                messages, ["]", "] ", "]\n", "]\n ", "]\n\n", "]\n\n "], max_new_tokens=FINISH_MAX_NEW_TOKENS
            )
            # Drop the last character (the closing "]"), as in the official code.
            # 去掉最后一个字符（即结尾的 "]"），与官方一致。
            pred_answer = output_text[:-1]
            reasoning_path.append({"think": "", "prediction": pred_answer})
            self.forced_finish = True
            if prompt_full:
                self.finish_reason = "max_prompt"
            else:
                self.finish_reason = "controller" if controller_stop else "max_iter"
        else:
            self.finish_reason = "model"

        return reasoning_path, pred_answer

    # ------------------------------------------------------------------
    # Oracle (diagnostic, round 2): all relevant passages given at once, in the ReAct format
    # Oracle（诊断，第二轮）：用 ReAct 的格式一次性给出全部相关段落
    # ------------------------------------------------------------------

    def oracle_inference(self, question, gold_docs, generation_temp=0.7):
        """
        Same prompt as inference() (instruction, examples, question), but round 1 is written for the model and its
        Observation holds gold_docs, followed by prompts.ORACLE_REACT_REMINDER (the question again, and "answer
        with Finish"); the model then writes Thought 2 / Action 2. If Action 2 is not Finish[...]
        (Search, Lookup, invalid or missing), it is not carried out: "Action 2: Finish[" is appended after the
        model's thought and the model writes only the answer, like the forced answer of inference().
        与 inference() 的 prompt 相同（指令、示例、问题），但第 1 轮由我们替模型写好，其 Observation 是 gold_docs，
        后面接 prompts.ORACLE_REACT_REMINDER（再写一遍问题，并要求用 Finish 作答）；然后模型写 Thought 2 / Action 2。如果 Action 2 不是 Finish[...]（Search、Lookup、无效或缺失），就不执行，
        而是在模型的 thought 后面接上 "Action 2: Finish["，让模型只写答案，和 inference() 的强制作答一样。

        If the prompt does not fit in context_limit, passages are dropped from the end; if it is longer than
        max_prompt_tokens, Thought 2 is skipped and the answer is forced at once (finish_reason "max_prompt").
        如果 prompt 放不进 context_limit，就从末尾去掉段落；如果超过 max_prompt_tokens，跳过 Thought 2，直接强制作答
        （finish_reason "max_prompt"）。

        Returns (reasoning_path, pred_answer); self.oracle_info holds the passages given, those dropped for
        length and the action that was replaced (None if the model finished itself).
        返回 (推理过程, 答案)；self.oracle_info 记录给出的段落数、因长度去掉的段落数，以及被替换掉的动作
        （模型自己 Finish 时为 None）。
        """
        self._start_question(question, generation_temp)
        docs = list(gold_docs)

        def round_one(passages):
            obs = format_passages(passages).replace("\\n", " ").strip()
            return (
                self.instruction
                + self.examples_text
                + f"Question: {question}\n"
                + self.current_step_template.format(
                    iter_num=1, think=ORACLE_THOUGHT, action_text=f"Search[{question}]", observation=obs
                )
                + ORACLE_REACT_REMINDER.format(question=question)
            )

        def thought_messages(passages):
            return [{"role": "system", "content": ""}, {"role": "user", "content": round_one(passages) + "Thought 2:"}]

        # Room for the model's Thought and Action (max_new_tokens of llm.generate, official 1024).
        # 给模型的 Thought 和 Action 留出位置（llm.generate 的 max_new_tokens，官方 1024）。
        fit = None if self.context_limit is None else self.context_limit - 1024
        dropped = 0
        while docs and self._too_long(thought_messages(docs), fit):
            docs.pop()
            dropped += 1
        reasoning_path = [{"think": ORACLE_THOUGHT, "action_type": "search", "search_query": question, "docs": docs}]
        input_prompt = round_one(docs)

        thought, replaced = "", None
        if self._too_long(thought_messages(docs), self.max_prompt_tokens):
            self.finish_reason, replaced = "max_prompt", "not generated"
        else:
            output = self._generate(
                thought_messages(docs),
                ["\n\nObservation 2:", "\nObservation 2:", "Observation 2:", "Observation 2: ", "\nObservation 2: "],
                temperature=generation_temp,
            )
            parts = output.strip().split("Action 2:")
            thought = parts[0].replace("\n", " ").strip() if len(parts) == 2 else output.strip().split("\n")[0]
            action_text = (
                self.extract_action_text(self.clean_action(parts[1]).replace("\n", " ").strip())
                if len(parts) == 2
                else None
            )
            action_type, action_entity = self.extract_action_type_entity(action_text) if action_text else ("", "")
            if action_type == "finish":
                reasoning_path.append({"think": thought, "prediction": action_entity})
                self.finish_reason = "model"
                self.oracle_info = {"given": len(docs), "dropped_for_length": dropped, "replaced_action": None}
                return reasoning_path, action_entity
            replaced = action_type or "invalid"
            self.finish_reason = "forced"

        # Forced answer after the model's thought (or right after Observation 1 if no thought was generated).
        # 在模型的 thought 之后强制作答（如果没有生成 thought，就紧接在 Observation 1 之后）。
        tail = f"Thought 2: {thought}\nAction 2: Finish[" if thought else "Action 2: Finish["
        output_text = self._generate(
            [{"role": "system", "content": ""}, {"role": "user", "content": input_prompt + tail}],
            ["]", "] ", "]\n", "]\n ", "]\n\n", "]\n\n "],
            max_new_tokens=FINISH_MAX_NEW_TOKENS,
        )
        pred_answer = output_text[:-1]
        reasoning_path.append({"think": thought, "prediction": pred_answer})
        self.forced_finish = True
        self.oracle_info = {"given": len(docs), "dropped_for_length": dropped, "replaced_action": replaced}
        return reasoning_path, pred_answer


def reasoning_path_for_output(reasoning_path):
    """
    Copy of reasoning_path for the per-question results file: passage records -> passage ids ("doc_ids"),
    full ranking dropped. Same as the official _reasoning_path_doc_ids_only (run_evalution.py, lines 551-567).
    逐题结果文件用的 reasoning_path 副本：段落记录换成段落 id（"doc_ids"），去掉完整排序。
    与官方 _reasoning_path_doc_ids_only（run_evalution.py 第 551-567 行）相同。
    """
    out = []
    for step in reasoning_path:
        step_copy = dict(step)
        if step_copy.get("docs"):
            step_copy["doc_ids"] = [d["id"] for d in step_copy["docs"]]
            del step_copy["docs"]
        step_copy.pop("ranked_list", None)
        out.append(step_copy)
    return out


def interleave_rankings(step_rankings):
    """
    Merge the rankings of all Search steps of one question into one ranking, as the official
    _interleave_rank_lists_with_dedup (run_evalution.py, lines 570-598): first the rank-1 passage of every
    step, then the rank-2 passage of every step, ...; a passage already taken is skipped.
    把一道题所有 Search 步骤的排序合并成一个排序，与官方 _interleave_rank_lists_with_dedup
    （run_evalution.py 第 570-598 行）相同：先取每一步的第 1 名，再取每一步的第 2 名……；已经取过的段落跳过。

    step_rankings: one [(passage_id, score), ...] per Search step, in step order.
    Returns [(passage_id, score, step_number, rank_in_step), ...] (both numbers start at 1).
    返回 [(段落 id, 分数, 第几步, 在该步的名次), ...]（两个编号都从 1 开始）。
    """
    seen = set()
    out = []
    max_len = max((len(s) for s in step_rankings), default=0)
    for r in range(max_len):
        for step_num, ranking in enumerate(step_rankings, start=1):
            if r >= len(ranking):
                continue
            pid, score = ranking[r]
            if pid in seen:
                continue
            seen.add(pid)
            out.append((pid, score, step_num, r + 1))
    return out
