"""Sinh bộ đề đánh giá tất định từ artifact đã build (SPEC §11).

Không dùng LLM: câu hỏi sinh theo mẫu từ node/chunk thật, nên chạy lại cho ra cùng bộ đề
(`generator: template_v1`). Người dùng kiểm duyệt tay trước khi đóng băng ở CP3.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

from src.common.paths import EVAL_DIR, GOLDEN_DIR, PROCESSED_DIR, REPO_ROOT

DEFAULT_DOC = "18-VBHN-VPQH-2026"
FALLBACK_DOC = "45-2019-QH14"
TOTAL_QA = 200
OOS_QUESTIONS = (
    "Thuế thu nhập doanh nghiệp của công ty có vốn Hàn Quốc là bao nhiêu?",
    "Thủ tục ly hôn đơn phương cần những giấy tờ gì?",
    "Mức phạt vi phạm giao thông khi vượt đèn đỏ là bao nhiêu?",
    "Điều kiện thành lập công ty cổ phần theo Luật Doanh nghiệp là gì?",
    "Thời hạn nộp thuế giá trị gia tăng của hộ kinh doanh là khi nào?",
    "Quy định về bảo hiểm y tế tự nguyện cho người nước ngoài?",
    "Độ tuổi nghỉ hưu của công chức theo Luật Cán bộ, công chức?",
    "Mức lương tối thiểu vùng của Lào năm 2026 là bao nhiêu?",
    "Hợp đồng mua bán nhà ở cần công chứng không?",
    "Thủ tục cấp giấy phép xây dựng nhà ở riêng lẻ?",
    "Chế tài khi chậm thanh toán theo Luật Thương mại?",
    "Điều kiện hưởng trợ cấp thất nghiệp theo Luật Việc làm 2013?",
    "Quy định về quyền tác giả đối với phần mềm?",
    "Thuế tiêu thụ đặc biệt với rượu nhập khẩu là bao nhiêu phần trăm?",
    "Thời gian thử việc theo luật của Nhật Bản là bao lâu?",
    "Chính sách visa lao động của Đức cho kỹ sư phần mềm?",
    "Mức đóng bảo hiểm xã hội bắt buộc theo luật Lào?",
    "Quy định về chuyển nhượng cổ phần của công ty đại chúng?",
    "Tiêu chuẩn chức danh nghề nghiệp viên chức ngành y tế?",
    "Hạn mức tín dụng của ngân hàng thương mại với một khách hàng?",
)


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def assign_splits(items: list[dict]) -> None:
    """Chia dev/test 50/50 theo khóa thực thể (điều khoản), tất định và không rò rỉ.

    Mọi bản ghi cùng một `_key` (cùng Điều, hoặc cùng case/oos) luôn về cùng một split.
    Thứ tự xét khóa dựa trên sha256 để không phụ thuộc số Điều; ghép tham lam để hai split
    cân bằng số *item* (mỗi câu một phiếu), gần 50/50 như SPEC §11 yêu cầu.
    """
    counts: dict[str, int] = {}
    for item in items:
        counts[item["_key"]] = counts.get(item["_key"], 0) + 1
    order = sorted(counts, key=lambda key: (hashlib.sha256(key.encode("utf-8")).hexdigest(), key))
    dev = test = 0
    assignment: dict[str, str] = {}
    for key in order:
        size = counts[key]
        if dev <= test:
            assignment[key] = "dev"
            dev += size
        else:
            assignment[key] = "test"
            test += size
    for item in items:
        item["split"] = assignment[item.pop("_key")]


def article_leaf_ids(chunks: list[dict], doc_id: str) -> dict[str, list[str]]:
    mapping: dict[str, list[str]] = {}
    for chunk in chunks:
        if chunk["doc_id"] == doc_id and chunk["article"]:
            mapping.setdefault(chunk["article"], []).append(chunk["node_id"])
    return {key: sorted(value) for key, value in mapping.items()}


def make_qa(chunks: list[dict]) -> list[dict]:
    """200 câu: 120 tra Điều, 40 tra Khoản, 20 Điều thiếu (fallback), 20 ngoài phạm vi."""
    leaves = article_leaf_ids(chunks, DEFAULT_DOC)
    articles = sorted(leaves, key=lambda value: int(value.rstrip("abcdefgh")))
    clause_chunks = [
        chunk
        for chunk in chunks
        if chunk["doc_id"] == DEFAULT_DOC
        and chunk["clause"] is not None
        and chunk["point"] is None
    ]

    items: list[dict] = []
    step = max(1, len(articles) // 120)
    for number in articles[::step][:120]:
        items.append(
            {
                "type": "article_lookup",
                "question": f"Điều {number} quy định những nội dung gì?",
                "gold_node_ids": leaves[number],
                "gold_doc": DEFAULT_DOC,
                "_key": f"{DEFAULT_DOC}:D{number}",
            }
        )

    for chunk in clause_chunks[:: max(1, len(clause_chunks) // 40)][:40]:
        items.append(
            {
                "type": "clause_lookup",
                "question": f"Khoản {chunk['clause']} Điều {chunk['article']} quy định gì?",
                "gold_node_ids": [chunk["node_id"]],
                "gold_doc": DEFAULT_DOC,
                "_key": f"{DEFAULT_DOC}:D{chunk['article']}",
            }
        )

    fallback_leaves = article_leaf_ids(chunks, FALLBACK_DOC)
    templates = (
        "Điều {a} quy định gì?",
        "Cho tôi biết nội dung Điều {a} Bộ luật Lao động.",
        "Điều {a} của bộ luật nói về vấn đề nào?",
        "Tóm tắt Điều {a} giúp tôi.",
        "Căn cứ pháp lý tại Điều {a} là gì?",
    )
    for article in ("76", "77", "78", "79"):
        for template in templates:
            items.append(
                {
                    "type": "fallback_article",
                    "question": template.format(a=article),
                    "gold_node_ids": fallback_leaves.get(article, []),
                    "gold_doc": FALLBACK_DOC,
                    "expect_warning": True,
                    "_key": f"{FALLBACK_DOC}:D{article}",
                }
            )

    for question in OOS_QUESTIONS:
        items.append(
            {
                "type": "oos",
                "question": question,
                "gold_node_ids": [],
                "gold_doc": None,
                "expect_refusal": True,
                "_key": f"oos:{question}",
            }
        )

    return items[:TOTAL_QA]


def finalize_qa(items: list[dict]) -> list[dict]:
    """Gán qid và chia split một lần cho toàn bộ câu mẫu + câu NL (cùng một Điều về cùng split)."""
    for index, item in enumerate(items):
        item["qid"] = f"qa-{index + 1:03d}"
    assign_splits(items)
    return items


def nl_article_of(node_id: str) -> str:
    """Lấy số Điều từ node_id dạng DOC:D<art>[.K...] (bỏ hậu tố chữ như D2a)."""
    code = node_id.split(":", 1)[-1]
    digits: list[str] = []
    for char in code[1:]:
        if char.isdigit():
            digits.append(char)
        else:
            break
    return "".join(digits)


def load_nl(path: Path, chunks: list[dict], existing: list[dict]) -> list[dict]:
    """Nạp câu hỏi NL do người/LLM soạn (SPEC §11), kiểm bất biến trước khi vào bộ đề.

    Chặn: câu rỗng, câu chứa "Điều <số>", trùng câu, gold rỗng, gold không phải leaf chunk,
    gold trải trên nhiều Điều. Mọi câu NL được đánh `author`/`review_status` để giữ dấu vết.
    """
    leaf_ids = {chunk["node_id"] for chunk in chunks if chunk["doc_id"] == DEFAULT_DOC}
    seen = {item["question"] for item in existing}
    items: list[dict] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        question = record["question"].strip()
        if not question:
            raise ValueError("câu hỏi NL rỗng")
        if re.search(r"Điều\s*\d", question):
            raise ValueError(f"câu hỏi NL chứa số Điều: {question}")
        if question in seen:
            raise ValueError(f"câu hỏi NL trùng: {question}")
        seen.add(question)
        gold = record["gold_node_ids"]
        if not gold:
            raise ValueError(f"câu hỏi NL không có gold: {question}")
        for node in gold:
            if node not in leaf_ids:
                raise ValueError(f"gold không phải leaf chunk của {DEFAULT_DOC}: {node}")
        article = nl_article_of(gold[0])
        for node in gold:
            if nl_article_of(node) != article:
                raise ValueError(f"gold khác Điều trong cùng câu: {question}")
        items.append(
            {
                "type": "nl_qa",
                "question": question,
                "gold_node_ids": gold,
                "gold_doc": record.get("gold_doc", DEFAULT_DOC),
                "author": record.get("author", "llm"),
                "review_status": record.get("review_status", "pending"),
                "_key": f"{DEFAULT_DOC}:D{article}",
            }
        )
    return items


def make_calc() -> list[dict]:
    """30 case tính: 12 làm thêm giờ + 18 nghỉ hằng năm, kỳ vọng tính độc lập bằng số nguyên."""
    cases: list[dict] = []
    wages = (50_000, 60_000, 80_000)
    plans = (
        ("weekday", "ngày thường", 150),
        ("weekend", "ngày nghỉ hằng tuần", 200),
        ("holiday", "ngày lễ", 300),
        ("night", "ban đêm", 30),
    )
    for plan, phrase, rate in plans:
        for index, wage in enumerate(wages):
            hour = (2, 4, 8)[index]
            cases.append(
                {
                    "type": f"calc_{plan}",
                    "question": (
                        f"Làm thêm {hour} giờ vào {phrase} với lương giờ {wage} đồng "
                        "thì được bao nhiêu?"
                    ),
                    "hourly_wage": wage,
                    "hours": hour,
                    "expected_amount": wage * rate * hour // 100,
                    "_key": f"calc:{plan}:{wage}:{hour}",
                }
            )
    for years in range(1, 19):
        cases.append(
            {
                "type": "calc_leave",
                "question": f"Làm việc {years} năm thì được nghỉ hằng năm bao nhiêu ngày?",
                "years": years,
                "expected_days": 12 + years // 5,
                "_key": f"calc_leave:{years}",
            }
        )
    for index, case in enumerate(cases):
        case["qid"] = f"calc-{index + 1:03d}"
    assign_splits(cases)
    return cases


def write_jsonl(path: Path, records: list[dict]) -> str:
    payload = "".join(
        json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n" for record in records
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(payload, encoding="utf-8")
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qa", type=int, default=TOTAL_QA)
    parser.add_argument(
        "--nl-file",
        type=Path,
        default=None,
        help="JSONL câu hỏi tự nhiên (gold_node_ids là leaf chunk) để gộp vào bộ đề.",
    )
    args = parser.parse_args(argv)

    chunks = load_jsonl(PROCESSED_DIR / "chunks_leaf.jsonl")
    qa = make_qa(chunks)[: args.qa]
    if args.nl_file is not None:
        qa = qa + load_nl(args.nl_file, chunks, qa)
    finalize_qa(qa)
    calc = make_calc()
    qa_sha = write_jsonl(EVAL_DIR / "qa_eval.jsonl", qa)
    calc_sha = write_jsonl(EVAL_DIR / "calc_eval.jsonl", calc)

    # Tách split=test ra file riêng để giữ nguyên, không rò rỉ khi tune trên dev.
    qa_test = [item for item in qa if item["split"] == "test"]
    calc_test = [case for case in calc if case["split"] == "test"]
    qa_test_sha = write_jsonl(GOLDEN_DIR / "qa_test.jsonl", qa_test)
    calc_test_sha = write_jsonl(GOLDEN_DIR / "calc_test.jsonl", calc_test)

    counts: dict[str, int] = {}
    split_counts: dict[str, int] = {}
    for item in qa:
        counts[item["type"]] = counts.get(item["type"], 0) + 1
        split_counts[item["split"]] = split_counts.get(item["split"], 0) + 1
    print(f"qa: {len(qa)} items {counts} sha256={qa_sha}")
    print(f"qa split: {split_counts}")
    print(f"calc: {len(calc)} items sha256={calc_sha}")
    print(f"qa test: {len(qa_test)} items sha256={qa_test_sha} -> eval/golden/qa_test.jsonl")
    print(
        f"calc test: {len(calc_test)} items sha256={calc_test_sha} "
        "-> eval/golden/calc_test.jsonl"
    )
    print(f"out: {EVAL_DIR.relative_to(REPO_ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())