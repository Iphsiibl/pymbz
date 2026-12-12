"""Markdown 课件切块策略（domain 层，纯函数，无外部依赖）。

提供 4 种可对比的切块方案，供召回率评测选出最优：
- by_heading       : 按 Markdown 标题切块，标题即 anchor（TA-01 原始口径）
- fixed_size       : 固定字符长度 + 重叠滑窗
- heading_fixed    : 先按标题切，超长块再按固定长度二次切（混合）
- paragraph        : 按空行段落聚合到目标长度

每个切块产出 Chunk，携带溯源字段（doc_id / anchor / title），代码块不被切断。
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Literal

StrategyName = Literal["by_heading", "fixed_size", "heading_fixed", "paragraph"]

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
_FENCE_RE = re.compile(r"^\s*(```|~~~)")
# 代码残留行即便写成 '# xxx' 也不是标题（如 '# {'、'# data = ['）
_INVALID_HEADING_RE = re.compile(r"^[\{\}\[\]\(\)#=`~\\|/>+\-]+$")
_CODE_HEADING_RE = re.compile(
    r"=|\bdef\b|\bclass\b|\bimport\b|client\.|print\(|\{|\}|\[|\]"
)


def _valid_heading(title: str) -> bool:
    t = title.strip()
    if not t or _INVALID_HEADING_RE.match(t):
        return False
    if _CODE_HEADING_RE.search(t):
        return False
    return True


@dataclass(frozen=True)
class Chunk:
    """一个可检索的文本块，含溯源信息。

    chunk_id  : 全局唯一（doc_id + 序号）
    doc_id    : 来源文档（md 文件名，不含扩展名）
    title     : 所属标题
    anchor    : 溯源锚点（原始标题行，能在 md 中定位）
    content   : 块正文（含标题，便于 Embedding 语义完整）
    strategy  : 产生该块的策略名
    """

    chunk_id: str
    doc_id: str
    title: str
    anchor: str
    content: str
    strategy: str


def _split_sections(md: str) -> list[tuple[str, str, list[str]]]:
    """按标题切分，返回 [(anchor, title, body_lines), ...]。代码块内的 # 不当标题。"""
    sections: list[tuple[str, str, list[str]]] = []
    anchor, title = "文档开头", "文档开头"
    buf: list[str] = []
    in_fence = False

    for line in md.splitlines():
        if _FENCE_RE.match(line):
            in_fence = not in_fence
            buf.append(line)
            continue
        m = _HEADING_RE.match(line) if not in_fence else None
        if m and _valid_heading(m.group(2)):
            if buf:
                sections.append((anchor, title, buf))
                buf = []
            anchor = line.rstrip()
            title = m.group(2).strip()
            continue
        buf.append(line)
    if buf:
        sections.append((anchor, title, buf))
    return sections


def _body_text(lines: list[str]) -> str:
    return "\n".join(x for x in lines if x.strip()).strip()


def _make_chunk(doc_id: str, idx: int, anchor: str, title: str,
                body: str, strategy: str) -> Chunk:
    # 块内容带上标题，Embedding 语义更完整；anchor 单独保留用于溯源
    head = f"{title}\n" if title and title != "文档开头" else ""
    return Chunk(
        chunk_id=f"{doc_id}::{idx:04d}",
        doc_id=doc_id,
        title=title,
        anchor=anchor,
        content=(head + body).strip(),
        strategy=strategy,
    )


