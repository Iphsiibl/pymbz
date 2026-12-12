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


def test_get_source_pdf_redirects_to_evidence_page(courseware, monkeypatch):
    monkeypatch.setattr(routes, "locate_pdf_page", lambda doc_id, anchor: 7)
    response = get_source_pdf(_DOC, anchor="## 任意标题")
    assert isinstance(response, RedirectResponse)
    assert response.status_code == 302
    assert response.headers["location"].endswith("#page=7")
    assert "anchor=" not in response.headers["location"]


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
