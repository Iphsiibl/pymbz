"""学情对话与综合诊断 Agent（驱动 POST /api/v1/analytics/agent）。

设计目标：
1. 面向 shared.infrastructure.llm.LLMPort.complete_json 编程，FakeLLMAdapter 与真实 LLM 无缝切换；
2. 借助 ToolRegistry 暴露只读学情查询工具，支持 1 步直出或受限 2 步工具调用；
3. 首屏初始诊断与单轮快捷问题支持状态指纹缓存，避免刷新页面重复消耗真实 LLM Token；
4. 异常/空结果返回空串，由 application 层自动回退确定性兜底回复。
"""

from __future__ import annotations

from collections.abc import Hashable
from typing import Any

from contexts.learning_analytics.domain.models import AnalyticsChatContext
from contexts.learning_analytics.domain.rules import format_accuracy_percent
from contexts.learning_analytics.infrastructure.cache import FingerprintCache
from shared.common.util import json_util
from shared.common.util.date_util import iso
from shared.infrastructure.llm.port import LLMPort
from shared.infrastructure.tool_registry import ToolRegistry

_SYSTEM_PROMPT = (
    "你是码帮智编程课程的「学习分析 Agent」，专注分析学员个人的学习情况。\n"
    "请严格按以下四类场景回复（控制在 260 字以内，语气自然、真诚且有边界感）：\n"
    "1. 学情诊断与复习追问：基于学员真实数据，清晰体现视频进度、练习正确率、考试正确率、"
    "综合正确率、薄弱章节与未学完视频，给出可执行的复习建议；\n"
    "2. 学习情绪与受挫倾诉（如「学不下去了」「不想学」「很难学」「太累了」「压力大」）："
    "先真诚安慰和共情，肯定已有进展，再结合真实学情给出一个低门槛的小步复习建议；\n"
    "3. 礼貌寒暄或轻微闲聊（如「你好」「谢谢」「你是谁」）：礼貌简短回应，不要展开闲聊，"
    "顺势把用户拉回学情分析（如询问整体掌握、练习/考试对比或薄弱项补强）；\n"
    "4. 无关话题（与个人学习情况分析无关的天气、娱乐、通用问答、日常闲聊等）："
    "礼貌拒绝并明确说明无法回答，你只能分析他的个人学习情况与复习建议，引导回到本模块。\n"
    "严格约束：\n"
    "1. 只允许引用输入或工具返回中真实存在的数字、章节名称与视频标题，"
    "严禁编造课程、分数或薄弱点；\n"
    "2. 若需补充核查明细，可输出工具调用 JSON："
    '{"action": "call_tool", "tool": "工具名"}；\n'
    "3. 信息足够时直接输出最终回复 JSON："
    '{"action": "final", "reply": "你的诊断或回复"}。'
)

_CHAT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "action": {"type": "string", "enum": ["call_tool", "final"]},
        "tool": {"type": "string"},
        "reply": {"type": "string"},
    },
}


