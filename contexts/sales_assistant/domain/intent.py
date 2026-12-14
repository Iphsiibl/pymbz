"""意图识别与分类引导状态机（SA-01）。

业务口径（需求书 FR-001 :347-350、决策 D-14）：
- 一级分类固定四个，二级分类来自课程表去重；
- 模糊意向**主动追问澄清**，不瞎猜（:350、:664）；
- 用户不确定时引导直接找老师咨询；
- 已选的一级/二级可跨轮保持（多轮记忆由 application 用 MemoryPort 提供历史）。

本模块是纯函数：不查库、不调 LLM，输入文本 + 上一轮状态 + 分类树，输出本轮 Intent。
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from contexts.sales_assistant.domain.value_objects import (
    LEVEL1_CATEGORIES,
    CategoryTree,
    GuidanceAction,
    Intent,
    IntentKind,
)
from shared.common.util.string_util import normalize_text

# 一级分类的口语别名。刻意保持"无歧义"：
# Python / 编程 同时可能指向人工智能与后端，**不映射**，交给追问（FR-001 :350 不瞎猜）。
_LEVEL1_ALIASES: dict[str, tuple[str, ...]] = {
    "人工智能": ("人工智能", "机器学习", "深度学习", "大模型", "算法", "AI"),
    "前端开发": ("前端", "HTML", "CSS", "JavaScript", "Vue", "React", "小程序"),
    "后端开发": ("后端", "服务端", "接口开发", "Java", "Spring", "Go"),
    "数据库开发": ("数据库", "MySQL", "SQL", "DBA", "Oracle"),
}

# 二级分类的口语别名/简称/语义描述。key 是 course.subject_level2 去重后的完整名。
# 覆盖现有全部二级名；数据新增二级名不在表里时，仍有「反向包含」兜底（见 _level2_candidates）。
# 别名只用来认二级，不映射一级——一级仍由 _LEVEL1_ALIASES 判定，避免跨方向误判。
_LEVEL2_ALIASES: dict[str, tuple[str, ...]] = {
    # 人工智能
    "机器学习": ("传统机器学习", "经典机器学习", "传统算法"),
    "大模型算法开发岗": (
        "算法", "算法开发", "算法岗", "大模型算法", "底层算法", "算法底层",
        "算法研究", "深入研究", "底层研究", "底层", "搞算法",
    ),
    "大模型应用开发岗": (
        "应用", "应用开发", "应用岗", "大模型应用", "应用落地", "落地",
        "业务落地", "应用方向", "做应用",
    ),
    # 前端开发
    "JavaScript": ("JS", "js开发", "原生js"),
    "jquery": ("JQ", "jQuery", "jq开发"),
    # 后端开发
    "JavaEE": ("Java EE", "J2EE", "企业级Java", "企业开发"),
    "Java基础": ("Java SE", "JavaSE", "基础Java", "java基础"),
    "作业讲解": ("作业", "课后作业"),
    "实战项目": ("实战", "项目实战", "做项目", "练手项目"),
    "操作系统与架构设计": ("架构", "操作系统", "系统架构", "底层架构", "系统设计"),
    "框架技术": ("框架", "Spring", "SpringBoot", "Spring Boot", "SSM", "springboot开发"),
    # 数据库开发
    "数据库与JDBC": ("JDBC", "数据库连接", "数据库开发", "jdbc开发"),
}

# 用户表达"拿不定主意" → 引导找老师（FR-001 :347）
_UNCERTAIN_WORDS: tuple[str, ...] = (
    "不确定",
    "不知道",
    "不清楚",
    "没想好",
    "随便",
    "都行",
    "都可以",
    "看你的",
    "你推荐",
)

# 报名与就业咨询（FR-003）
_ENROLLMENT_WORDS: tuple[str, ...] = (
    "报名",
    "入学",
    "就业",
    "找工作",
    "包分配",
    "学费",
    "价格",
    "多少钱",
    "优惠",
    "分期",
    "证书",
    "试听",
)

# 用户在回答"要不要了解这一块"时的肯定表态（**整句相等**才算，避免"可以试听吗"被当成确认）
_CONFIRM_WORDS: frozenset[str] = frozenset(
    {
        "好",
        "好的",
        "好呀",
        "好滴",
        "行",
        "可以",
        "对",
        "对的",
        "是的",
        "是",
        "嗯",
        "嗯嗯",
        "确定",
        "就这个",
        "这个",
        "就它",
        "要",
        "想",
        "了解",
        "想了解",
        "想了解下",
        "继续",
        "说说",
        "看看",
        "没问题",
    }
)

# 学习咨询（FR-004）
_STUDY_WORDS: tuple[str, ...] = (
    "自学",
    "学习周期",
    "学多久",
    "多久能",
    "零基础",
    "能学会",
    "难不难",
    "周末",
    "时间安排",
    "上班族",
)


def _contains(text: str, word: str) -> bool:
    """中文按子串匹配；英文按单词边界匹配，避免 go 命中 django、sql 命中 mysql。"""
    if word.isascii():
        pattern = rf"(?<![a-z0-9]){re.escape(word)}(?![a-z0-9])"
        return re.search(pattern, text) is not None
    return word in text


def _match_level1(text: str) -> str | None:
    """命中唯一一个一级分类才返回；命中多个视为歧义，交给追问。"""
    hits = [
        level1
        for level1 in LEVEL1_CATEGORIES
        if any(_contains(text, alias.casefold()) for alias in _LEVEL1_ALIASES[level1])
    ]
    return hits[0] if len(hits) == 1 else None


def _match_level2(
    text: str, level1: str | None, tree: CategoryTree
) -> tuple[str, str] | None:
    """返回 (一级, 二级)；命中多个不同二级时返回 None 交由上层追问（不瞎猜）。

    匹配分层（先命中即停，保证强信号优先）：
    1. 完整二级名包含在用户话里——最可靠；
    2. 语义别名整词命中——覆盖「算法开发」「底层算法研究」这类简称/描述；
    3. 反向包含：用户话是完整二级名的一段（如「应用」⊂「大模型应用开发岗」）。

    歧义处理（决策 A+B）：
    - 已定一级：候选收敛到该一级下再匹配（level1 不为空时 candidates 已收敛）；
    - 仍命中多个**不同**二级 → 返回 None，让状态机追问，不按长度硬猜。
    """
    candidates = (
        [(level1, option) for option in tree.level2_options(level1)]
        if level1
        else list(tree.all_level2())
    )

    # 第 1 层：完整名包含
    exact = [(l1, option) for l1, option in candidates if _contains(text, option.casefold())]
    if exact:
        exact.sort(key=lambda pair: len(pair[1]), reverse=True)
        # 同一二级被多个一级反查到时保留最长名；不同二级并列则视为歧义
        if len({option for _, option in exact}) == 1:
            return exact[0]
        return None

    # 第 2 层：语义别名整词命中
    aliased = [
        (l1, option)
        for l1, option in candidates
        if any(_contains(text, alias.casefold()) for alias in _LEVEL2_ALIASES.get(option, ()))
    ]
    if aliased:
        if len({option for _, option in aliased}) == 1:
            return aliased[0]
        return None

    # 第 3 层：反向包含（用户话是二级名的一段）。太短的字（如「的」「学」）不算信号。
    if len(text) < 2:
        return None
    reverse = [
        (l1, option)
        for l1, option in candidates
        if _contains(option.casefold(), text) and not _contains(text, option.casefold())
    ]
    if len({option for _, option in reverse}) == 1:
        return reverse[0] if reverse else None
    return None


def _match_faq(text: str) -> IntentKind | None:
    if any(word in text for word in _ENROLLMENT_WORDS):
        return IntentKind.ENROLLMENT
    if any(word in text for word in _STUDY_WORDS):
        return IntentKind.STUDY
    return None


def _is_uncertain(text: str) -> bool:
    return any(word in text for word in _UNCERTAIN_WORDS)


def _is_confirm(text: str) -> bool:
    """整句等于肯定词才算确认（去标点后比较），避免把"可以试听吗"当确认。"""
    key = re.sub(r"[^\w\u4e00-\u9fff]+", "", text)
    return key in _CONFIRM_WORDS


def detect_intent(
    message: str,
    *,
    previous: Intent | None = None,
    tree: CategoryTree | None = None,
) -> Intent:
    """判定本轮意向状态。

    优先级：二级分类命中 > FAQ 关键词 > 不确定 > 沿用上一轮 > 一级分类 > 追问。
    """
    prev = previous or Intent()
    category_tree = tree or CategoryTree()
    text = normalize_text(message).casefold()

    matched_level1 = _match_level1(text)
    level1 = matched_level1 or prev.level1

    matched_level2 = _match_level2(text, level1, category_tree)
    if matched_level2 is not None:
        hit_level1, hit_level2 = matched_level2
        return Intent(
            level1=hit_level1 or level1,
            level2=hit_level2,
            kind=IntentKind.COURSE_INTRO,
            action=GuidanceAction.RECOMMEND,
        )

    faq = _match_faq(text)
    if faq is not None:
        return Intent(
            level1=level1,
            level2=prev.level2 if level1 == prev.level1 else None,
            kind=faq,
            action=GuidanceAction.ANSWER_FAQ,
        )

    if _is_uncertain(text):
        # 还没选一级：先把四个方向摆出来追问，不要一上来就推给老师（FR-001 :350）
        if not level1:
            return Intent(
                level1=None,
                level2=None,
                kind=IntentKind.UNCLEAR,
                action=GuidanceAction.ASK_LEVEL1,
            )
        return Intent(
            level1=level1,
            level2=None,
            kind=IntentKind.CATEGORY_GUIDE,
            action=GuidanceAction.ASK_TEACHER,
        )

    # 上一轮在问"要不要了解这块"，用户答"就这个 / 了解 / 对" → 落实唯一选项，别停在追问里
    confirming = _is_confirm(text)
    if confirming and prev.level1 and prev.action in (
        GuidanceAction.ASK_LEVEL1,
        GuidanceAction.ASK_LEVEL2,
        GuidanceAction.CLARIFY,
    ):
        options = category_tree.level2_options(prev.level1)
        if len(options) == 1:
            return Intent(
                level1=prev.level1,
                level2=options[0],
                kind=IntentKind.COURSE_INTRO,
                action=GuidanceAction.RECOMMEND,
            )

    # 多轮记忆：本轮没给新信息时沿用上一轮已选的一级 + 二级
    if level1 and level1 == prev.level1 and prev.level2:
        return Intent(
            level1=level1,
            level2=prev.level2,
            kind=IntentKind.COURSE_INTRO,
            action=GuidanceAction.RECOMMEND,
        )

    if level1:
        options = category_tree.level2_options(level1)
        if not options:
            # 该方向没有任何课程 → 如实告知 + 引导留资（ACC-014 :1141）
            return Intent(
                level1=level1,
                level2=None,
                kind=IntentKind.CATEGORY_GUIDE,
                action=GuidanceAction.NO_MATCH,
            )
        if len(options) == 1 and matched_level1 and prev.level1 == level1 and prev.action in (
            GuidanceAction.ASK_LEVEL2,
            GuidanceAction.CLARIFY,
        ):
            # 该方向只有这一个细分、用户又明确说了这个方向 → 直接给课程，不再复读追问
            return Intent(
                level1=level1,
                level2=options[0],
                kind=IntentKind.COURSE_INTRO,
                action=GuidanceAction.RECOMMEND,
            )
        if not matched_level1 and prev.action in (
            GuidanceAction.ASK_LEVEL1,
            GuidanceAction.ASK_LEVEL2,
            GuidanceAction.CLARIFY,
        ):
            # 这句没给出方向、细分或咨询意图（如"手机壳"）→ 换个说法确认，别把上一句原样复读
            return Intent(
                level1=level1,
                level2=None,
                kind=IntentKind.UNCLEAR,
                action=GuidanceAction.CLARIFY,
            )
        return Intent(
            level1=level1,
            level2=None,
            kind=IntentKind.CATEGORY_GUIDE,
            action=GuidanceAction.ASK_LEVEL2,
        )

    return Intent(
        level1=None,
        level2=None,
        kind=IntentKind.UNCLEAR,
        action=GuidanceAction.ASK_LEVEL1,
    )


def detect_intent_from_history(
    messages: Sequence[str],
    *,
    tree: CategoryTree | None = None,
) -> Intent:
    """按时间顺序重放用户消息，还原跨轮状态（多轮记忆，FR-001 :350）。

    application 层把 MemoryPort.history() 里的 user 消息传进来，
    避免为了记住一级/二级再造一份状态存储。
    """
    intent = Intent()
    for message in messages:
        intent = detect_intent(message, previous=intent, tree=tree)
    return intent
