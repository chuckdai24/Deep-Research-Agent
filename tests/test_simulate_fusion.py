"""Tests of scripts/analysis/simulate_fusion.py (no Java, index or GPU needed).   不需要 Java、索引或 GPU。"""

import sys

import pytest

from dra import config

sys.path.insert(0, str(config.REPO_ROOT / "scripts" / "analysis"))
simulate_fusion = pytest.importorskip("simulate_fusion")


def test_rrf_scores_and_order():
    # a: 1/61 + 1/62, b: 1/62 + 1/61 (tie, broken by id), c: 1/63, d: 1/63 (tie)
    fused = simulate_fusion.rrf([["a", "b", "c"], ["b", "a", "d"]], rrf_k=60, depth=1000)
    assert fused == ["a", "b", "c", "d"]


def test_rrf_item_in_both_lists_beats_top_of_one():
    # x is 5th in both: 2/65 > 1/61, so it outranks the two first places
    first = ["p1", "q", "r", "s", "x"]
    second = ["p2", "t", "u", "v", "x"]
    assert simulate_fusion.rrf([first, second], rrf_k=60, depth=1000)[0] == "x"


def test_rrf_depth_cuts_each_list():
    assert simulate_fusion.rrf([["a", "b"], ["c", "d"]], rrf_k=60, depth=1) == ["a", "c"]


def test_rrf_with_empty_ranking_keeps_the_other_order():
    assert simulate_fusion.rrf([["c", "a", "b"], []], rrf_k=60, depth=1000) == ["c", "a", "b"]


def test_topics_round_trip(tmp_path):
    steps = [
        ("q1", 1, "Search  with\ttab\nand newline", ["x"]),
        ("q1", 2, "   ", ["y"]),
        ("q-2", 1, "second", ["z"]),
    ]
    path = tmp_path / "topics.tsv"
    assert simulate_fusion.write_topics(steps, path) == 1
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines == ["q1@@1\tSearch with tab and newline", "q-2@@1\tsecond"]

    run = tmp_path / "bm25.trec"
    run.write_text("q1@@1 Q0 p2 2 1.0 Anserini\nq1@@1 Q0 p1 1 2.0 Anserini\nq-2@@1 Q0 p3 1 1.0 Anserini\n")
    assert simulate_fusion.read_bm25(run) == {("q1", "1"): ["p1", "p2"], ("q-2", "1"): ["p3"]}


def test_overlap_table_counts():
    # gold of q1: e1-0001 (Contriever), e1-0002 (BM25), e2-0001 (both), e3-0001 (neither)
    qrels = {"q1": {"e1-0001", "e1-0002", "e2-0001", "e3-0001"}}
    steps = [("q1", 1, "query", ["e1-0001", "e2-0001", "x-1"])]
    bm25 = {("q1", 1): ["e1-0002", "e2-0001"]}
    table = simulate_fusion.overlap_table(steps, qrels, ["q1"], lambda q, s: bm25[(q, s)], k=3)
    rows = {line.split(" | ")[0].strip("| "): line for line in table.splitlines()}
    # passage e2-0001 is found by both; entities e1 and e2 are found by both (e1 through different passages)
    assert rows["both"].endswith("| 1 (25.0%) | 2 (66.7%) |")
    assert rows["contriever only"].endswith("| 1 (25.0%) | 0 (0.0%) |")
    assert rows["bm25 only"].endswith("| 1 (25.0%) | 0 (0.0%) |")
    assert rows["neither"].endswith("| 1 (25.0%) | 1 (33.3%) |")
