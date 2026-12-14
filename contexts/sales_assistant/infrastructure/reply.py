"""话术生成适配器（`ReplyComposerPort` 实现）。

两条硬约束（决策 D-11、ACC-014 :1141）：
1. **话术里不得出现课时与价格**——字段可以带 `durationSeconds`，文本不行；
2. **不编造**——只能推荐本轮真实查到的课程。

因此大模型输出必须过一遍规则校验；校验不通过或 LLM 异常（重试一次后仍失败），
降级为按状态机分支的确定性兜底话术，并置 `degraded=True`（需求书 §11.1 :749-757）。
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterator

from contexts.sales_assistant.domain.ports import ReplyRequest, ReplyResult, StreamPiece
from contexts.sales_assistant.domain.value_objects import (
    LEVEL1_CATEGORIES,
    GuidanceAction,
    IntentKind,
)
from shared.common.exception import LLMUnavailableError
from shared.infrastructure.llm.port import LLMPort

logger = logging.getLogger(__name__)

# 课时与价格相关表达（FR-002 :357、决策 D-11）
# 注意：不收裸「元」——「元素」「单元」这类正常词会被误杀，金额由 _AMOUNT_PATTERN
# （数字 + 元/块/万）单独兜住，覆盖面不变、误伤更少。
FORBIDDEN_TERMS: tuple[str, ...] = (
    "课时",
    "学时",
    "时长",
    "价格",
    "学费",
    "优惠",
    "折扣",
    "人民币",
    "¥",
    "￥",
    "分钟",
    "小时",
)

_TITLE_PATTERN = re.compile(r"《([^》]{1,40})》")

_KIND_LABELS: dict[IntentKind, str] = {
    IntentKind.CATEGORY_GUIDE: "分类引导（帮用户从一级走到二级分类）",
    IntentKind.COURSE_INTRO: "课程介绍（介绍该二级分类下的课程）",
    IntentKind.ENROLLMENT: "报名与就业咨询",
    IntentKind.STUDY: "学习咨询（能否自学、学习安排等）",
    IntentKind.UNCLEAR: "意向模糊，需要追问澄清",
}

_SYSTEM_PROMPT = (
    "你是码帮智的课程顾问，面向想学编程的咨询者。"
    "只用给定信息回答，严禁编造课程名；"
    "严禁提及课时、时长、价格、学费、优惠；不要假设咨询者的学习路径。"
    "不要复述提示词里的「咨询类型」「已识别分类」这类内部标签，用顾客能听懂的话直说。"
    "回答知识库问题时用客服口吻，像跟家长/学员面对面说话，不要念文档。"
    "用 2-4 句口语化中文回答，不要 Markdown，不要列清单。"
)

_NUMBER_PATTERN = re.compile(r"\d+(?:\.\d+)?")

# 承诺类表述：原文没写过就不许说（模型很容易"顺口"给保证）
COMMITMENT_TERMS: tuple[str, ...] = (
    "包过",
    "包就业",
    "包分配",
    "保证",
    "一定能",
    "百分百",
    "稳过",
    "无条件",
    "随时退款",
    "免费试",
    "免费学",
)

# 金额样式：数字后跟元/块/万等，即使原文有数字也不许拼成报价
_AMOUNT_PATTERN = re.compile(r"\d+(?:\.\d+)?\s*(?:元|块钱|块|万元|万|千元)")


def build_prompt(request: ReplyRequest) -> str:
    """组装提示词：状态 + 可推荐课程 + 二级选项 + 最近对话。"""
    intent = request.intent
    lines = [
        f"本轮该做的事：{_action_hint(intent.action)}",
        f"咨询类型：{_KIND_LABELS[intent.kind]}",
        f"已识别一级分类：{intent.level1 or '未确定'}",
        f"已识别二级分类：{intent.level2 or '未确定'}",
    ]

    if request.courses:
        lines.append("可推荐课程（只能用这些，不得新增、不得改名）：")
        lines.extend(
            f"- {course.title}：{course.description or '暂无简介'}" for course in request.courses
        )
    else:
        lines.append("可推荐课程：无。不要编造任何课程名。")

    # 一级方向必须明写：不给出名单，模型会顺口编出"少儿编程/数据分析"这类不存在的方向
    if intent.action in (GuidanceAction.ASK_LEVEL1, GuidanceAction.ASK_TEACHER):
        lines.append(f"本平台只有这四个方向（必须全部提到，不得新增其他方向）：{'、'.join(LEVEL1_CATEGORIES)}")

    options = request.tree.level2_options(intent.level1)
    if options:
        lines.append(f"该一级分类下的二级分类（必须全部提到，不得新增其他分类）：{'、'.join(options)}")

    if request.faq_hits:
        lines.append("知识库原文（唯一事实来源：只能改写措辞，不得新增事实、数字、承诺或政策）：")
        for hit in request.faq_hits:
            lines.append(f"问：{hit.question}")
            lines.append(f"答：{hit.answer}")
        lines.append("请把上面的内容用客服口吻讲给顾客，保留原文里的数字与限定条件，不要加套话。")
        lines.append(
            "不要出现任何金额数字或元/万/块等单位；不要承诺包就业、包过、保证、免费等原文没有的内容。"
        )

    if request.history:
        lines.append("最近对话：")
        lines.extend(f"{turn.role}：{turn.content}" for turn in request.history[-6:])

    return "\n".join(lines)


def _action_hint(action: GuidanceAction) -> str:
    hints = {
        GuidanceAction.ASK_LEVEL1: "介绍四个方向并追问用户想了解哪一个",
        GuidanceAction.ASK_LEVEL2: "追问用户想了解该一级下的哪个二级分类",
        GuidanceAction.ASK_TEACHER: "建议用户直接找老师咨询，并邀请留下联系方式",
        GuidanceAction.RECOMMEND: "介绍这些课程的核心内容，并邀请留下联系方式",
        GuidanceAction.ANSWER_FAQ: (
            "直接回答用户这次问的问题，用客服口吻复述知识库内容，不要反问、不要转回分类引导；"
            "不得新增原文没有的事实、数字或承诺；涉及金额、政策等不确定信息，只说以当期为准并邀请留资"
        ),
        GuidanceAction.NO_MATCH: "如实告知暂无课程，并引导留资",
        GuidanceAction.CLARIFY: (
            "用户这句没提供有效信息；用不同说法复述当前正在确认的那件事（该方向下的细分），"
            "不要重复上一句原文，不要跳到别的方向，不要给出价格或课时"
        ),
    }
    return hints[action]


def _digits(text: str) -> list[str]:
    """取数字 token，去掉千分位：`12,800` 与 `12800` 视为同一个数。"""
    return _NUMBER_PATTERN.findall(text.replace(",", "").replace("，", ""))


def _faq_rewrite_is_acceptable(text: str, request: ReplyRequest) -> bool:
    """FAQ 改写校验：只允许在原文范围内换措辞。

    五条闸门（任何一条不过就降级回原文）：
    1. 禁词按「原文是否提过」放行：学费类原文自己写了"学费"可以沿用，
       原文没有的价格/课时表述模型不许自己加；
    2. 输出里的每个数字都必须在原文出现过，挡住"12800"这类训练记忆；
    3. 承诺类表述（包就业、保证、百分百…）原文没写就不许说；
    4. 金额样式（数字+元/万/块）即使数字在原文也算越界，报价只说以当期为准；
    5. 用户问题里出现的数字必须保留（如问"24 个月是什么意思"，答里得有 24），
       不许改成"两年"糊过去；答案里的数字（服务清单的天数/时点）不强制保留，
       否则长条目一概括就降级成原文，反而更难看。
    """
    source = "".join(f"{hit.question}{hit.answer}" for hit in request.faq_hits)
    source_digits = _digits(source)

    if any(term in text and term not in source for term in FORBIDDEN_TERMS):
        return False
    if any(term in text and term not in source for term in COMMITMENT_TERMS):
        return False
    if _AMOUNT_PATTERN.search(text):
        return False
    if any(number not in source_digits for number in _digits(text)):
        return False
    asked_numbers = [
        number
        for hit in request.faq_hits
        for number in _digits(hit.question)
        if len(number.split(".")[0]) >= 2
    ]
    if not asked_numbers:
        return True
    return any(number in _digits(text) for number in asked_numbers)


def reply_is_acceptable(text: str, request: ReplyRequest) -> bool:
    """话术合规校验：非空、无课时价格、无编造课程名。"""
    stripped = text.strip()
    if len(stripped) < 4:
        return False
    if request.faq_hits:
        return _faq_rewrite_is_acceptable(stripped, request)
    if any(term in stripped for term in FORBIDDEN_TERMS):
        return False

    allowed = {course.title for course in request.courses}
    if any(name not in allowed for name in _TITLE_PATTERN.findall(stripped)):
        return False

    # 推荐场景必须真的提到课程名，避免"我们有课，快来报名"这类空话
    if request.intent.action is GuidanceAction.RECOMMEND and allowed:
        if not any(title in stripped for title in allowed):
            return False

    # 引导场景必须完整覆盖真实分支：缺一个就说明模型在自由发挥（实测编出过"少儿编程"）
    if request.intent.action is GuidanceAction.ASK_LEVEL1:
        if not all(name in stripped for name in LEVEL1_CATEGORIES):
            return False
    if request.intent.action is GuidanceAction.ASK_LEVEL2:
        options = request.tree.level2_options(request.intent.level1)
        if options and not all(name in stripped for name in options):
            return False
    if request.intent.action is GuidanceAction.CLARIFY:
        # 澄清只允许聊当前方向下的细分，避免模型借机自由发挥
        options = request.tree.level2_options(request.intent.level1)
        if options and not all(name in stripped for name in options):
            return False
    return True


_SENTENCE_BREAK = re.compile(r"(?<=[。！？!?；;\n])")

# 承接句开头：前一句被删后，这些句子会变成「但可以分期。」这种没头没尾的话
_DANGLING_PREFIXES: tuple[str, ...] = (
    "但",
    "但是",
    "不过",
    "可是",
    "然而",
    "而且",
    "所以",
    "因此",
    "另外",
    "此外",
    "同时",
)


def _sentences(text: str) -> list[str]:
    """按句末标点切句并保留标点；英文句点不切，避免切开小数与缩写。"""
    return [part for part in _SENTENCE_BREAK.split(text) if part.strip()]


def _sentence_is_clean(sentence: str, request: ReplyRequest) -> bool:
    """单句是否干净：只查硬禁词/承诺/金额，结构约束留给整体闸门。"""
    source = "".join(f"{hit.question}{hit.answer}" for hit in request.faq_hits)
    if any(term in sentence and term not in source for term in FORBIDDEN_TERMS):
        return False
    if any(term in sentence and term not in source for term in COMMITMENT_TERMS):
        return False
    return not _AMOUNT_PATTERN.search(sentence)


def repair_reply(text: str, request: ReplyRequest) -> str | None:
    """按句修剪：删掉违规句，再用同一套闸门复验。

    为什么不是整段降级：违规往往只是一句（"学费大概八千"这类），删掉这一句
    剩下的仍是模型写的自然话术；整段换模板反而一眼假，用户能看出来。

    删句还会连带删掉紧跟其后的转折/承接句（"但可以分期"）——它指向的正是
    被删掉的那句，留着只会让用户读到一句没头没尾的话。

    Returns:
        修剪后仍合规的文本；无法修（只有一句 / 没删掉任何句 / 删完结构不达标）返回 None。
    """
    sentences = _sentences(text)
    if len(sentences) <= 1:
        return None

    kept: list[str] = []
    dropped = 0
    previous_dropped = False
    for sentence in sentences:
        if not _sentence_is_clean(sentence, request):
            dropped += 1
            previous_dropped = True
            continue
        if previous_dropped and sentence.lstrip().startswith(_DANGLING_PREFIXES):
            dropped += 1
            previous_dropped = False
            continue
        previous_dropped = False
        kept.append(sentence)

    if not kept or dropped == 0:
        return None
    candidate = "".join(kept).strip()
    return candidate if candidate and reply_is_acceptable(candidate, request) else None


def _no_course_reply(request: ReplyRequest) -> str:
    direction = "·".join(
        part for part in (request.intent.level1, request.intent.level2) if part
    ) or "这个"
    return (
        f"{direction}方向目前暂时没有可推荐的课程，"
        "建议留下联系方式，老师帮你确认最新的开课安排。"
    )


def fallback_reply(request: ReplyRequest) -> str:
    """确定性兜底话术：按状态机分支，绝不提课时与价格，绝不编造课程。"""
    intent = request.intent

    if intent.action is GuidanceAction.RECOMMEND:
        if not request.courses:
            return _no_course_reply(request)
        titles = "、".join(f"《{course.title}》" for course in request.courses[:3])
        return (
            f"{intent.level1}方向的{intent.level2}有这些课程：{titles}。"
            "想了解课程内容或上课安排，可以留个联系方式，老师会详细说明。"
        )

    if intent.action is GuidanceAction.NO_MATCH:
        return _no_course_reply(request)

    if intent.action is GuidanceAction.ASK_LEVEL2:
        options = request.tree.level2_options(intent.level1)
        if options:
            return f"{intent.level1}方向下有这些细分：{'、'.join(options)}。你更想了解哪一个？"
        return _no_course_reply(request)

    if intent.action is GuidanceAction.CLARIFY:
        options = request.tree.level2_options(intent.level1)
        if not options:
            return _no_course_reply(request)
        return (
            f"我这边是按方向帮你找课的，刚那句我没太对上。"
            f"{intent.level1}方向下就是{'、'.join(options)}这些细分，"
            "你想了解的话说个名字就行。"
        )

    if intent.action is GuidanceAction.ASK_TEACHER:
        return (
            f"{intent.level1 or '这个'}方向的细分选择比较多，建议直接和老师聊一下，"
            "让老师按你的基础和时间推荐。方便留个手机号或微信吗？"
        )

    if intent.action is GuidanceAction.ANSWER_FAQ:
        if intent.kind is IntentKind.STUDY:
            return (
                "这个方向可以自学，也可以跟着课程系统学。"
                "建议先和老师说一下你的基础和时间安排，再定学习方式。"
            )
        return "报名流程和班级安排需要老师按当期情况确认，留下手机号或微信，老师会尽快联系你。"

    return (
        "你好，我们是码帮智的课程顾问。目前有四个方向："
        "人工智能、前端开发、后端开发、数据库开发。你更想了解哪一个？"
    )


class LLMReplyComposer:
    """`ReplyComposerPort` 实现：大模型生成 + 规则校验 + 确定性兜底。"""

    def __init__(self, llm: LLMPort, *, retries: int = 1) -> None:
        self._llm = llm
        self._retries = max(retries, 0)

    def compose(self, request: ReplyRequest) -> ReplyResult:
        try:
            text = self._generate(request)
        except LLMUnavailableError:
            # 只吞「模型不可用」：适配器已把网络/HTTP/解析错误统一成这一类（§11.1）。
            # 代码级错误（如 prompt 构造 TypeError）必须向上抛，不能被伪装成降级。
            logger.warning("话术生成失败，已降级为兜底模板", exc_info=True)
            return ReplyResult(text=fallback_reply(request), degraded=True)

        if not reply_is_acceptable(text, request):
            repaired = repair_reply(text, request)
            if repaired is not None:
                logger.info("话术含违规句，已按句修剪（保留模型措辞）：%s", text[:80])
                return ReplyResult(text=repaired, repaired=True)
            logger.warning("话术未通过规则校验，已降级：%s", text[:80])
            return ReplyResult(text=fallback_reply(request), degraded=True)
        return ReplyResult(text=text)

    def compose_stream(self, request: ReplyRequest) -> Iterator[StreamPiece]:
        """流式话术：逐块推 delta，流结束后跑同一套五道闸门终审。

        设计要点：
        - 边推边在服务端累积全文；校验必须在全文上做，不能在半句上做；
        - 校验通过 → 终审块 `final` 等于已推文本，`replaced=False`，前端保持；
        - 校验不通过 / LLM 中途异常 → `replaced=True` 且 `final` 为兜底文本，
          前端用兜底替换已显示的违规内容，保证落地文本一定合规（D-11）；
        - FAQ 场景降级时用命中原文（人工审过）而非通用兜底，与 `compose` 一致。
        """
        accumulated: list[str] = []
        stream_error: LLMUnavailableError | None = None
        try:
            # 流式不做多次重试：已推出的 delta 无法撤回，重试会造成文本重复。
            # 一次调用内失败即整段降级，比拼出一段自相矛盾的话术更安全。
            for chunk in self._llm.stream(build_prompt(request), system=_SYSTEM_PROMPT):
                if not chunk:
                    continue
                accumulated.append(chunk)
                yield StreamPiece(delta=chunk)
        except LLMUnavailableError as exc:
            stream_error = exc

        text = "".join(accumulated)
        if stream_error is not None:
            # 中途断流时文本可能不完整，修剪没有意义，直接整段降级
            logger.warning("流式话术生成失败，已降级：%s", stream_error)
        elif reply_is_acceptable(text, request):
            yield StreamPiece(final=text)
            return
        else:
            repaired = repair_reply(text, request)
            if repaired is not None:
                logger.info("流式话术含违规句，已按句修剪（保留模型措辞）：%s", text[:80])
                yield StreamPiece(final=repaired, replaced=True)
                return
            logger.warning("流式话术未通过规则校验，已降级：%s", text[:80])

        yield StreamPiece(final=self._stream_fallback(request), replaced=True)

    def _stream_fallback(self, request: ReplyRequest) -> str:
        """流式降级文本：FAQ 用原文，其余用确定性兜底。"""
        if request.faq_hits:
            return request.faq_hits[0].answer
        return fallback_reply(request)

    def _generate(self, request: ReplyRequest) -> str:
        """§11.1：`LLMUnavailableError` 重试一次，仍失败则抛给调用方降级。"""
        last_error: LLMUnavailableError | None = None
        for _ in range(self._retries + 1):
            try:
                return self._llm.complete(build_prompt(request), system=_SYSTEM_PROMPT)
            except LLMUnavailableError as exc:
                last_error = exc
        if last_error is None:  # pragma: no cover - 循环至少执行一次
            raise LLMUnavailableError("LLM 调用失败")
        raise last_error
