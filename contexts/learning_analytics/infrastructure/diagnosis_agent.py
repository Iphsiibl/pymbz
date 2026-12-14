"""落点 1：薄弱点深度归因诊断子 Agent（基于 ToolRegistry + LLMPort + 状态指纹缓存）。

设计目标：
1. 面向 shared.infrastructure.llm.LLMPort.complete_json 编程，FakeLLMAdapter 与真实 LLM 无缝切换；
2. 借助 shared.infrastructure.tool_registry.ToolRegistry 暴露只读诊断证据工具；
3. 支持单步直接输出（{"action": "final", "advice": "..."} 或 {"advice": "..."}）以及
   最多 max_steps 步受控工具调用（{"action": "call_tool", "tool": "..."} -> 观察结果 -> 最终归因）；
4. 配合状态指纹缓存，避免刷新学情看板时重复消耗真实 LLM Token；
5. 异常/空结果/超步数返回空串，由应用层无缝回退确定性兜底话术。
"""

from __future__ import annotations

from collections.abc import Hashable
from typing import Any

from contexts.learning_analytics.domain.models import (
    ChapterDiagnosisEvidence,
    WeakPointCandidate,
)
from contexts.learning_analytics.domain.rules import format_accuracy_percent
from contexts.learning_analytics.infrastructure.cache import FingerprintCache
from shared.common.util import json_util
from shared.common.util.date_util import iso
from shared.infrastructure.llm.port import LLMPort
from shared.infrastructure.tool_registry import ToolRegistry

_SYSTEM_PROMPT = (
    "你是编程课程的「薄弱点深度归因诊断 Agent」。"
    "你的任务是基于客观作答证据，为单个薄弱章节生成一句话（不超过 80 字）"
    "精准、可执行的中文归因与改进建议。\n"
    "严格约束：\n"
    "1. 只允许引用输入或工具返回中真实存在的章节名、视频标题、错题题型与批改反馈，严禁编造数据；\n"
    "2. 若需进一步核查明细，可输出工具调用 JSON："
    '{"action": "call_tool", "tool": "工具名"}；\n'
    "3. 证据充足时直接输出最终归因 JSON："
    '{"action": "final", "advice": "一句话精准归因与改进建议"}。'
)

_AGENT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "action": {"type": "string", "enum": ["call_tool", "final"]},
        "tool": {"type": "string"},
        "advice": {"type": "string"},
    },
}


