"""领域规则：溯源组装、实时查询守卫与"不编造"口径（纯函数）。"""
from __future__ import annotations

import re
from dataclasses import replace

from contexts.teaching_assistant.domain.models import RetrievalHit, SourceRef

NO_EVIDENCE_ANSWER = (
    "抱歉，我在课件里没有找到能支撑回答这段问题的内容，"
    "因此不做臆测。你可以换个说法，或补充更多上下文再问我。"
)
# 实时信息类问题（天气/股价/时间等）：课件只讲"如何调用工具"的原理，
# 并不含真实实时数据；这类问题不在助教答疑范围，必须如实告知，不得编造数值。
OUT_OF_SCOPE_ANSWER = (
    "你问的是实时信息查询，不在课程助教答疑范围内。"
    "课件里只是用天气等作为「如何调用工具」的举例，并不包含真实、实时的天气数据，"
    "我也无法据此推断出今天的温度或降水概率。请改问课件中讲解的知识点。"
)
LOW_CONFIDENCE_PREFIX = "以下内容依据课件整理，但相关度较低，仅供参考：\n\n"

# 实时数据主题词 + 索要当下的时间词，二者同时命中才算超范围；
# 像"课件里 Agent 是怎么查天气的"这种元问题不命中，仍可正常答疑。
_REALTIME_TOPICS = (
    "天气", "气温", "温度", "降水", "下雨", "股市", "股价", "股票行情",
    "汇率", "油价", "彩票", "比分", "实时新闻", "今日新闻",
)
_NOW_WORDS = (
    "今天", "今日", "现在", "此刻", "当前", "实时",
    "刚才", "目前", "这会儿", "明天", "本周", "这周",
)
_META_WORDS = (
    "课件", "文档", "举例", "例子", "讲解", "怎么查",
    "如何查", "工具调用", "是不是", "什么是",
)


def is_out_of_scope(question: str) -> bool:
    """识别"索要实时数据"的问题（如今天北京天气怎么样）。

    只有同时出现实时主题词与当下时间词、且不是在问课件本身如何讲解时，
    才判定为超出答疑范围，避免误伤"课件里 Agent 如何查天气"这类问题。
    """
    q = (question or "").strip()
    if not q:
        return False
    if any(w in q for w in _META_WORDS):
        return False
    return any(t in q for t in _REALTIME_TOPICS) and any(n in q for n in _NOW_WORDS)


def _query_terms(question: str) -> tuple[str, ...]:
    """提取问题里的核心词，供词面命中重排使用。

    "什么是 X" / "X 是什么" / "X 有几种形式" 这类短问句，Embedding 往往只给 0.3~0.4 分，
    但课件里 X 就写在标题上。这里只提取明确的核心词（中文取问句里的 X，英文取整词），
    不对连续中文做不可靠的分词，避免把"向量检索的原理是什么"整串当成一个词。
    """
    q = (question or "").strip()
    focused = ""
    for pattern in (
        r"什么是\s*([\w\u4e00-\u9fff-]+)",
        r"([\w\u4e00-\u9fff-]+)\s*是什么",
        r"(?:解释|介绍|说明|讲讲|说一下)\s*(?:一下)?\s*([\w\u4e00-\u9fff-]+)",
        r"([\w\u4e00-\u9fff-]+)\s*的(?:含义|意思|定义)",
        r"([\w\u4e00-\u9fff-]{2,12}?)\s*(?:有哪几种|有几种|有哪些|有哪类|有哪种)",
        r"([\w\u4e00-\u9fff-]{2,12}?)\s*的(?:分类|形式|类型|种类|方法|方式)",
    ):
        match = re.search(pattern, q)
        if match:
            focused = match.group(1).split("的")[0].strip("-_")
            break
    if len(focused) < 2 or focused in _META_WORDS:
        focused = ""

    terms: list[str] = []
    if focused:
        terms.append(focused)

    # 对比句式："父子切片和标题切片有什么区别" / "A 与 B 的差异" 取共同后缀
    # （如 父子切片/标题切片 → 切片）作主词，A、B 作次级词，避免整串当一词。
    pair = re.search(
        r"([\u4e00-\u9fff]{2,10}(?:切片|检索|模型|方法|方式|类型|库))\s*(?:和|与|跟|、)\s*"
        r"([\u4e00-\u9fff]{2,10}(?:切片|检索|模型|方法|方式|类型|库))\s*"
        r"(?:有什么|有哪些|有何|的)?\s*(?:区别|差异|不同|分别)",
        q,
    )
    if pair:
        left, right = pair.group(1), pair.group(2)
        common = ""
        for size in range(1, min(len(left), len(right)) + 1):
            if left[-size:] == right[-size:]:
                common = left[-size:]
            else:
                break
        for term in (common, left, right):
            if len(term) >= 2 and term not in terms and term not in _META_WORDS:
                terms.append(term)

    for word in re.findall(r"[A-Za-z][A-Za-z0-9_-]{1,}", q):
        if word not in terms:
            terms.append(word)
    return tuple(terms[:4])


