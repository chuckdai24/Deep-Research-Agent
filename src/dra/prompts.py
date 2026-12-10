"""
Prompt templates and the passage format.
prompt 模板与检索段落的拼接格式。

Copied unchanged from the official repository (external/total-recall-qa/), so that the reproduction uses
exactly the prompts of the paper. Shared by all methods (single retrieval, ReAct, our own method).
To try a different prompt in Phase 2, add a new template here instead of editing these ones.
从官方仓库原样照搬，保证复现时用的 prompt 和论文完全一致。供各个方法（单次检索、ReAct、我们自己的方法）共用。
Phase 2 想尝试别的 prompt 时，在这里新增模板，不要改这几个官方版本。
"""

# Official system prompt for single retrieval: the rules given to the model.
# Source: c5_task_evaluation/prompts/prompt_templetes.py, line 44 (identical).
# 官方单次检索的 system prompt，即交给模型的规则。出处：prompt_templetes.py 第 44 行（逐字一致）。
SYSTEM_PROMPT_SINGLE_RETRIEVAL = (
    "You are tasked to answer the given question. To do this, first you MUST conduct "
    "reasoning inside <think> and </think>. Then you MUST provide the answer inside "
    "<answer> and </answer>. The retrieved information is inserted into <information> "
    "</information>. Provide only SHORT form answers, NOT complete sentence, without "
    "any additional text or explanation."
)

# User message: {documents} and {question} are placeholders, filled in by str.format().
# Source: c5_task_evaluation/methods/retrieval_augmented_models.py, line 114 (official name: {user_query}).
# 用户消息模板：{documents}、{question} 是占位符，由 str.format() 填入。
# 出处：retrieval_augmented_models.py 第 114 行（官方的占位符名叫 {user_query}）。
USER_PROMPT_TEMPLATE = "<information>{documents}</information>\n\nQuestion: {question}"


def format_passages(passages):
    """
    Join retrieved passages into one text, one per line:
        Doc 1 (Title: xxx) text
        Doc 2 (Title: yyy) text
    把检索到的段落拼成一段文字，每段一行（格式见上）。

    passages: list of passage records as returned by the retriever / data.load_passages,
    e.g. {"id": "15641-0001", "contents": "Joseph Stalin\\nJoseph Vissarionovich Stalin ..."}.
    passages：检索器 / data.load_passages 返回的段落记录列表（字典）。

    Same logic as the official passages2string (utils/general_utils.py, lines 20-31):
    if a record has a separate "title" field it is used; otherwise (our corpus) the first line of
    "contents" is the title and the remaining lines are the text.
    与官方 passages2string（utils/general_utils.py 第 20-31 行）逻辑相同：
    记录里有单独的 "title" 字段就用它；否则（我们的语料就是这种）"contents" 的第一行是标题，其余是正文。
    """
    format_reference = ""
    for idx, doc_item in enumerate(passages):
        if "title" in doc_item:
            text = doc_item["contents"]
            title = doc_item["title"]
        else:
            content = doc_item["contents"]
            title = content.split("\n")[0]
            text = "\n".join(content.split("\n")[1:])
        format_reference += f"Doc {idx + 1} (Title: {title}) {text}\n"
    return format_reference


# Official ReAct instruction, followed in the prompt by the 6 examples (methods/react.py) and the question.
# Source: c5_task_evaluation/prompts/prompt_templetes.py, lines 89-94 (identical, including the final \n).
# 官方 ReAct 指令，prompt 里后面接 6 个示例（methods/react.py）和问题。
# 出处：prompt_templetes.py 第 89-94 行（逐字一致，包括结尾的 \n）。
REACT_INSTRUCTION = """Solve a question answering task with interleaving Thought, Action, Observation steps.
Thought can reason about the current situation, and Action can be three types:
(1) Search[entity], which searches the exact entity on Wikipedia and returns the first paragraph if it exists. If not, it will return some similar entities to search.
(2) Lookup[keyword], which returns the next sentence containing keyword in the current passage.
(3) Finish[answer], which returns the answer and finishes the task.
Here are some examples.\n"""


# ---------------------------------------------------------------------------
# Phase 2 additions to the ReAct prompt (our method; the official prompt has none of these).
# The wording was decided by the group; with all switches off the prompt is exactly the official one.
# Phase 2 对 ReAct prompt 的补充（我们的方法；官方 prompt 里没有）。措辞由小组决定；所有开关关闭时 prompt 与官方完全相同。
# ---------------------------------------------------------------------------

# --memory (--memory_format v1, phase2-v1): one sentence added to the instruction, after the three actions.
# --memory（--memory_format v1，phase2-v1）：在指令里三种动作之后加的一句。
REACT_MEMORY_LINE = "Memory lists the documents that have already been shown.\n"

