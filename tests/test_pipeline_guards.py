"""Test guard chitchat/OOV (không cần dữ liệu thật) cho pipeline QA."""

from __future__ import annotations

from src.core.pipeline import is_smalltalk
from src.retrieval.bm25 import BM25Index


def test_smalltalk_detects_greetings_and_small_talk() -> None:
    for text in (
        "Xin chào",
        "Chào bạn!",
        "chào",
        "Cảm ơn nhiều",
        "cám ơn bạn nhé",
        "Tạm biệt nhé",
        "Bạn là ai?",
        "Bạn khỏe không?",
        "hello",
        "Hi",
        "Kể cho tôi một câu chuyện cười",
    ):
        assert is_smalltalk(text), text


def test_smalltalk_does_not_match_legal_questions() -> None:
    for text in (
        "Điều 98 quy định mức lương làm thêm giờ thế nào?",
        "Người lao động được nghỉ hằng năm bao nhiêu ngày?",
        "Chào bán dịch vụ là gì?",
        "Xin chào, Điều 98 quy định gì?",
        "Người lao động có quyền đơn phương chấm dứt hợp đồng không?",
    ):
        assert not is_smalltalk(text), text


def test_oov_ratio_counts_out_of_vocabulary_terms() -> None:
    index = BM25Index().fit(["chào bán dịch vụ", "nghỉ hằng năm"])
    assert index.oov_ratio("chào bán") == 0.0
    assert index.oov_ratio("xin chào") == 0.5
    assert index.oov_ratio("xyz abc") == 1.0
    assert index.oov_ratio("") == 1.0


def test_oov_ratio_ignores_repeated_terms() -> None:
    index = BM25Index().fit(["điều 98 làm thêm giờ"])
    assert index.oov_ratio("điều điều 98") == 0.0
    assert index.oov_ratio("điều xyz xyz") == 0.5