_VERB_PREFIXES = ("购买", "申请", "注册", "了解", "学习", "查看", "买")


def focused_topic(question: str) -> str:
    """提取完整问句的主题词，供短追问补上下文使用。

    例如「购买域名的方式和流程是什么」→「域名」；「什么是切片」→「切片」。
    """
    terms = _query_terms(question)
    if not terms:
        return ""
    topic = terms[0]
    for prefix in _VERB_PREFIXES:
        if topic.startswith(prefix) and len(topic) > len(prefix) + 1:
            return topic[len(prefix):]
    return topic


_FOLLOWUP_HINTS = (
    "哪里", "哪儿", "在哪", "怎么", "如何", "哪个", "哪种",
    "为什么", "那", "它", "这个", "那个",
)


def is_context_followup(question: str) -> bool:
    """判断是否为省略主语的短追问（如「在哪里购买」）。

    这类问题单独检索会丢失上一轮的主题（例如「购买域名的方式和流程是什么」），
    需要在检索前把上一轮问题作为上下文拼回去；展示与落库仍用用户原文。
    """
    q = re.sub(r"[\s?？!！。,.，、]", "", question or "")
    if not q or len(q) > 12:
        return False
    if _query_terms(question):
        return False
    return any(w in q for w in _FOLLOWUP_HINTS)


# ---------- 话题相关性（防止跨话题借上下文串台） ----------
# 首轮无依据时借上一轮主题词重试，前提是两轮确实是同一话题。
# 若用户在同一个 conversation 里突然换了话题（如在"域名怎么购买"会话里问
# "雷欧是谁"），把上一轮问题拼进来会召回到旧话题的段落，导致 LLM 一本正经
# 地答非所问。用字符指纹（英文整词 + 中文 bigram，剔除疑问虚词）判断是否同话题。
_FILLER_BIGRAMS = frozenset({
    "什么", "么是", "是什", "怎么", "如何", "为何", "为什", "哪些", "哪几",
    "哪个", "哪里", "哪儿", "多少", "是否", "是谁", "怎样", "这么",
    "那么", "这个", "那个", "它们", "我们", "你们", "他们", "能否", "可以",
    "一下", "请问", "告诉", "说说", "讲讲", "介绍", "解释", "分别", "之间",
})


def _topic_fingerprint(text: str) -> frozenset[str]:
    """提取话题指纹：英文整词 + 中文/混合 bigram，剔除疑问虚词。"""
    raw = (text or "").strip()
    compact = re.sub(r"[^\w\u4e00-\u9fff]", "", raw)
    fp = {compact[i:i + 2] for i in range(len(compact) - 1)}
    fp -= _FILLER_BIGRAMS
    for word in re.findall(r"[A-Za-z][A-Za-z0-9_-]{1,}", raw):
        fp.add(word.lower())
    return frozenset(fp)


def is_same_topic(previous: str, question: str) -> bool:
    """两轮是否同一话题：话题指纹有交集才算。

    - "域名怎么购买" vs "雷欧是谁" → False（换话题，不借上下文）
    - "RAG的流程是什么" vs "流程图是什么" → True（追问同一事物）
    - "购买域名的方式和流程是什么" vs "在哪里购买" → True（省略主语追问）
    """
    a, b = _topic_fingerprint(previous), _topic_fingerprint(question)
    return bool(a) and bool(b) and bool(a & b)


