"""课件原文件定位（infrastructure 层，组员 3）。

sources 里的 docTitle / chapterId 是课件文件名（不含扩展名），
本模块把它安全地映射到：
- data/raw/<doc_id>.pdf        原始课件 PDF
- data/clean/<doc_id>.md       PDF 转出的 Markdown 文本

严格校验 doc_id，禁止路径穿越与绝对路径；文件不存在返回 None。
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import pymupdf

_PROJECT_ROOT = Path(__file__).resolve().parents[3]
RAW_DIR = _PROJECT_ROOT / "data" / "raw"
CLEAN_DIR = _PROJECT_ROOT / "data" / "clean"
_SAFE_NAME = re.compile(r"^[^\x00-\x1f/\\]+$")
_HEADING_NUMBER = re.compile(r"^\d+(?:\.\d+)*\.?\s*")


def safe_doc_id(doc_id: str) -> str:
    """归一化并校验文献 ID；去掉常见扩展名，拒绝非法路径字符。"""
    stem = str(doc_id or "").strip()
    for suffix in (".pdf", ".md"):
        if stem.lower().endswith(suffix):
            stem = stem[:-len(suffix)]
    if not stem or stem in (".", "..") or not _SAFE_NAME.match(stem):
        raise ValueError("文献 ID 不合法")
    return stem


def resolve_pdf(doc_id: str) -> Path | None:
    """返回原始课件 PDF 路径，不存在返回 None。"""
    path = RAW_DIR / f"{safe_doc_id(doc_id)}.pdf"
    return path if path.is_file() else None


def resolve_markdown(doc_id: str) -> Path | None:
    """返回课件 Markdown 路径，不存在返回 None。"""
    path = CLEAN_DIR / f"{safe_doc_id(doc_id)}.md"
    return path if path.is_file() else None


def read_markdown(doc_id: str) -> str | None:
    """读取课件 Markdown 文本，不存在返回 None。"""
    path = resolve_markdown(doc_id)
    if path is None:
        return None
    return path.read_text(encoding=os.getenv("TA_DOC_ENCODING", "utf-8"))


def _normalize(text: str) -> str:
    """匹配用归一化：忽略空白、Markdown 标记与装饰符号。"""
    return re.sub(r"[\s#*>`]+", "", str(text or ""))


def anchor_candidates(anchor: str) -> list[str]:
    """把 anchor 展开成可匹配文本：去掉 # 标题符与开头的章节编号。"""
    raw = re.sub(r"^#{1,6}\s*", "", str(anchor or "").strip())
    candidates = {raw}
    without_number = _HEADING_NUMBER.sub("", raw).strip()
    if without_number:
        candidates.add(without_number)
    return [c for c in candidates if c]


def locate_in_content_md(doc_id: str, anchor: str) -> bool:
    """校验 source 的 anchor 能否在课件 content_md 中定位到。

    content_md 是本领域的真实课件文本落地（`data/clean/<doc_id>.md`，
    PDF 转出）；本函数证明溯源 anchor 来自课件原文、不是模型编造。
    匹配时忽略标题符 / 章节编号 / 空白 / 装饰符号。
    文件不存在或 content_md 中确实没有该 anchor 时返回 False。
    """
    content = read_markdown(doc_id)
    if content is None:
        return False
    needles = [_normalize(c) for c in anchor_candidates(anchor)]
    needles = [n for n in needles if n]
    if not needles:
        return False
    normalized = _normalize(content)
    return any(needle in normalized for needle in needles)


def locate_pdf_page(doc_id: str, anchor: str) -> int | None:
    """在原始 PDF 中定位 anchor 所在页（1-based），找不到返回 None。"""
    path = resolve_pdf(doc_id)
    if path is None:
        return None
    needles = [_normalize(c) for c in anchor_candidates(anchor)]
    needles = [n for n in needles if n]
    if not needles:
        return None
    with pymupdf.open(path) as doc:
        for index, page in enumerate(doc):
            page_text = _normalize(page.get_text())
            if any(needle in page_text for needle in needles):
                return index + 1
    return None