# --memory --memory_format v2 (round 2): the sentence in the instruction, and the hint at the end of the block.
# --memory --memory_format v2（第二轮）：指令里的那一句，以及记忆块末尾的提示句。
REACT_MEMORY_LINE_V2 = "Memory repeats the question and lists the documents already found.\n"
REACT_MEMORY_HINT_V2 = "Search for other relevant documents that are not listed above yet.\n"

# --controller redirect: added once, at the end of the prompt, after k searches in a row without a new document.
# Round 2 wording ("documents"; phase2-v1 said "entities" and always "Your last {k} searches").
# --controller redirect：连续 k 次检索都没有新文档后，在 prompt 末尾加一次。
# 第二轮的措辞（"documents"；phase2-v1 用的是 "entities"，而且总是 "Your last {k} searches"）。
REACT_REDIRECT_BODY = """Do not repeat or paraphrase earlier queries.
Before answering, try ONE different search that could reveal documents not yet seen, for example:
- search a different part of the question's condition,
- use a synonym, a related category, or a list-style query (e.g. "list of ..."),
- narrow down to a sub-group (a time period, a region, a type).
"""

# --compress step: one extra LLM call after every Search; its output replaces the passages in the Observation.
# --compress step：每次 Search 之后多调用一次 LLM；它的输出代替 Observation 里的段落。
COMPRESS_STEP_TEMPLATE = """Question: {question}
Passages:
{passages}Summarize the information in these passages that is relevant to the question in a few sentences.
Mention the document titles. Keep all names, numbers, dates and units exactly as written.
If nothing is relevant, write "No relevant information."
"""

# --compress step_facts: like step, but the call lists facts instead of judging relevance. The step template made
# the model decide whether the passages answer the whole (aggregation) question: on dev it wrote "No relevant
# information" in 13 of the 23 calls that had a relevant passage, often followed by the very facts it had found.
# --compress step_facts：和 step 一样，但这次调用列出事实，而不是判断是否相关。step 模板让模型判断段落能否回答
# 整道（聚合）题：dev 上 23 次含相关段落的调用里有 13 次写了 "No relevant information"，后面常常就是它找到的事实。
COMPRESS_STEP_FACTS_TEMPLATE = """Question: {question}
Passages:
{passages}List every fact in these passages about the entities, titles or conditions in the question (names, titles,
numbers, dates, places), one fact per line, starting each line with the document title in brackets.
Include a fact even if it answers only part of the question. Keep all names, numbers, dates and units exactly
as written. Do not answer the question and do not judge whether the information is enough.
If no passage mentions anything from the question, write "No relevant information."
"""

# --compress cumulative: one extra LLM call after every Search; its output is the new knowledge, put at the end of
# the prompt ("Knowledge so far:"); the Observation is only COMPRESS_CUMULATIVE_OBSERVATION.
# --compress cumulative：每次 Search 之后多调用一次 LLM；它的输出就是新的知识，放在 prompt 末尾
# （"Knowledge so far:"）；Observation 只写 COMPRESS_CUMULATIVE_OBSERVATION。
COMPRESS_CUMULATIVE_TEMPLATE = """Question: {question}
Known information: {knowledge}
New passages:
{passages}Update the known information with the new passages. Keep everything in the known information,
add what is relevant to the question from the new passages, and remove nothing unless it is contradicted.
Mention the document titles. Keep all names, numbers, dates and units exactly as written.
"""
COMPRESS_CUMULATIVE_OBSERVATION = "Knowledge updated."

# --compress cumulative_facts: like cumulative, but the knowledge is a fact list and must not contain conclusions.
# With the cumulative template the model often wrote an answer into the knowledge (e.g. "the earliest year is
# 2013" after one Search) and answered right away (289 of 400 dev questions after one Search); 127 of its 571
# outputs also hit the 512-token limit (round 3 runs it with 1024).
# --compress cumulative_facts：和 cumulative 一样，但知识是事实列表，不许写结论。用 cumulative 模板时，模型常把答案
# 写进知识里（例如搜一次后写"最早是 2013 年"），然后马上作答（dev 上 400 题里 289 题只搜了一次）；571 次输出里
# 还有 127 次到了 512 token 上限（第三轮用 1024）。
COMPRESS_CUMULATIVE_FACTS_TEMPLATE = """Question: {question}
Known facts:
{knowledge}
New passages:
{passages}Update the known facts with the new passages. Keep every known fact. Add every fact in the new passages
about the entities, titles or conditions in the question (names, titles, numbers, dates, places), one fact per
line, starting each line with the document title in brackets. Include a fact even if it answers only part of the
question. Keep all names, numbers, dates and units exactly as written. Do not answer the question, do not count
or conclude, and do not judge whether the information is enough. Output only the list of facts.
"""