def rerank_hits(
    hits: list[RetrievalHit], question: str, *, top_k: int, min_score: float
) -> list[RetrievalHit]:
    """用词面命中给向量召回结果重排，再按 min_score / top_k 收口。

    权重刻意保守：标题命中 +0.35、正文命中 +0.20；只调整排序，不新增内容。
    这样"课件里没有的内容"仍会被 min_score 挡住，不会变成编造依据。
    """
    terms = _query_terms(question)
    scored: list[RetrievalHit] = []
    for hit in hits:
        score = hit.score
        if terms:
            primary = terms[0]
            if primary in hit.anchor:
                score += 0.35
            elif primary in hit.content:
                score += 0.20
            for term in terms[1:]:
                if term in hit.anchor:
                    score += 0.08
                elif term in hit.content:
                    score += 0.04
        score = min(score, 1.0)
        if score >= min_score:
            scored.append(replace(hit, score=round(score, 6)))
    scored.sort(key=lambda item: item.score, reverse=True)
    return scored[:top_k]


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
            doc_title=h.doc_id,  # 文献名：file 来源下 doc_id 即 md 文件名（去扩展名）
        ))
    return out


# ---------- 多跳检索（query-driven multi-hop） ----------
# 多跳适用于答案分散在多个段落、需要串联 A→B 链式知识的问题。
# 单跳只按原问题检索，遇到"为什么/分别/区别"这类问题往往只命中入口段落，
# 真正答案在关联段落里。多跳先从第一跳结果里发现桥接词，再检索一次。
_MULTIHOP_SIGNALS = (
    "为什么", "为何", "原因", "导致", "带来", "影响",
    "分别", "各自", "区别", "不同", "对比", "比较", "两者",
    "那么", "然后", "接下来", "不仅", "而且", "并且",
)
_BRIDGE_STOPWORDS = frozenset({
    "课件", "文档", "内容", "问题", "回答", "什么", "一个", "这个", "那个",
    "可以", "使用", "通过", "进行", "如何", "为什么", "哪些", "怎么",
    "是否", "以及", "并且", "但是", "因为", "所以", "部分",
})


def needs_multihop(question: str) -> bool:
    """判断问题是否需要多跳检索。

    命中因果 / 对比 / 递进信号，或含多个子问题（多个问号）时为 True。
    "X 有哪些类型"这类单跳可答的问法刻意不触发，避免无谓的二次检索。
    """
    q = (question or "").strip()
    if not q:
        return False
    if any(sig in q for sig in _MULTIHOP_SIGNALS):
        return True
    return q.count("?") + q.count("？") >= 2


def extract_bridge_terms(question: str, hits: list[RetrievalHit],
                         max_terms: int = 3) -> tuple[str, ...]:
    """从第一跳命中块里提取桥接词，作为第二跳检索线索。

    桥接词 = 出现在多个命中块里、但原问题没提到的实体/术语。
    用「跨块出现次数（doc frequency）」排序，避免单块高频噪声词；
    中文不做连续分词，只取标题/书名号/英文整词这类可靠单元。
    """
    q = question or ""
    candidates: dict[str, set[str]] = {}
    for h in hits:
        units: list[str] = []
        for title in (h.title, h.anchor):
            clean = re.sub(r"^#{1,6}\s*", "", title or "")
            clean = re.sub(r"^\d+(?:\.\d+)*\.?\s*", "", clean)
            units.extend(
                part for part in re.split(r"[\s,，。、:：/|（）()《》\[\]【】-]+", clean)
                if 2 <= len(part) <= 12
            )
        units.extend(re.findall(r"[A-Za-z][A-Za-z0-9_-]{1,}", h.content or ""))
        units.extend(re.findall(r"《([^》]{2,20})》", h.content or ""))
        for unit in units:
            term = unit.strip("-_ ")
            if (len(term) < 2 or term in q or term.isdigit()
                    or term in _META_WORDS or term in _BRIDGE_STOPWORDS):
                continue
            candidates.setdefault(term, set()).add(h.chunk_id)
    ranked = sorted(candidates.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    return tuple(term for term, _ in ranked[:max_terms])


def merge_hits(*groups: list[RetrievalHit]) -> list[RetrievalHit]:
    """合并多跳命中：按 chunk_id 去重，score 取各跳最大值，按分数降序。"""
    best: dict[str, RetrievalHit] = {}
    for group in groups:
        for hit in group:
            prev = best.get(hit.chunk_id)
            if prev is None or hit.score > prev.score:
                best[hit.chunk_id] = hit
    return sorted(best.values(), key=lambda h: h.score, reverse=True)
