"""Test trả lời đầy đủ toàn Điều cho câu hỏi "Điều N quy định gì?". """

from __future__ import annotations

import pytest

from src.common.paths import DATA_DIR
from src.core.guard import numbers_in
from src.core.pipeline import Pipeline, first_quote

DEFAULT_DOC = "18-VBHN-VPQH-2026"
FALLBACK_DOC = "45-2019-QH14"


class _Stub:
    """Gọi `_wants_full_article` không cần dữ liệu thật."""

    _wants_full_article = Pipeline._wants_full_article


def _leaf_ids(chunks: list[dict], doc_id: str, article: str) -> list[str]:
    return sorted(
        chunk["node_id"]
        for chunk in chunks
        if chunk["doc_id"] == doc_id and chunk["article"] == article
    )


@pytest.fixture(scope="module")
def pipeline() -> Pipeline:
    chunks_path = DATA_DIR / "processed" / "chunks_leaf.jsonl"
    nodes_path = DATA_DIR / "processed" / "nodes.jsonl"
    fallback_path = DATA_DIR / "index" / "fallback_map.json"
    if not (chunks_path.is_file() and nodes_path.is_file() and fallback_path.is_file()):
        pytest.skip("thiếu data/processed hoặc data/index/fallback_map.json")
    return Pipeline(
        chunks_path=chunks_path,
        nodes_path=nodes_path,
        fallback_path=fallback_path,
    )


def test_first_quote_does_not_cut_numbers_in_half() -> None:
    text = f"{'x' * 415} 02 tháng."
    quote = first_quote(text)
    assert quote == f"{'x' * 415} 02"
    assert numbers_in(quote) <= numbers_in(text)


def test_wants_full_article_detects_article_questions_without_clause_point() -> None:
    for text in (
        "Điều 55 quy định gì?",
        "nội dung điều 55 là gì?",
        "Điều 55 quy định những nội dung gì?",
        "Cho tôi biết nội dung Điều 55 Bộ luật Lao động.",
        "Điều 55 của bộ luật nói về vấn đề nào?",
        "Tóm tắt Điều 55 giúp tôi.",
        "Căn cứ pháp lý tại Điều 55 là gì?",
    ):
        assert _Stub()._wants_full_article(text), text


def test_wants_full_article_skips_clause_point_and_non_article_questions() -> None:
    for text in (
        "Khoản 2 Điều 55 quy định gì?",
        "Điểm a Khoản 2 Điều 55 quy định gì?",
        "Người lao động được nghỉ hằng năm bao nhiêu ngày?",
    ):
        assert not _Stub()._wants_full_article(text), text


@pytest.mark.realdata
def test_full_article_question_returns_all_leaf_nodes(pipeline: Pipeline) -> None:
    expected = _leaf_ids(pipeline.chunks, DEFAULT_DOC, "55")
    assert len(expected) > 1
    answer = pipeline.ask("Điều 55 quy định gì?")
    assert not answer.refused
    assert answer.node_ids == expected


@pytest.mark.realdata
def test_full_article_answer_contains_each_part_text(pipeline: Pipeline) -> None:
    answer = pipeline.ask("nội dung điều 55 là gì?")
    by_id = {chunk["node_id"]: chunk for chunk in pipeline.chunks}
    for node_id in answer.node_ids:
        assert first_quote(by_id[node_id]["text"]) in answer.answer, node_id


@pytest.mark.realdata
def test_full_article_has_no_guard_violations_and_unique_citations(
    pipeline: Pipeline,
) -> None:
    answer = pipeline.ask("Điều 55 quy định gì?")
    assert answer.violations == []
    assert len(answer.citations) == len(set(answer.citations))


@pytest.mark.realdata
def test_clause_specific_question_stays_within_clause(pipeline: Pipeline) -> None:
    k2 = {node_id for node_id in _leaf_ids(pipeline.chunks, DEFAULT_DOC, "55") if ".K2." in node_id}
    answer = pipeline.ask("Khoản 2 Điều 55 quy định gì?")
    assert set(answer.node_ids) == k2


@pytest.mark.realdata
def test_point_specific_question_ranks_the_point_first(pipeline: Pipeline) -> None:
    answer = pipeline.ask("Điểm a Khoản 2 Điều 55 quy định gì?")
    assert answer.node_ids[0] == f"{DEFAULT_DOC}:D55.K2.a"
    assert all(".K2." in node_id for node_id in answer.node_ids)


@pytest.mark.realdata
def test_single_leaf_article_keeps_old_behavior(pipeline: Pipeline) -> None:
    expected = _leaf_ids(pipeline.chunks, DEFAULT_DOC, "1")
    assert len(expected) == 1
    answer = pipeline.ask("Điều 1 quy định gì?")
    assert answer.node_ids == expected
    assert "Xem thêm" not in answer.answer
    assert answer.violations == []


@pytest.mark.realdata
def test_fallback_article_returns_all_parts_with_warning(pipeline: Pipeline) -> None:
    expected = _leaf_ids(pipeline.chunks, FALLBACK_DOC, "76")
    assert len(expected) > 1
    answer = pipeline.ask("Điều 76 quy định gì?")
    assert answer.node_ids == expected
    assert answer.warnings and "thiếu Điều 76" in answer.warnings[0]
    assert answer.violations == []