class WeakPointDiagnosisAgent:
    """薄弱点深度归因诊断子 Agent（实现 AdviceGeneratorPort）。"""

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

    def generate_weak_point_advice(
        self,
        candidate: WeakPointCandidate,
        *,
        evidence: ChapterDiagnosisEvidence | None = None,
    ) -> str:
        cache_key = self._fingerprint(candidate, evidence)
        if self._cache is not None:
            cached = self._cache.get(cache_key)
            if cached is not None:
                return cached

        advice = self._run_agent_loop(candidate, evidence)
        if advice and self._cache is not None:
            self._cache.set(cache_key, advice)
        return advice

    def _run_agent_loop(
        self,
        candidate: WeakPointCandidate,
        evidence: ChapterDiagnosisEvidence | None,
    ) -> str:
        tools = self._build_tool_registry(candidate, evidence)
        observations: list[str] = []

        for step in range(1, self._max_steps + 1):
            prompt = self._build_prompt(
                candidate=candidate,
                evidence=evidence,
                tool_names=tools.names(),
                observations=observations,
                must_finalize=(step == self._max_steps),
            )
            payload = self._llm.complete_json(
                prompt,
                schema=_AGENT_SCHEMA,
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

            advice = payload.get("advice")
            if isinstance(advice, str) and advice.strip():
                return advice.strip()
            return ""

        return ""  # pragma: no cover

    def _build_tool_registry(
        self,
        candidate: WeakPointCandidate,
        evidence: ChapterDiagnosisEvidence | None,
    ) -> ToolRegistry:
        registry = ToolRegistry()

        def get_chapter_wrong_answers() -> dict[str, Any]:
            if evidence is None:
                return {"wrongTypeCounts": {}, "recentWrongAnswers": []}
            return {
                "wrongTypeCounts": dict(evidence.wrong_type_counts),
                "recentWrongAnswers": [
                    {
                        "questionId": item.question_id,
                        "type": item.question_type.value,
                        "stem": item.stem,
                        "feedback": item.feedback,
                    }
                    for item in evidence.wrong_answers
                ],
            }

        def get_chapter_unwatched_videos() -> dict[str, Any]:
            titles = list(evidence.unwatched_video_titles) if evidence is not None else []
            return {"unwatchedVideos": titles}

        def get_chapter_trend_summary() -> dict[str, Any]:
            direction = evidence.trend_direction if evidence is not None else "insufficient"
            return {
                "chapterId": candidate.chapter_id,
                "chapterTitle": candidate.chapter_title,
                "correctCount": candidate.correct_count,
                "totalCount": candidate.total_count,
                "accuracyPercent": format_accuracy_percent(candidate.accuracy),
                "trendDirection": direction,
            }

        registry.register("get_chapter_wrong_answers", get_chapter_wrong_answers)
        registry.register("get_chapter_unwatched_videos", get_chapter_unwatched_videos)
        registry.register("get_chapter_trend_summary", get_chapter_trend_summary)
        return registry

    def _build_prompt(
        self,
        *,
        candidate: WeakPointCandidate,
        evidence: ChapterDiagnosisEvidence | None,
        tool_names: list[str],
        observations: list[str],
        must_finalize: bool,
    ) -> str:
        percent = format_accuracy_percent(candidate.accuracy)
        lines = [
            f"薄弱章节：{candidate.chapter_title}（{candidate.chapter_id}）",
            (
                f"客观统计：答对 {candidate.correct_count}/{candidate.total_count} 题"
                f"（正确率 {percent}）"
            ),
        ]
        if evidence is not None:
            lines.append(f"近期走势：{evidence.trend_direction}")
            if evidence.practice_accuracy is not None or evidence.exam_accuracy is not None:
                p_txt = (
                    format_accuracy_percent(evidence.practice_accuracy)
                    if evidence.practice_accuracy is not None
                    else "暂无"
                )
                e_txt = (
                    format_accuracy_percent(evidence.exam_accuracy)
                    if evidence.exam_accuracy is not None
                    else "暂无"
                )
                lines.append(f"分类型正确率：练习 {p_txt} / 考试 {e_txt}")
            if evidence.wrong_type_counts:
                lines.append(f"错题题型分布：{json_util.dumps(dict(evidence.wrong_type_counts))}")
            if evidence.unwatched_video_titles:
                lines.append(
                    f"该章未学完视频：{json_util.dumps(list(evidence.unwatched_video_titles))}"
                )
            if evidence.wrong_answers:
                samples = [
                    {
                        "type": w.question_type.value,
                        "stem": w.stem,
                        "feedback": w.feedback,
                    }
                    for w in evidence.wrong_answers
                ]
                lines.append(f"近期错题抽样：{json_util.dumps(samples)}")

        if observations:
            lines.append("已调用工具观察结果：")
            lines.extend(observations)

        if must_finalize:
            lines.append('本轮为最终轮，请直接输出 {"action": "final", "advice": "..."}。')
        else:
            lines.append(f"可用只读工具：{', '.join(tool_names)}。")
            lines.append("若当前信息已足够请直接输出 final 建议；否则可选择调用一个工具。")
        return "\n".join(lines)

    @staticmethod
    def _fingerprint(
        candidate: WeakPointCandidate,
        evidence: ChapterDiagnosisEvidence | None,
    ) -> Hashable:
        if evidence is None:
            return (
                candidate.chapter_id,
                candidate.correct_count,
                candidate.total_count,
            )
        return (
            evidence.student_id,
            candidate.chapter_id,
            candidate.correct_count,
            candidate.total_count,
            iso(evidence.latest_answered_at),
            evidence.unwatched_video_titles,
            evidence.trend_direction,
        )


__all__ = ["WeakPointDiagnosisAgent"]
