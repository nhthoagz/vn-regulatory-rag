"""Kiểm tra bộ đề đã sinh (SPEC §11): cấu trúc, split không rò rỉ, tách test riêng."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.common.paths import EVAL_DIR, GOLDEN_DIR, PROCESSED_DIR


def _load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _qa() -> list[dict]:
    return _load(EVAL_DIR / "qa_eval.jsonl")


def _calc() -> list[dict]:
    return _load(EVAL_DIR / "calc_eval.jsonl")


def _article_key(gold_node_ids: list[str]) -> str | None:
    """Khóa thực thể (doc + Điều) của một câu, dùng để chống rò rỉ dev/test."""
    if not gold_node_ids:
        return None
    doc, code = gold_node_ids[0].split(":", 1)
    article = code.lstrip("D").split(".")[0]
    return f"{doc}:D{article}"


def _nl() -> list[dict]:
    path = EVAL_DIR / "nl_questions.jsonl"
    return _load(path) if path.exists() else []


def test_qa_items_unique_qid_question() -> None:
    qa = _qa()
    expected = 200 + len(_nl())
    assert len(qa) == expected
    assert len({item["qid"] for item in qa}) == expected
    assert len({item["question"] for item in qa}) == expected
    assert {item["split"] for item in qa} == {"dev", "test"}


def test_nl_questions_included_with_author() -> None:
    """Mọi câu NL đã soạn phải nằm trong bộ đề và giữ dấu vết author (SPEC §11, PLAN §7)."""
    nl = _nl()
    if not nl:
        pytest.skip("không có eval/nl_questions.jsonl")
    by_question = {item["question"]: item for item in _qa()}
    for record in nl:
        item = by_question.get(record["question"])
        assert item is not None, f"câu NL thiếu trong qa_eval: {record['question']}"
        assert item["type"] == "nl_qa"
        assert item["gold_node_ids"] == record["gold_node_ids"]
        assert item["author"] == record.get("author", "llm")


def test_calc_30_items_unique_qid() -> None:
    calc = _calc()
    assert len(calc) == 30
    assert len({case["qid"] for case in calc}) == 30


def test_split_balanced_50_50() -> None:
    """SPEC §11: dev/test 50/50 theo điều khoản; kiểm cả số item lẫn không lệch quá xa."""
    qa = _qa()
    dev = sum(1 for item in qa if item["split"] == "dev")
    test = len(qa) - dev
    assert abs(dev - test) <= 8, f"lệch split QA quá lớn: dev={dev}, test={test}"
    assert 0.45 <= dev / len(qa) <= 0.55, f"tỷ lệ dev {dev / len(qa):.2%} ngoài [45%, 55%]"

    calc = _calc()
    cdev = sum(1 for case in calc if case["split"] == "dev")
    ctest = len(calc) - cdev
    assert abs(cdev - ctest) <= 2, f"lệch split calc quá lớn: dev={cdev}, test={ctest}"


def test_no_article_in_both_splits() -> None:
    """Điều khoản không được xuất hiện ở cả dev lẫn test (chống rò rỉ)."""
    seen: dict[str, str] = {}
    for item in _qa():
        key = _article_key(item["gold_node_ids"])
        if key is None:
            continue
        previous = seen.get(key)
        if previous is None:
            seen[key] = item["split"]
        else:
            assert previous == item["split"], (
                f"điều khoản {key} nằm ở cả dev lẫn test ({previous} và {item['split']})"
            )


def test_heldout_test_files_match_split() -> None:
    """File eval/golden/*_test.jsonl phải khớp đúng tập split=test của bộ đề gốc."""
    qa_test = _load(GOLDEN_DIR / "qa_test.jsonl")
    calc_test = _load(GOLDEN_DIR / "calc_test.jsonl")
    assert qa_test, "qa_test.jsonl rỗng"
    assert calc_test, "calc_test.jsonl rỗng"
    assert [item for item in _qa() if item["split"] == "test"] == qa_test
    assert [case for case in _calc() if case["split"] == "test"] == calc_test


@pytest.mark.realdata
def test_all_gold_node_ids_exist_in_nodes() -> None:
    node_ids = {
        json.loads(line)["node_id"]
        for line in (PROCESSED_DIR / "nodes.jsonl").read_text(encoding="utf-8").splitlines()
        if line
    }
    missing: list[str] = []
    for item in _qa():
        for gold in item["gold_node_ids"]:
            if gold not in node_ids:
                missing.append(f"{item['qid']}:{gold}")
    assert not missing, f"gold không tồn tại trong nodes.jsonl: {missing[:5]}"