# Oracle (diagnostic): the first round, written for the model; Observation 1 holds all relevant passages.
# Oracle（诊断）：替模型写好的第一轮；Observation 1 里是全部相关段落。
ORACLE_THOUGHT = "I need to find the documents relevant to the question."
# Oracle in ReAct format (05 --method oracle_react): added after Observation 1, before "Thought 2:". It repeats the
# question (in smoke tests the model answered one of the six examples instead) and asks for Finish (the model chose
# Lookup or Search instead).
# ReAct 格式的 Oracle（05 --method oracle_react）：加在 Observation 1 之后、"Thought 2:" 之前。再写一遍问题（smoke
# 测试中模型回答了六个示例中的一个问题），并要求用 Finish 作答（模型改用了 Lookup 或 Search）。
ORACLE_REACT_REMINDER = (
    "All documents relevant to the question are given in Observation 1 above; no more searching is needed.\n"
    "Question: {question}\n"
    "Using only these documents, write your reasoning in Thought 2, then give the final answer as "
    "Action 2: Finish[answer].\n"
)


def react_instruction(memory=False, memory_format="v1"):
    """
    The ReAct instruction; with memory=True the memory sentence of memory_format is inserted before
    "Here are some examples."
    ReAct 指令；memory=True 时在 "Here are some examples." 之前插入 memory_format 对应的记忆那一句。
    """
    if not memory:
        return REACT_INSTRUCTION
    line = REACT_MEMORY_LINE_V2 if memory_format == "v2" else REACT_MEMORY_LINE
    anchor = "Here are some examples.\n"
    assert REACT_INSTRUCTION.endswith(anchor)
    return REACT_INSTRUCTION[: -len(anchor)] + line + anchor


def redirect_text(k):
    """
    The controller's reminder after k searches in a row without a new document.
    控制器在连续 k 次检索都没有新文档之后的提醒。
    """
    first = (
        "Your last search returned no new documents.\n"
        if k == 1
        else f"Your last {k} searches returned no new documents.\n"
    )
    return first + REACT_REDIRECT_BODY


def passage_title(doc):
    """
    Title of a passage record, the same way format_passages finds it ("title" field, else first line of contents).
    段落记录的标题，取法与 format_passages 相同（有 "title" 字段就用它，否则取 contents 的第一行）。
    """
    return doc["title"] if "title" in doc else doc["contents"].split("\n")[0]


def format_memory(memory):
    """
    The memory block put at the end of the prompt.
    放在 prompt 末尾的记忆块。

    memory: {entity id: {"title": str, "passage_ids": [str, ...]}}, in the order the entities were first shown.
            {实体 id: {"title": 标题, "passage_ids": [段落 id, ...]}}，按实体第一次展示的顺序。
    Returns e.g. / 例如返回：
        Memory:
        - Coatesia: 64500018-0003
        - Rheban, Tasmania: 64500020-0001, 64500020-0002
    An empty memory gives "" (no block before the first search).   记忆为空时返回 ""（第一次检索前没有记忆块）。
    """
    if not memory:
        return ""
    lines = ["Memory:"]
    for entry in memory.values():
        lines.append(f"- {entry['title']}: {', '.join(entry['passage_ids'])}")
    return "\n".join(lines) + "\n"


def format_memory_v2(question, memory):
    """
    The round-2 memory block (--memory_format v2): the question again, the titles of the documents shown so far
    (no passage ids, separated by "; " because titles may contain commas) and a hint.
    第二轮的记忆块（--memory_format v2）：再写一遍问题、到目前为止展示过的文档标题（不写段落 id；用 "; " 分隔，
    因为标题里可能有逗号），以及一句提示。

    memory: as in format_memory.   与 format_memory 相同。
    Returns e.g. / 例如返回：
        Memory:
        Question: How many ...?
        Documents found: Coatesia; Rheban, Tasmania
        Search for other relevant documents that are not listed above yet.
    An empty memory gives "" (no block before the first search).   记忆为空时返回 ""（第一次检索前没有记忆块）。
    """
    if not memory:
        return ""
    titles = "; ".join(entry["title"] for entry in memory.values())
    return f"Memory:\nQuestion: {question}\nDocuments found: {titles}\n" + REACT_MEMORY_HINT_V2


def format_knowledge(knowledge):
    """
    The knowledge block of --compress cumulative, at the end of the prompt; "" before the first Search.
    --compress cumulative 的知识块，放在 prompt 末尾；第一次 Search 之前为 ""。
    """
    return f"Knowledge so far:\n{knowledge}\n" if knowledge else ""