class LearningAnalyticsChatAgent:
    """学情对话与综合诊断 Agent（实现 AnalyticsChatPort）。"""

    def __init__(
        self,
        llm: LLMPort,
        *,
        cache: FingerprintCache[str] | None = None,
        max_steps: int = 2,
    ) -> None:
        self._llm = llm
        self._cache = cache
        self._max_steps = max(1, max_steps)

    def reply(self, context: AnalyticsChatContext) -> str:
        use_cache = self._cache is not None and not context.history
        cache_key = self._fingerprint(context) if use_cache else None
        if use_cache and self._cache is not None:
            cached = self._cache.get(cache_key)
            if cached is not None:
                return cached

        answer = self._run_agent_loop(context)
        if answer and use_cache and self._cache is not None:
            self._cache.set(cache_key, answer)
        return answer

    def _run_agent_loop(self, context: AnalyticsChatContext) -> str:
        tools = self._build_tool_registry(context)
        observations: list[str] = []

        for step in range(1, self._max_steps + 1):
            prompt = self._build_prompt(
                context=context,
                tool_names=tools.names(),
                observations=observations,
                must_finalize=(step == self._max_steps),
            )
            payload = self._llm.complete_json(
                prompt,
                schema=_CHAT_SCHEMA,
                system=_SYSTEM_PROMPT,
            )
            if not isinstance(payload, dict):
                return ""

            action = payload.get("action")
            if action == "call_tool" and step < self._max_steps:
                tool_name = payload.get("tool")
                if not isinstance(tool_name, str) or tool_name not in tools.names():
                    return ""
                tool_result = tools.get(tool_name)()
                observations.append(f"工具 {tool_name} 返回：{json_util.dumps(tool_result)}")
                continue

            reply = payload.get("reply")
            if isinstance(reply, str) and reply.strip():
                return reply.strip()
            return ""

        return ""  # pragma: no cover

    def _build_tool_registry(self, context: AnalyticsChatContext) -> ToolRegistry:
        registry = ToolRegistry()
        profile = context.analytics.profile

        def get_student_profile() -> dict[str, Any]:
            breakdown = context.analytics.breakdown
            return {
                "studentId": context.student_id,
                "purchasedCourseCount": profile.purchased_course_count,
                "completedVideoCount": profile.completed_video_count,
                "totalVideoCount": profile.total_video_count,
                "practiceAccuracy": (
                    format_accuracy_percent(profile.practice_accuracy)
                    if profile.practice_accuracy is not None
                    else None
                ),
                "examAccuracy": (
                    format_accuracy_percent(profile.exam_accuracy)
                    if profile.exam_accuracy is not None
                    else None
                ),
                "overallAccuracy": (
                    format_accuracy_percent(profile.overall_accuracy)
                    if profile.overall_accuracy is not None
                    else None
                ),
                "practiceAnsweredCount": (
                    breakdown.practice.answered_count if breakdown is not None else None
                ),
                "examAnsweredCount": (
                    breakdown.exam.answered_count if breakdown is not None else None
                ),
                "overallAnsweredCount": (
                    breakdown.overall.answered_count if breakdown is not None else None
                ),
                "subjectiveAvgScore": profile.subjective_avg_score,
            }

        def get_mastery_trend() -> list[dict[str, Any]]:
            return [
                {
                    "chapterId": p.chapter_id,
                    "chapterTitle": p.chapter_title,
                    "date": p.date,
                    "accuracy": format_accuracy_percent(p.accuracy),
                }
                for p in context.analytics.trend[-12:]
            ]

        def get_weak_points_and_unwatched() -> dict[str, Any]:
            return {
                "weakPoints": [
                    {
                        "chapterId": wp.chapter_id,
                        "chapterTitle": wp.chapter_title,
                        "accuracy": format_accuracy_percent(wp.accuracy),
                        "advice": wp.advice,
                    }
                    for wp in context.analytics.weak_points
                ],
                "unwatchedVideos": [
                    {
                        "videoId": v.video_id,
                        "chapterId": v.chapter_id,
                        "title": v.title,
                    }
                    for v in context.unwatched_videos[:8]
                ],
            }

        registry.register("get_student_profile", get_student_profile)
        registry.register("get_mastery_trend", get_mastery_trend)
        registry.register("get_weak_points_and_unwatched", get_weak_points_and_unwatched)
        return registry

    def _build_prompt(
        self,
        *,
        context: AnalyticsChatContext,
        tool_names: list[str],
        observations: list[str],
        must_finalize: bool,
    ) -> str:
        profile = context.analytics.profile
        practice_text = (
            format_accuracy_percent(profile.practice_accuracy)
            if profile.practice_accuracy is not None
            else "暂无数据"
        )
        exam_text = (
            format_accuracy_percent(profile.exam_accuracy)
            if profile.exam_accuracy is not None
            else "暂无数据"
        )
        accuracy_text = (
            format_accuracy_percent(profile.overall_accuracy)
            if profile.overall_accuracy is not None
            else "暂无数据"
        )
        weak_items = [
            {
                "chapterTitle": wp.chapter_title,
                "accuracy": format_accuracy_percent(wp.accuracy),
                "advice": wp.advice,
            }
            for wp in context.analytics.weak_points
        ]
        unwatched_titles = [v.title for v in context.unwatched_videos[:6]]

        subjective_text = (
            f"{profile.subjective_avg_score}/100"
            if profile.subjective_avg_score is not None
            else "暂无数据"
        )
        lines = [
            f"学员：{context.student_id}",
            (
                f"画像：已购 {profile.purchased_course_count} 门课，"
                f"视频进度 {profile.completed_video_count}/{profile.total_video_count}，"
                f"练习正确率 {practice_text}，"
                f"考试正确率 {exam_text}，"
                f"综合正确率 {accuracy_text}，"
                f"主观题均分 {subjective_text}"
            ),
            f"综合薄弱章节：{json_util.dumps(weak_items)}",
            f"未学完视频：{json_util.dumps(unwatched_titles)}",
        ]
        breakdown = context.analytics.breakdown
        if breakdown is not None:
            p_weak = [w.chapter_title for w in breakdown.practice.weak_points]
            e_weak = [w.chapter_title for w in breakdown.exam.weak_points]
            p_weak_json = json_util.dumps(p_weak)
            e_weak_json = json_util.dumps(e_weak)
            lines.append(
                f"分维度明细：练习已判分 {breakdown.practice.answered_count} 题"
                f"（答对 {breakdown.practice.correct_count} 题，薄弱章 {p_weak_json}）；"
                f"考试已判分 {breakdown.exam.answered_count} 题"
                f"（答对 {breakdown.exam.correct_count} 题，薄弱章 {e_weak_json}）"
            )
        if context.history:
            history_items = [
                {"role": turn.role, "content": turn.content} for turn in context.history
            ]
            lines.append(f"近期对话历史：{json_util.dumps(history_items)}")

        if context.message:
            lines.append(f"学员追问：{context.message}")
        else:
            lines.append("任务：请基于上述实时学情数据，给出一份简明的阶段学习诊断与本周复习优先级建议。")

        if observations:
            lines.append("已调用工具观察结果：")
            lines.extend(observations)

        if must_finalize:
            lines.append('本轮为最终轮，请直接输出 {"action": "final", "reply": "..."}。')
        else:
            lines.append(f"可用只读工具：{', '.join(tool_names)}。")
            lines.append("若当前信息已足够请直接输出 final 回复；否则可调用一个工具查看明细。")
        return "\n".join(lines)

    @staticmethod
    def _fingerprint(context: AnalyticsChatContext) -> Hashable:
        profile = context.analytics.profile
        return (
            context.student_id,
            context.message or "",
            profile.purchased_course_count,
            profile.completed_video_count,
            profile.total_video_count,
            profile.practice_accuracy,
            profile.exam_accuracy,
            profile.overall_accuracy,
            profile.subjective_avg_score,
            iso(profile.last_active_at),
            tuple((w.chapter_id, w.accuracy) for w in context.analytics.weak_points),
            tuple(v.video_id for v in context.unwatched_videos),
        )


__all__ = ["LearningAnalyticsChatAgent"]
