"""学情分析核心业务规则（纯确定性函数，LA-01 ~ LA-05 + 证据裁剪与对话兜底）。

规则来源：
- FR-022：学习画像（整体正确率、主观题均分、最近活跃时间、无数据置空）。
- FR-023：掌握度趋势（章节 × 日期，仅统计有章节归属且已判分作答，按日期升序）。
- FR-024：薄弱点归因（正确率严格低于 60%，升序取前 3，LLM 失败用确定性兜底话术）。
- 决策 D-16：章节归属优先 video_id -> video.chapter_id，为空时取 practice_session.chapter_id。
- §8.5.2：统计确定性，归因与诊断解释用 LLM，失败由确定性规则兜底。
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from datetime import datetime

from contexts.learning_analytics.domain.models import (
    AnalyticsChatContext,
    AnswerRecord,
    ChapterDiagnosisEvidence,
    StudentLearningData,
    StudentProfile,
    TrendPoint,
    VideoCatalogItem,
    VideoProgressRecord,
    WeakPointCandidate,
    WrongAnswerEvidence,
)
from shared.common.enums import QuestionType
from shared.common.util.date_util import to_cn

#: 主观题题型（FR-022：仅统计论述/场景题已评分项）
SUBJECTIVE_QUESTION_TYPES: frozenset[QuestionType] = frozenset(
    {QuestionType.ESSAY, QuestionType.SCENARIO}
)

#: 薄弱点正确率阈值（FR-024：严格低于 60%）
WEAK_POINT_ACCURACY_THRESHOLD: float = 0.6

#: 薄弱点最多返回条数（FR-024）
WEAK_POINT_MAX_COUNT: int = 3

#: 单章节最多向 LLM 提供几条近期错题（控制真实大模型 Token 成本）
MAX_WRONG_EVIDENCE_PER_CHAPTER: int = 5

#: 错题题干/反馈截断长度
MAX_EVIDENCE_TEXT_LENGTH: int = 100

#: 底部学情对话快捷追问建议
DEFAULT_QUICK_QUESTIONS: tuple[str, ...] = (
    "总结我的整体掌握情况",
    "重点分析我的薄弱项怎么补强",
    "帮我安排本周复习优先级",
)


def calculate_overall_accuracy(answers: Sequence[AnswerRecord]) -> float | None:
    """LA-01：整体正确率 = 已判分作答中答对数 / 已判分作答数。分母为 0 时返回 None。"""
    graded = [a for a in answers if a.is_correct is not None]
    if not graded:
        return None
    correct_count = sum(1 for a in graded if a.is_correct)
    return round(correct_count / len(graded), 4)


def calculate_subjective_avg_score(answers: Sequence[AnswerRecord]) -> float | None:
    """LA-01：主观题平均分，仅统计论述/场景题已评分项。无有效评分时返回 None。"""
    scores = [
        float(a.score)
        for a in answers
        if a.question_type in SUBJECTIVE_QUESTION_TYPES and a.score is not None
    ]
    if not scores:
        return None
    return round(sum(scores) / len(scores), 2)


def calculate_last_active_at(
    progress_records: Sequence[VideoProgressRecord],
    answers: Sequence[AnswerRecord],
) -> datetime | None:
    """最近活跃时间：取「最近完成视频时间」与「最近作答时间」的较晚者，无数据时返回 None。"""
    timestamps: list[datetime] = [
        p.completed_at for p in progress_records if p.completed_at is not None
    ]
    timestamps.extend(a.answered_at for a in answers)
    if not timestamps:
        return None
    return max(timestamps, key=to_cn)


def build_student_profile(data: StudentLearningData) -> StudentProfile:
    """构造学生学习画像（FR-022）。"""
    purchased_course_count = len({p.course_id for p in data.progress_records})
    completed_video_count = sum(1 for p in data.progress_records if p.completed_at is not None)
    return StudentProfile(
        purchased_course_count=purchased_course_count,
        completed_video_count=completed_video_count,
        total_video_count=data.purchased_course_total_videos,
        overall_accuracy=calculate_overall_accuracy(data.answer_records),
        subjective_avg_score=calculate_subjective_avg_score(data.answer_records),
        last_active_at=calculate_last_active_at(data.progress_records, data.answer_records),
    )


def resolve_chapter_id(answer: AnswerRecord) -> str | None:
    """LA-02（决策 D-16）：判定作答的章节归属。

    优先取 video 对应的 chapter_id；为空时取会话的 chapter_id；都为空返回 None。
    """
    if answer.video_chapter_id:
        return answer.video_chapter_id
    if answer.session_chapter_id:
        return answer.session_chapter_id
    return None


def aggregate_mastery_trend(
    answers: Sequence[AnswerRecord],
    chapter_titles: Mapping[str, str],
) -> list[TrendPoint]:
    """LA-03：按章节 × 日期（中国时区自然日）聚合正确率，按日期升序排列。

    仅统计有章节归属且已判分（is_correct 非空）的作答。
    """
    buckets: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
    for answer in answers:
        if answer.is_correct is None:
            continue
        chapter_id = resolve_chapter_id(answer)
        if chapter_id is None:
            continue
        cn_date = to_cn(answer.answered_at).date().isoformat()
        bucket = buckets[(chapter_id, cn_date)]
        bucket[1] += 1
        if answer.is_correct:
            bucket[0] += 1

    points = [
        TrendPoint(
            chapter_id=chapter_id,
            chapter_title=chapter_titles.get(chapter_id, chapter_id),
            date=cn_date,
            accuracy=round(correct / total, 4),
        )
        for (chapter_id, cn_date), (correct, total) in buckets.items()
    ]
    points.sort(key=lambda item: (item.date, item.chapter_id))
    return points


def select_weak_points(
    answers: Sequence[AnswerRecord],
    chapter_titles: Mapping[str, str],
    *,
    threshold: float = WEAK_POINT_ACCURACY_THRESHOLD,
    limit: int = WEAK_POINT_MAX_COUNT,
) -> list[WeakPointCandidate]:
    """LA-04：筛选薄弱章节（正确率严格低于阈值，按正确率升序取前 N 个）。

    按各章节全部已判分作答计算总正确率，仅统计有章节归属且已判分的作答。
    """
    buckets: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for answer in answers:
        if answer.is_correct is None:
            continue
        chapter_id = resolve_chapter_id(answer)
        if chapter_id is None:
            continue
        bucket = buckets[chapter_id]
        bucket[1] += 1
        if answer.is_correct:
            bucket[0] += 1

    ranked: list[tuple[float, str, WeakPointCandidate]] = []
    for chapter_id, (correct, total) in buckets.items():
        raw_accuracy = correct / total
        if raw_accuracy < threshold:
            candidate = WeakPointCandidate(
                chapter_id=chapter_id,
                chapter_title=chapter_titles.get(chapter_id, chapter_id),
                accuracy=round(raw_accuracy, 4),
                correct_count=correct,
                total_count=total,
            )
            ranked.append((raw_accuracy, chapter_id, candidate))

    ranked.sort(key=lambda item: (item[0], item[1]))
    return [item[2] for item in ranked[:limit]]


def format_accuracy_percent(accuracy: float) -> str:
    """将 0~1 正确率格式化为百分比字符串（整数不带小数位，如 55%，小数保留 1 位如 33.3%）。"""
    pct = round(accuracy * 100, 1)
    if pct.is_integer():
        return f"{int(pct)}%"
    return f"{pct:.1f}%"


def build_fallback_advice(chapter_title: str, accuracy: float) -> str:
    """LA-05：LLM 归因失败时的确定性兜底话术（FR-024）。"""
    percent = format_accuracy_percent(accuracy)
    return f"章节「{chapter_title}」正确率 {percent}，建议回看对应视频并加强练习"


def truncate_text(text: str | None, max_len: int = MAX_EVIDENCE_TEXT_LENGTH) -> str:
    """压缩空白并截断过长文本，防止真实 LLM 上下文膨胀。"""
    if not text:
        return ""
    cleaned = " ".join(text.split())
    if len(cleaned) <= max_len:
        return cleaned
    return f"{cleaned[: max_len - 1]}…"


def infer_trend_direction(chapter_points: Sequence[TrendPoint]) -> str:
    """根据某章节按日期升序的趋势点判断走势：improving / declining / stable / insufficient。"""
    if len(chapter_points) < 2:
        return "insufficient"
    delta = chapter_points[-1].accuracy - chapter_points[0].accuracy
    if delta >= 0.05:
        return "improving"
    if delta <= -0.05:
        return "declining"
    return "stable"


def collect_unwatched_videos(data: StudentLearningData) -> list[VideoCatalogItem]:
    """提取已购课程下尚未学完的视频（按课程、章节、讲解顺序稳定排序）。"""
    completed_ids = {
        record.video_id for record in data.progress_records if record.completed_at is not None
    }
    unwatched = [v for v in data.course_videos if v.video_id not in completed_ids]
    unwatched.sort(key=lambda v: (v.course_id, v.chapter_id, v.sort_order, v.video_id))
    return unwatched


def build_chapter_diagnosis_evidence(
    data: StudentLearningData,
    candidate: WeakPointCandidate,
    trend: Sequence[TrendPoint],
) -> ChapterDiagnosisEvidence:
    """为单个薄弱章节汇编结构化、裁剪后的只读诊断证据（供薄弱点归因 Agent 使用）。"""
    chapter_answers = [
        answer
        for answer in data.answer_records
        if answer.is_correct is not None and resolve_chapter_id(answer) == candidate.chapter_id
    ]
    latest_answered_at = (
        max((a.answered_at for a in chapter_answers), key=to_cn) if chapter_answers else None
    )

    wrong = [a for a in chapter_answers if a.is_correct is False]
    wrong.sort(key=lambda a: (to_cn(a.answered_at), a.answer_id), reverse=True)
    wrong_type_counts = dict(sorted(Counter(a.question_type.value for a in wrong).items()))

    wrong_evidences = tuple(
        WrongAnswerEvidence(
            question_id=a.question_id,
            question_type=a.question_type,
            stem=truncate_text(a.question_stem),
            feedback=truncate_text(a.feedback),
            answered_at=a.answered_at,
        )
        for a in wrong[:MAX_WRONG_EVIDENCE_PER_CHAPTER]
    )

    unwatched_titles = tuple(
        video.title
        for video in collect_unwatched_videos(data)
        if video.chapter_id == candidate.chapter_id
    )
    chapter_points = [p for p in trend if p.chapter_id == candidate.chapter_id]

    return ChapterDiagnosisEvidence(
        student_id=data.student_id,
        candidate=candidate,
        wrong_answers=wrong_evidences,
        wrong_type_counts=wrong_type_counts,
        unwatched_video_titles=unwatched_titles,
        trend_direction=infer_trend_direction(chapter_points),
        latest_answered_at=latest_answered_at,
    )


def build_fallback_chat_reply(context: AnalyticsChatContext) -> str:
    """对话诊断 Agent 不可用或走 FakeLLM 时的确定性中文兜底回复（不编造数据）。"""
    profile = context.analytics.profile
    weak_points = context.analytics.weak_points
    unwatched = context.unwatched_videos
    question = (context.message or "").strip()

    if profile.purchased_course_count == 0 and profile.overall_accuracy is None:
        return (
            "当前暂无课程学习与作答记录，建议先选定一门已购课程按顺序观看视频"
            "并完成自主练习后再查看个性化诊断。"
        )

    if any(kw in question for kw in ("薄弱", "补强", "错题")):
        if not weak_points:
            return "当前未发现正确率低于 60% 的薄弱章节，建议继续保持练习节奏并通过章节考试检验。"
        details = "；".join(
            f"「{wp.chapter_title}」（正确率 {format_accuracy_percent(wp.accuracy)}，{wp.advice}）"
            for wp in weak_points
        )
        return f"当前需要优先补强的薄弱章节如下：{details}。"

    if any(kw in question for kw in ("优先", "计划", "本周", "安排", "怎么复习")):
        steps: list[str] = []
        if weak_points:
            top = weak_points[0]
            steps.append(
                f"1）先攻克最薄弱章节「{top.chapter_title}」"
                f"（正确率 {format_accuracy_percent(top.accuracy)}），回看关键讲解并专项刷题"
            )
        if unwatched:
            names = "、".join(f"「{v.title}」" for v in unwatched[:2])
            steps.append(f"{len(steps) + 1}）补完未学视频 {names}")
        steps.append(f"{len(steps) + 1}）每完成一章后及时做自主练习或章节考试复盘错题")
        return "建议按以下优先级推进本周复习：" + "；".join(steps) + "。"

    parts: list[str] = []
    if profile.total_video_count > 0:
        parts.append(
            f"你已购 {profile.purchased_course_count} 门课程，"
            f"视频完成进度 {profile.completed_video_count}/{profile.total_video_count}"
        )
    if profile.overall_accuracy is not None:
        parts.append(f"整体正确率 {format_accuracy_percent(profile.overall_accuracy)}")
    else:
        parts.append("暂未产生已判分作答")
    if profile.subjective_avg_score is not None:
        parts.append(f"主观题均分 {profile.subjective_avg_score} 分")

    if weak_points:
        top = weak_points[0]
        tail = (
            f"当前首要薄弱项是「{top.chapter_title}」"
            f"（正确率 {format_accuracy_percent(top.accuracy)}），建议先回看该章视频再针对性刷题。"
        )
    elif unwatched:
        tail = f"建议优先学习未完成视频「{unwatched[0].title}」，学完后发起自主练习巩固。"
    else:
        tail = "当前各归属章节掌握情况良好，建议发起章节考试做阶段检验。"
    return "，".join(parts) + "。" + tail


__all__ = [
    "DEFAULT_QUICK_QUESTIONS",
    "MAX_EVIDENCE_TEXT_LENGTH",
    "MAX_WRONG_EVIDENCE_PER_CHAPTER",
    "SUBJECTIVE_QUESTION_TYPES",
    "WEAK_POINT_ACCURACY_THRESHOLD",
    "WEAK_POINT_MAX_COUNT",
    "aggregate_mastery_trend",
    "build_chapter_diagnosis_evidence",
    "build_fallback_advice",
    "build_fallback_chat_reply",
    "build_student_profile",
    "calculate_last_active_at",
    "calculate_overall_accuracy",
    "calculate_subjective_avg_score",
    "collect_unwatched_videos",
    "format_accuracy_percent",
    "infer_trend_direction",
    "resolve_chapter_id",
    "select_weak_points",
    "truncate_text",
]
