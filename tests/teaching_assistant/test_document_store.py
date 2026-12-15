from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pymupdf
import pytest
from fastapi import HTTPException
from fastapi.responses import FileResponse, PlainTextResponse, RedirectResponse

from contexts.teaching_assistant.infrastructure import document_store
from contexts.teaching_assistant.interface import routes
from contexts.teaching_assistant.interface.routes import (
    locate_source,
    get_source_markdown,
    get_source_pdf,
)

_DOC = "14_Milvus向量数据库"


@pytest.fixture
def courseware(tmp_path, monkeypatch):
    """自建最小课件（PDF + Markdown），让文件定位测试不依赖被 gitignore 的真实 data/。

    CI 全新 checkout 没有 data/raw、data/clean，直接用真实课件会让测试挂掉
    （PR #118 的 CI 失败原因）。这里用临时文件覆盖 RAW_DIR/CLEAN_DIR，
    测试仍真实走 resolve / locate / 路由返回逻辑。
    """
    raw = tmp_path / "raw"
    clean = tmp_path / "clean"
    raw.mkdir()
    clean.mkdir()

    doc = pymupdf.open()
    p1 = doc.new_page()
    p1.insert_text((72, 100), "Chapter 1 Milvus Quick Start")
    p2 = doc.new_page()
    p2.insert_text((72, 100), "Chapter 2 Summary Overview")
    doc.save(raw / f"{_DOC}.pdf")
    doc.close()

    (clean / f"{_DOC}.md").write_text(
        "# Milvus 向量数据库\n\n## Milvus 快速入门\n\nMilvus 是开源向量数据库。\n\n"
        "## 总结概述\n\n本节总结全文。",
        encoding="utf-8",
    )

    monkeypatch.setattr(document_store, "RAW_DIR", raw)
    monkeypatch.setattr(document_store, "CLEAN_DIR", clean)
    # 路由内部调用的是 document_store 模块的函数，patch 模块属性即可生效
    return raw, clean


def test_resolve_real_document(courseware):
    pdf = document_store.resolve_pdf(_DOC)
    md = document_store.resolve_markdown(f"{_DOC}.md")
    assert pdf is not None and pdf.name == f"{_DOC}.pdf"
    assert md is not None and md.name == f"{_DOC}.md"


@pytest.mark.parametrize("bad", ["", "..", "../data/raw/foo", "a/b", "\\etc\\passwd"])
def test_rejects_unsafe_doc_id(bad):
    with pytest.raises(ValueError):
        document_store.safe_doc_id(bad)


def test_missing_document_returns_none(monkeypatch):
    monkeypatch.setattr(document_store, "RAW_DIR", Path("/definitely/not/here"))
    assert document_store.resolve_pdf(_DOC) is None
    monkeypatch.setattr(document_store, "CLEAN_DIR", Path("/definitely/not/here"))
    assert document_store.resolve_markdown(_DOC) is None


def test_get_source_pdf_returns_inline_file(courseware):
    response = get_source_pdf(_DOC)
    assert isinstance(response, FileResponse)
    assert response.media_type == "application/pdf"
    assert response.path.name == f"{_DOC}.pdf"
    assert "inline" in response.headers.get("content-disposition", "")


def test_get_source_pdf_missing_raises_404(monkeypatch):
    monkeypatch.setattr(routes, "resolve_pdf", lambda doc_id: None)
    with pytest.raises(HTTPException) as exc:
        get_source_pdf("whatever")
    assert exc.value.status_code == 404


def test_locate_pdf_page_by_anchor(courseware):
    assert document_store.locate_pdf_page(_DOC, "Chapter 1 Milvus Quick Start") == 1
    assert document_store.locate_pdf_page(_DOC, "## Chapter 1 Milvus Quick Start") == 1
    assert document_store.locate_pdf_page(_DOC, "Chapter 2 Summary Overview") == 2
    assert document_store.locate_pdf_page(_DOC, "nonexistent heading xyz") is None


def test_locate_pdf_page_prefers_excerpt_over_anchor(courseware):
    assert document_store.locate_pdf_page(
        _DOC, "Chapter 1 Milvus Quick Start", "Chapter 2 Summary Overview"
    ) == 2


def test_extract_paragraph_matches_excerpt_and_anchor_fallback():
    content = "# 第 1 章\n\n章节级课件内容（助教 RAG 数据源）。"
    paragraph, index, total = document_store.extract_paragraph(
        content, "# 第 1 章", "第 1 章 章节级课件内容（助教 RAG 数据源）。"
    )
    assert paragraph == "章节级课件内容（助教 RAG 数据源）。"
    assert index == 1
    assert total == 1

    multi = "# 标题\n\n第一段正文，包含足够长的内容用于匹配。\n\n第二段正文，作为兄弟段落。"
    paragraph, index, total = document_store.extract_paragraph(
        multi, "# 标题", "第二段正文，作为兄弟段落。"
    )
    assert paragraph == "第二段正文，作为兄弟段落。"
    assert index == 2
    assert total == 2
    assert document_store.extract_paragraph(None, "# 标题", "x") == (None, None, 0)
    assert document_store.extract_paragraph(
        "# 标题\n\n第一段正文。", "# 不存在的标题", "也找不到的摘录"
    ) == (None, None, 0)


