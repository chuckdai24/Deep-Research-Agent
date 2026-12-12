"""
Tests for scripts/analysis/compare_runs.py on small made-up records (no cluster files needed).
用小的假记录测试 scripts/analysis/compare_runs.py（不需要集群上的文件）。
"""

import importlib.util

from dra import config


def load_module():
    spec = importlib.util.spec_from_file_location(
        "compare_runs", config.REPO_ROOT / "scripts" / "analysis" / "compare_runs.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def record(qid, em, searches, prediction="1"):
    path = [{"think": "t", "action_type": "search", "search_query": q, "doc_ids": ids} for q, ids in searches]
    path.append({"think": "", "prediction": prediction})
    return {
        "query_id": qid,
        "question": f"question {qid}?",
        "gold": 1,
        "prediction": prediction,
        "exact_match": em,
        "soft_matches": {str(float(t)): em for t in config.SOFT_MATCH_TOLERANCES},
        "reasoning_path": path,
        "forced_finish": False,
        "llm_calls": len(searches) + 1,
        "entity_recall": 0.5 if em else 0.0,
        "seconds": 1.0,
    }


def test_question_stats_counts_repeats_and_new_entities():
    m = load_module()
    r = record(
        "q",
        True,
        [
            ("Paris", ["1-0001", "1-0002", "2-0001"]),
            ("paris ", ["1-0001", "3-0001", "1-0003"]),  # same query; 1 repeated passage; 1 new entity (3)
            ("Lyon", ["1-0004", "2-0002", "3-0002"]),  # no new entity
        ],
    )
    s = m.question_stats(r)
    assert s["num_searches"] == 3
    assert [st["repeated_passages"] for st in s["steps"]] == [0, 1, 0]
    assert [st["new_entities"] for st in s["steps"]] == [2, 1, 0]
    assert [st["repeated_query"] for st in s["steps"]] == [False, True, False]
    assert s["distinct_passages"] == 8 and s["distinct_entities"] == 3


def test_mcnemar_exact():
    m = load_module()
    assert m.mcnemar_exact(0, 0) == 1.0
    assert m.mcnemar_exact(5, 5) == 1.0
    assert m.mcnemar_exact(1, 0) == 1.0
    assert m.mcnemar_exact(10, 0) == 2 / 1024
    # 2 * (C(13,0) + C(13,1) + C(13,2) + C(13,3)) / 2^13 = 2 * 378 / 8192
    assert abs(m.mcnemar_exact(3, 10) - 756 / 8192) < 1e-12
    assert m.mcnemar_exact(3, 10) == m.mcnemar_exact(10, 3)
    # Large counts do not overflow.   大数不会溢出。
    assert 0.0 < m.mcnemar_exact(400, 500) < 0.01


def test_compare_counts_outcomes_and_writes_rows():
    m = load_module()
    a = {
        "q1": record("q1", True, [("x", ["1-1"])]),
        "q2": record("q2", False, [("x", ["1-1"]), ("x", ["1-1"])]),
        "q3": record("q3", False, []),
    }
    b = {
        "q1": record("q1", False, [("x", ["1-1"])], prediction="2"),
        "q2": record("q2", True, [("x", ["1-1"])]),
        "q4": record("q4", True, []),
    }
    report, rows = m.compare("base", "mem", a, b, config.SOFT_MATCH_TOLERANCES, examples=5)
    assert "Questions in both files: 2; only in base: 1; only in mem: 1." in report
    assert "| EM | 0 | 1 | 1 | 0 | 1.0000 |" in report  # both / only base / only mem / neither / McNemar p
    assert "fewer searches than base: 1, the same: 1, more: 0" in report
    assert "EM correct only in base (1 questions)" in report
    assert [r["query_id"] for r in rows] == ["q1", "q2"]
    assert rows[1]["base_searches"] == 2 and rows[1]["mem_searches"] == 1
