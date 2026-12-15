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
import unicodedata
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
    """匹配用归一化：兼容全半角与 PDF 抽取残片，忽略空白与 Markdown 标记。"""
    normalized = unicodedata.normalize("NFKC", str(text or ""))
    return re.sub(r"[\s#*>`\ufffd\u200b-\u200d\ufeff]+", "", normalized)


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


def locate_pdf_page(doc_id: str, anchor: str, excerpt: str = "") -> int | None:
    """在原始 PDF 中定位证据所在页（1-based），找不到返回 None。

    优先用摘录正文定位，精确到摘录所在页；摘录无法定位时再回退到
    anchor 章节标题，保持对旧调用方与历史会话的兼容。
    """
    return _locate_pdf_page(doc_id, anchor, excerpt)


def _heading_block(block: str) -> bool:
    return bool(re.match(r"^\s{0,3}#{1,6}\s", block))


def _excerpt_probes(excerpt: str, anchor: str = "") -> list[str]:
    """从摘录生成原文定位探针：先去掉摘录开头的章节标题，再取若干长度前缀。"""
    norm = re.sub(r"(?:…|\.\.\.)+\s*$", "", str(excerpt or "").strip())
    norm = _normalize(norm)
    if not norm:
        return []
    anchor_norms = sorted(
        {_normalize(c) for c in anchor_candidates(anchor) if _normalize(c)},
        key=len,
        reverse=True,
    )
    stripped = norm
    for item in anchor_norms:
        if stripped.startswith(item):
            stripped = stripped[len(item):]
            break
    probes: list[str] = []
    for text in (stripped, norm):
        if not text:
            continue
        candidates = [text] if len(text) < 24 else [text[:40], text[:24]]
        if len(text) >= 12:
            candidates.append(text[:12])
        for candidate in candidates:
            if len(candidate) >= 4 and candidate not in probes:
                probes.append(candidate)
    return probes


def _locate_pdf_page(doc_id: str, anchor: str, excerpt: str) -> int | None:
    """优先用摘录正文定位页码，找不到再回退到章节标题。"""
    path = resolve_pdf(doc_id)
    if path is None:
        return None
    excerpt_needles = _excerpt_probes(excerpt, anchor)
    anchor_needles = [_normalize(c) for c in anchor_candidates(anchor)]
    anchor_needles = [n for n in anchor_needles if n]
    if not excerpt_needles and not anchor_needles:
        return None
    with pymupdf.open(path) as doc:
        pages = [_normalize(page.get_text()) for page in doc]
    for needle in excerpt_needles:
        for index, page_text in enumerate(pages):
            if needle in page_text:
                return index + 1
    for needle in anchor_needles:
        for index, page_text in enumerate(pages):
            if needle in page_text:
                return index + 1
    return None


def extract_paragraph(
    content: str | None,
    anchor: str = "",
    excerpt: str = "",
) -> tuple[str | None, int | None, int]:
    """从课件原文中取出摘录对应的完整段落。

    返回 (段落原文, 段落在所属章节内的序号 1-based, 所属章节段落总数)。
    先按摘录前几个归一化前缀匹配正文段落，失败时回退到 anchor 标题下
    的第一段；matched 段落保持原文（含列表/多行格式），不做改写。
    """
    if not content or not content.strip():
        return None, None, 0
    text = str(content).replace("\r\n", "\n").replace("\r", "\n")
    blocks = [b.strip() for b in re.split(r"\n\s*\n", text) if b.strip()]
    entries: list[tuple[str, str]] = []
    heading = ""
    for block in blocks:
        if _heading_block(block):
            heading = block
            continue
        entries.append((block, heading))
    if not entries:
        return None, None, 0

    probes = _excerpt_probes(excerpt, anchor)
    chosen: tuple[str, str] | None = None
    best_score = 0
    for block, block_heading in entries:
        normalized = _normalize(block)
        for probe in probes:
            if probe in normalized and len(probe) > best_score:
                chosen = (block, block_heading)
                best_score = len(probe)
                break

    if chosen is None:
        anchor_norms = [
            _normalize(c) for c in anchor_candidates(anchor) if _normalize(c)
        ]
        for block, block_heading in entries:
            norm_heading = _normalize(block_heading)
            if anchor_norms and any(n in norm_heading for n in anchor_norms):
                chosen = (block, block_heading)
                break
    if chosen is None:
        # 摘录与 anchor 都无法在原文中命中时，不猜测段落，避免把无关内容当成溯源原文。
        return None, None, 0

    section_entries = [item for item in entries if item[1] == chosen[1]]
    index = section_entries.index(chosen) + 1
    return chosen[0], index, len(section_entries)