def test_normalize_handles_fullwidth_and_pdf_extraction_noise():
    assert document_store._normalize("控制论：感觉\uFFFD 太危险") == document_store._normalize(
        "控制论:感觉太危险"
    )


def test_locate_source_file_returns_paragraph_and_flags(courseware):
    class FakeSession:
        def get(self, model, key):
            return None

    payload = locate_source(
        _DOC,
        anchor="## Milvus 快速入门",
        excerpt="Milvus 是开源向量数据库。",
        session=FakeSession(),
    )
    data = payload["data"]
    assert data["docId"] == _DOC
    assert data["pdfAvailable"] is True
    assert data["markdownAvailable"] is True
    assert data["paragraph"] == "Milvus 是开源向量数据库。"
    assert data["paragraphIndex"] == 1
    assert data["paragraphTotal"] == 1


def test_locate_source_db_text_without_pdf(monkeypatch):
    class Row:
        content_md = "# 标题\n\n正文段落一。\n\n正文段落二。"

    class FakeSession:
        def get(self, model, key):
            return Row() if key == "vid_01" else None

    monkeypatch.setattr(routes, "read_markdown", lambda doc_id: None)
    monkeypatch.setattr(routes, "resolve_pdf", lambda doc_id: None)
    monkeypatch.setattr(routes, "resolve_markdown", lambda doc_id: None)
    payload = locate_source(
        "vid_01",
        anchor="# 标题",
        excerpt="正文段落二。",
        session=FakeSession(),
    )
    data = payload["data"]
    assert data["docId"] == "vid_01"
    assert data["pdfAvailable"] is False
    assert data["markdownAvailable"] is False
    assert data["page"] is None
    assert data["paragraph"] == "正文段落二。"
    assert data["paragraphIndex"] == 2
    assert data["paragraphTotal"] == 2


def test_get_source_pdf_redirects_to_evidence_page(courseware, monkeypatch):
    monkeypatch.setattr(routes, "locate_pdf_page", lambda doc_id, anchor: 7)
    response = get_source_pdf(_DOC, anchor="## 任意标题")
    assert isinstance(response, RedirectResponse)
    assert response.status_code == 302
    assert response.headers["location"].endswith("#page=7")
    assert "anchor=" not in response.headers["location"]


def test_get_source_pdf_redirects_by_excerpt_page(courseware, monkeypatch):
    monkeypatch.setattr(routes, "locate_pdf_page", lambda doc_id, anchor, excerpt: 2)
    response = get_source_pdf(_DOC, anchor="## 任意标题", excerpt="第二页正文")
    assert isinstance(response, RedirectResponse)
    assert response.headers["location"].endswith("#page=2")


def test_get_source_markdown_returns_text(courseware):
    response = get_source_markdown(_DOC)
    assert isinstance(response, PlainTextResponse)
    assert "Milvus" in response.body.decode("utf-8")


def test_locate_in_content_md_hit_and_miss(courseware):
    """anchor 能在 content_md 定位（溯源真实），编造的标题定位不到。"""
    assert document_store.locate_in_content_md(_DOC, "Milvus 快速入门") is True
    assert document_store.locate_in_content_md(_DOC, "## Milvus 快速入门") is True
    assert document_store.locate_in_content_md("不存在的课件xyz", "任意标题") is False
    assert document_store.locate_in_content_md(_DOC, "### 课件里根本不存在的章节xyz") is False


def test_all_persisted_sources_anchor_locates_in_content_md():
    """自检清单：落库 sources 非空时，其 anchor 都能在课件 content_md 找到。

    证明 assistant 的溯源不是编造的；无依据会话（sources 为空/null）跳过。
    注意：根 conftest 会把 DATABASE_URL 强制成 sqlite:///:memory:，
    所以这里直接用项目根 data/mbz.db（真实落库文件），不受测试环境变量影响。
    data/ 被 gitignore，纯净 CI 无课件/无库时优雅跳过。
    """
    db_path = Path(__file__).resolve().parents[2] / "data" / "mbz.db"
    if not db_path.exists():
        pytest.skip("数据库尚未初始化")

    conn = sqlite3.connect(db_path)
    try:
        rows = conn.execute(
            "SELECT sources FROM conversation_message "
            "WHERE source='teaching' AND role='assistant' AND sources IS NOT NULL"
        ).fetchall()
    finally:
        conn.close()

    verified = 0
    for (raw,) in rows:
        sources = json.loads(raw)
        for source in sources or []:
            doc_id = source.get("docTitle") or source.get("chapterId") or ""
            anchor = source.get("anchor") or ""
            if not doc_id or not anchor:
                continue
            if document_store.resolve_markdown(doc_id) is None:
                continue  # 课件文件未随仓库分发时跳过（data/ 已 gitignore）
            assert document_store.locate_in_content_md(doc_id, anchor), (
                f"source anchor 未在 content_md 找到: doc={doc_id} anchor={anchor}"
            )
            verified += 1
    if verified == 0:
        pytest.skip("无可用课件 content_md 用于校验")
