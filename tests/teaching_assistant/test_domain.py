from __future__ import annotations

from contexts.teaching_assistant.domain.chunking import (
    ALL_STRATEGIES,
    _split_sections,
    chunk_document,
)
from contexts.teaching_assistant.domain.models import RetrievalHit
from contexts.teaching_assistant.domain.rules import (
    NO_EVIDENCE_ANSWER,
    OUT_OF_SCOPE_ANSWER,
    build_sources,
    extract_bridge_terms,
    focused_topic,
    is_context_followup,
    is_out_of_scope,
    is_same_topic,
    merge_hits,
    needs_multihop,
    rerank_hits,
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


def test_rerank_boosts_focused_term_in_heading():
    # "什么是切片"：标题命中"切片"的块向量分更低，但应当排到前面并过阈值
    heading_hit = RetrievalHit("c1", "12_RAG与向量检索", "文档切片", "### 文档切片",
                               "例如原始文档，退货政策……", 0.33)
    summary_hit = RetrievalHit("c2", "12_RAG与向量检索", "总结概述", "## 总结概述",
                               "文档→清洗→切片→Embedding→建立索引", 0.41)
    out = rerank_hits([summary_hit, heading_hit], "什么是切片", top_k=5, min_score=0.5)
    assert out
    assert out[0].chunk_id == "c1"
    assert out[0].score >= 0.5


def test_rerank_still_filters_unrelated_low_score_hits():
    hit = RetrievalHit("c3", "04_MVC架构", "MVC 是什么", "## MVC 是什么",
                       "MVC 是把应用分成三层", 0.46)
    assert rerank_hits([hit], "什么是切片", top_k=5, min_score=0.5) == []


def test_rerank_extracts_subject_from_varied_question_forms():
    agent_hit = RetrievalHit("a1", "15_大模型Agent", "Agent 类型", "# Agent 类型",
                             "Agent 有不同类型", 0.417)
    slice_hit = RetrievalHit("s1", "12_RAG与向量检索", "文档切片", "### 文档切片",
                             "父子切片、标题切片、递归切片", 0.357)
    for question in ("切片有几种形式", "切片有哪些类型", "切片的分类"):
        out = rerank_hits([agent_hit, slice_hit], question, top_k=5, min_score=0.5)
        assert out and out[0].chunk_id == "s1", question


def test_short_followup_detection():
    assert is_context_followup("在哪里购买") is True
    assert is_context_followup("怎么买") is True
    assert is_context_followup("那它多少钱") is True
    assert is_context_followup("什么是切片") is False
    assert is_context_followup("购买域名的方式和流程是什么") is False
    assert is_context_followup("") is False


def test_focused_topic_strips_verb_prefix():
    assert focused_topic("购买域名的方式和流程是什么") == "域名"
    assert focused_topic("什么是切片") == "切片"


def test_needs_multihop_detects_chain_questions():
    assert needs_multihop("为什么RAG不用独立向量服务") is True
    assert needs_multihop("切片的几种方式分别适用于什么场景") is True
    assert needs_multihop("RAG和Agent的区别是什么") is True
    assert needs_multihop("什么是切片？它和RAG有什么关系？") is True
    assert needs_multihop("切片有几种形式") is False
    assert needs_multihop("什么是切片") is False
    assert needs_multihop("") is False


def test_extract_bridge_terms_from_multiple_hits():
    hits = [
        RetrievalHit("a1", "12_RAG", "向量库选型", "## 向量库选型",
                     "Chroma 是本地嵌入式向量库，Milvus 需要独立服务", 0.7),
        RetrievalHit("a2", "12_RAG", "向量库对比", "## 向量库对比",
                     "Chroma 与 Milvus 的部署方式不同", 0.6),
    ]
    terms = extract_bridge_terms("为什么不用独立向量服务", hits, max_terms=4)
    assert "Chroma" in terms and "Milvus" in terms
    assert "为什么" not in terms  # 问题里的词不当地桥接词


def test_extract_bridge_terms_skips_terms_in_question():
    hit = RetrievalHit("a1", "d", "向量库选型", "## 向量库选型",
                       "Chroma 是本地嵌入式向量库", 0.7)
    terms = extract_bridge_terms("Chroma 是什么", [hit], max_terms=4)
    assert "Chroma" not in terms  # 问题里已有的英文词不当地桥接词
    assert "向量库选型" in terms  # 标题主题词仍被提取


def test_merge_hits_dedups_and_keeps_best_score():
    low = RetrievalHit("a1", "d", "标题", "# 标题", "内容", 0.3)
    high = RetrievalHit("a1", "d", "标题", "# 标题", "内容", 0.9)
    other = RetrievalHit("b2", "d", "其他", "# 其他", "内容", 0.6)
    merged = merge_hits([low], [high, other])
    assert len(merged) == 2
    assert merged[0].chunk_id == "a1" and merged[0].score == 0.9
    assert merged[1].chunk_id == "b2"


def test_is_same_topic_detects_topic_switch():
    # 换话题：绝不能借上一轮上下文
    assert is_same_topic("域名怎么购买", "雷欧是谁") is False
    assert is_same_topic("量子纠缠在芯片制造中的应用", "切片有几种形式") is False
    assert is_same_topic("", "雷欧是谁") is False
    # 同话题追问：应当借上下文
    assert is_same_topic("RAG的流程是什么", "流程图是什么") is True
    assert is_same_topic("购买域名的方式和流程是什么", "在哪里购买") is True
    assert is_same_topic("RAG是什么", "RAG有哪些应用") is True


def test_topic_fingerprint_strips_filler_words():
    # 仅由疑问虚词构成的两个问句不应被判为同话题
    assert is_same_topic("什么是这", "那是什么") is False
