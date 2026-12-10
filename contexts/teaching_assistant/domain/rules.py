"""领域规则：溯源组装与"不编造"口径（纯函数）。"""
from __future__ import annotations

from contexts.teaching_assistant.domain.models import RetrievalHit, SourceRef

NO_EVIDENCE_ANSWER = (
    "抱歉，我在课件里没有找到能支撑回答这段问题的内容，"
    "因此不做臆测。你可以换个说法，或补充更多上下文再问我。"
)
LOW_CONFIDENCE_PREFIX = "以下内容依据课件整理，但相关度较低，仅供参考：\n\n"


def build_sources(hits: list[RetrievalHit], excerpt_limit: int = 200) -> list[SourceRef]:
    """从命中块组装溯源引用；excerpt 按可配置长度截断。"""
    out: list[SourceRef] = []
    for h in hits:
        excerpt = " ".join(h.content.split())
        if len(excerpt) > excerpt_limit:
            excerpt = excerpt[:excerpt_limit].rstrip() + "…"
        out.append(SourceRef(
            chapter_id=h.doc_id,
            chapter_title=h.title,
            video_id=h.doc_id,  # 课件 md 源自 chapter/video.content_md，doc_id 即来源标识
            anchor=h.anchor,
            excerpt=excerpt,
            score=round(h.score, 4),
        ))
    return out
