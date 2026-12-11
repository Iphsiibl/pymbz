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

from contexts.sales_assistant.domain.ports import ReplyRequest, ReplyResult
from contexts.sales_assistant.domain.value_objects import GuidanceAction, IntentKind
from shared.infrastructure.llm.port import LLMPort

logger = logging.getLogger(__name__)

# 课时与价格相关表达（FR-002 :357、决策 D-11）
FORBIDDEN_TERMS: tuple[str, ...] = (
    "课时",
    "学时",
    "时长",
    "价格",
    "学费",
    "优惠",
    "折扣",
    "人民币",
    "元",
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
    "用 2-4 句口语化中文回答，不要 Markdown，不要列清单。"
)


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

    options = request.tree.level2_options(intent.level1)
    if options:
        lines.append(f"该一级分类下的二级分类：{'、'.join(options)}")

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
        GuidanceAction.ANSWER_FAQ: "回答报名/就业或学习类问题",
        GuidanceAction.NO_MATCH: "如实告知暂无课程，并引导留资",
    }
    return hints[action]


def reply_is_acceptable(text: str, request: ReplyRequest) -> bool:
    """话术合规校验：非空、无课时价格、无编造课程名。"""
    stripped = text.strip()
    if len(stripped) < 4:
        return False
    if any(term in stripped for term in FORBIDDEN_TERMS):
        return False

    allowed = {course.title for course in request.courses}
    if any(name not in allowed for name in _TITLE_PATTERN.findall(stripped)):
        return False

    # 推荐场景必须真的提到课程名，避免"我们有课，快来报名"这类空话
    if request.intent.action is GuidanceAction.RECOMMEND and allowed:
        if not any(title in stripped for title in allowed):
            return False
    return True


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
        except Exception:  # noqa: BLE001 - LLM 任何异常都降级，不阻塞对话
            logger.warning("话术生成失败，已降级为兜底模板", exc_info=True)
            return ReplyResult(text=fallback_reply(request), degraded=True)

        if not reply_is_acceptable(text, request):
            logger.warning("话术未通过规则校验，已降级：%s", text[:80])
            return ReplyResult(text=fallback_reply(request), degraded=True)
        return ReplyResult(text=text)

    def _generate(self, request: ReplyRequest) -> str:
        """§11.1：失败重试一次，仍失败则抛给调用方降级。"""
        last_error: Exception | None = None
        for _ in range(self._retries + 1):
            try:
                return self._llm.complete(build_prompt(request), system=_SYSTEM_PROMPT)
            except Exception as exc:  # noqa: BLE001 - 统一转成重试/降级
                last_error = exc
        raise last_error if last_error is not None else RuntimeError("LLM 调用失败")
