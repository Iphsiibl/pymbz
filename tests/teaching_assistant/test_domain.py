from __future__ import annotations

from contexts.teaching_assistant.domain.chunking import (
    chunk_document, _split_sections, ALL_STRATEGIES,
)
from contexts.teaching_assistant.domain.models import RetrievalHit
from contexts.teaching_assistant.domain.rules import (
    build_sources, NO_EVIDENCE_ANSWER, OUT_OF_SCOPE_ANSWER, is_out_of_scope,
)


MD = """# 第一章 总览

这是前言段落，介绍本章的整体内容和学习目标。

## 1.1 概念

概念正文说明。

```python
# 这不是标题
x = 1
```

## 1.2 示例

示例正文。
"""


def test_sections_not_broken_by_code_fence():
    sections = _split_sections(MD)
    # 代码块内的 "# 这不是标题" 不应产生新 section
    anchors = [s[0] for s in sections]
    assert all("这不是标题" not in a for a in anchors)
    assert any("1.2" in a for a in anchors)


def test_all_strategies_produce_chunks_with_anchor():
    for strategy in ALL_STRATEGIES:
        chunks = chunk_document(MD, "doc1", strategy, chunk_size=100, overlap=20)
        assert chunks, strategy
        for c in chunks:
            assert c.chunk_id.startswith("doc1::")
            assert c.anchor
            assert c.content


def test_fixed_size_splits_long_text():
    long_md = "# 标题\n\n" + ("这是一段需要切分的较长正文内容。" * 20)
    chunks = chunk_document(long_md, "doc3", "fixed_size", chunk_size=60, overlap=10)
    assert len(chunks) > 1
    assert all(c.strategy == "fixed_size" for c in chunks)


def test_heading_fixed_splits_oversized_section():
    long_md = "## 1.1 大节\n\n" + ("内容重复多次用于触发二次切分。" * 30)
    chunks = chunk_document(long_md, "doc4", "heading_fixed", chunk_size=80, overlap=10)
    assert len(chunks) > 1
    assert all(c.anchor.startswith("##") for c in chunks)


def test_window_split_keeps_code_fence():
    from contexts.teaching_assistant.domain.chunking import _window_split
    text = "前置文字。\n```python\nx=1\n```\n后续文字。"
    segs = _window_split(text, size=20, overlap=2)
    assert all(s.count("```") % 2 == 0 for s in segs)


def test_year_not_treated_as_heading():
    md = "正文开始。1956 年夏天在 Dartmouth 会议。\n\n## 1.1 标题\n内容。"
    chunks = chunk_document(md, "doc2", "by_heading")
    # 年份应留在正文块中，而不被当作标题编号（标题只剩"标题"）
    all_content = "\n".join(c.content for c in chunks)
    assert "1956" in all_content
    assert not any(c.title == "年" for c in chunks)


def test_build_sources_truncates_excerpt():
    hit = RetrievalHit(
        chunk_id="c1", doc_id="chap_001", title="标题", anchor="# 标题",
        content="字" * 500, score=0.9,
    )
    sources = build_sources([hit], excerpt_limit=100)
    assert len(sources) == 1
    assert len(sources[0].excerpt) <= 101
    assert sources[0].excerpt.endswith("…")
    assert sources[0].chapter_id == "chap_001"
    assert sources[0].anchor == "# 标题"


def test_no_evidence_message_exists():
    assert "没有找到" in NO_EVIDENCE_ANSWER


def test_out_of_scope_detects_realtime_queries():
    assert is_out_of_scope("今天北京天气怎么样？") is True
    assert is_out_of_scope("现在深圳的气温是多少") is True
    assert is_out_of_scope("今天的股价如何") is True
    assert "实时信息" in OUT_OF_SCOPE_ANSWER


def test_out_of_scope_does_not_block_course_meta_questions():
    # 问课件内容本身（如何查天气）不应被当成实时查询拦截
    assert is_out_of_scope("课件里 Agent 是怎么查天气的？") is False
    assert is_out_of_scope("RAG 是什么？") is False


def test_build_sources_exposes_doc_title():
    hit = RetrievalHit("c1", "15_大模型Agent", "Agent 到底是什么", "# Agent",
                       "内容", 0.9)
    assert build_sources([hit])[0].doc_title == "15_大模型Agent"
