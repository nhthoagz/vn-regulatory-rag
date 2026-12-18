"""Test hybrid mode trong pipeline."""
from __future__ import annotations

import pytest

from src.common.paths import DATA_DIR
from src.core.pipeline import Pipeline

np = pytest.importorskip("numpy")


@pytest.mark.model
def test_pipeline_hybrid_mode_uses_dense_when_set() -> None:
    """Pipeline với mode=linear phải dùng hybrid retriever, không phải BM25 thuần."""
    chunks_path = DATA_DIR / "processed" / "chunks.jsonl"
    nodes_path = DATA_DIR / "processed" / "nodes.jsonl"
    fallback_path = DATA_DIR / "processed" / "fallback_map.json"
    
    if not chunks_path.exists():
        pytest.skip("chunks.jsonl không tồn tại (realdata không sẵn)")
    
    # Pipeline với mode=bm25: hybrid là None.
    p_bm25 = Pipeline(
        chunks_path=chunks_path,
        nodes_path=nodes_path,
        fallback_path=fallback_path,
        mode="bm25",
    )
    assert p_bm25.hybrid is None
    
    # Pipeline với mode=linear: hybrid được tạo (nếu numpy sẵn).
    p_linear = Pipeline(
        chunks_path=chunks_path,
        nodes_path=nodes_path,
        fallback_path=fallback_path,
        mode="linear",
        dense_model="bge-m3",
    )
    assert p_linear.hybrid is not None
    assert p_linear.hybrid.mode == "linear"
    
    # Truy vấn: mode=linear phải cho thứ hạng khác mode=bm25 (phụ thuộc dữ liệu).
    # Ít nhất là _search_retrieve() không throw exception.
    bm25_hits = p_bm25._search_retrieve("Điều 98", top_k=5)
    linear_hits = p_linear._search_retrieve("Điều 98", top_k=5)
    
    assert len(bm25_hits) > 0
    assert len(linear_hits) > 0
    # Không thể assert rank khác do phụ thuộc vào dữ liệu, nhưng verify không lỗi.