def _window_split(text: str, size: int, overlap: int) -> list[str]:
    """固定长度滑窗切分，尽量在句末断句，代码块不切断。"""
    if len(text) <= size:
        return [text] if text.strip() else []
    out: list[str] = []
    step = max(size - overlap, 1)
    start = 0
    in_fence = False
    while start < len(text):
        end = min(start + size, len(text))
        seg = text[start:end]
        # 代码块未闭合则回退到围栏前，避免切断
        fences = [i for i, l in enumerate(seg.splitlines()) if _FENCE_RE.match(l)]
        if len(fences) % 2 == 1:
            lines = seg.splitlines()
            last = max(i for i, l in enumerate(lines) if _FENCE_RE.match(l))
            seg = "\n".join(lines[:last])
        if end < len(text) and seg:
            # 在末段找句末标点回退
            cut = -1
            for punct in ("。", "！", "？", "；", "\n"):
                p = seg.rfind(punct)
                if p > size * 0.5:
                    cut = p + 1
                    break
            if cut > 0:
                out.append(seg[:cut].strip())
                start = start + cut
                continue
        if seg.strip():
            out.append(seg.strip())
        if end >= len(text):
            break
        start += step
    return [s for s in out if s]


def chunk_document(md: str, doc_id: str, strategy: StrategyName,
                   chunk_size: int = 500, overlap: int = 80) -> list[Chunk]:
    """对单个 md 文本按指定策略切块。"""
    sections = _split_sections(md)
    chunks: list[Chunk] = []
    idx = 0

    if strategy == "by_heading":
        for anchor, title, lines in sections:
            body = _body_text(lines)
            if body:
                chunks.append(_make_chunk(doc_id, idx, anchor, title, body, strategy))
                idx += 1

    elif strategy == "fixed_size":
        whole = "\n".join(_body_text(lines) for _, _, lines in sections if _body_text(lines))
        # 溯源：固定长度块记录其起点所在标题
        headings = [(sum(len(_body_text(l)) for _, _, l in sections[:i]), a, t)
                    for i, (a, t, l) in enumerate(sections)]
        offset = 0
        for seg in _window_split(whole, chunk_size, overlap):
            a, t = "文档开头", "文档开头"
            for pos, ha, ht in headings:
                if pos <= offset:
                    a, t = ha, ht
            chunks.append(_make_chunk(doc_id, idx, a, t, seg, strategy))
            idx += 1
            offset += len(seg)

    elif strategy == "heading_fixed":
        for anchor, title, lines in sections:
            body = _body_text(lines)
            if not body:
                continue
            if len(body) <= chunk_size:
                chunks.append(_make_chunk(doc_id, idx, anchor, title, body, strategy))
                idx += 1
            else:
                for seg in _window_split(body, chunk_size, overlap):
                    chunks.append(_make_chunk(doc_id, idx, anchor, title, seg, strategy))
                    idx += 1

    elif strategy == "paragraph":
        for anchor, title, lines in sections:
            paras = [p.strip() for p in "\n".join(lines).split("\n\n") if p.strip()]
            buf: list[str] = []
            for para in paras:
                if buf and len("\n\n".join(buf)) + len(para) > chunk_size:
                    chunks.append(_make_chunk(doc_id, idx, anchor, title, "\n\n".join(buf), strategy))
                    idx += 1
                    buf = []
                if len(para) > chunk_size:
                    for seg in _window_split(para, chunk_size, overlap):
                        chunks.append(_make_chunk(doc_id, idx, anchor, title, seg, strategy))
                        idx += 1
                else:
                    buf.append(para)
            if buf:
                chunks.append(_make_chunk(doc_id, idx, anchor, title, "\n\n".join(buf), strategy))
                idx += 1
    else:
        raise ValueError(f"未知切块策略: {strategy}")

    return chunks


def chunk_corpus(docs: dict[str, str], strategy: StrategyName,
                 chunk_size: int = 500, overlap: int = 80) -> list[Chunk]:
    """对多文档语料切块。docs: {doc_id: md_text}。"""
    out: list[Chunk] = []
    for doc_id, md in docs.items():
        out.extend(chunk_document(md, doc_id, strategy, chunk_size, overlap))
    return out


ALL_STRATEGIES: tuple[StrategyName, ...] = (
    "by_heading", "fixed_size", "heading_fixed", "paragraph",
)
