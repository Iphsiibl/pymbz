from __future__ import annotations

import json

import pymupdf

from contexts.teaching_assistant.infrastructure.pdf_to_markdown import (
    _clean_line, _heading_level, convert_pdf,
)
from contexts.teaching_assistant.infrastructure import evaluate_chunking as ev
from contexts.teaching_assistant.domain.chunking import Chunk


def test_clean_line_removes_replacement_and_control():
    assert _clean_line("abc\ufffddef\x00ghi") == "abcdefghi"
    assert _clean_line("  正常 文本  ") == "正常 文本"


def test_heading_level_numbered():
    assert _heading_level("1.2 概念", 12.0, 12.0) == 2
    assert _heading_level("1 总览", 12.0, 12.0) == 1
    assert _heading_level("1956 年夏天", 12.0, 12.0) is None  # 年份非章节号
    assert _heading_level("正文句子，带逗号", 12.0, 12.0) is None


def test_heading_level_big_short_line():
    assert _heading_level("概念", 16.0, 12.0) == 1


def test_convert_pdf_end_to_end(tmp_path):
    # 造一个最小 PDF（英文，避免默认字体缺中文字形）
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 100), "1.1 Test Heading", fontsize=16)
    page.insert_text((72, 140), "This is a body paragraph with enough characters to pass validation checks.")
    pdf = tmp_path / "sample.pdf"
    doc.save(str(pdf))
    doc.close()

    out = tmp_path / "sample.md"
    report = convert_pdf(pdf, out)
    text = out.read_text(encoding="utf-8")
    assert "Test Heading" in text
    assert "body paragraph" in text
    assert report.ok
    assert report.md_chars > 0
    assert report.heading_count >= 1


def test_paragraph_extraction():
    long1 = "这是第一段正文内容足够长用于测试的段落文本，包含很多字符确保超过四十个字的门槛限制。"
    long2 = "这是第二段正文内容同样足够长用于测试确保超过四十个字的门槛限制并且独立成段。"
    md = f"# 标题\n\n{long1}\n\n- 列表项\n\n{long2}"
    paras = ev._paragraphs(md)
    assert any("第一段" in p for p in paras)
    assert all(not p.startswith("#") for p in paras)


def test_best_positive_matches():
    chunks = [
        Chunk("c0", "d", "t", "# a", "向量检索把文本转换成向量并存入向量数据库", "paragraph"),
        Chunk("c1", "d", "t", "# b", "今天天气晴朗适合出行", "paragraph"),
    ]
    assert ev._best_positive("向量检索如何存向量？", chunks) == 0


def test_ngrams():
    g = ev._ngrams("abcdef")
    assert "abc" in g and "def" in g


def test_pdf_to_markdown_main(tmp_path, monkeypatch):
    import pymupdf
    from unittest.mock import patch
    from contexts.teaching_assistant.infrastructure import pdf_to_markdown as p2m

    src = tmp_path / "raw"
    src.mkdir()
    doc = pymupdf.open()
    pg = doc.new_page()
    pg.insert_text((72, 100), "1.1 Heading", fontsize=15)
    pg.insert_text((72, 140), "Body text long enough to pass the validation rules. " * 6)
    doc.save(str(src / "sample.pdf"))
    doc.close()

    argv = ["prog", "--src", str(src), "--dst", str(tmp_path / "clean"),
            "--report", str(tmp_path / "clean" / "report.json")]
    monkeypatch.chdir(tmp_path)
    with patch("sys.argv", argv):
        p2m.main()
    assert (tmp_path / "clean" / "sample.md").exists()
    report = json.loads((tmp_path / "clean" / "report.json").read_text(encoding="utf-8"))
    assert report["ok"] == 1
    assert report["total"] == 1
