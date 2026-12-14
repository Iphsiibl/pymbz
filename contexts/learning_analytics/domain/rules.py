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
    DimensionStats,
    StudentLearningData,
    StudentProfile,
    TrendPoint,
    VideoCatalogItem,
    VideoProgressRecord,
    WeakPoint,
    WeakPointCandidate,
    WrongAnswerEvidence,
)
from shared.common.enums import QuestionType, SessionType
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

#: 学习情绪/受挫倾诉关键词（先安慰共情，再结合学情轻度分析）
_EMOTION_SUPPORT_KEYWORDS: tuple[str, ...] = (
    "学不下去",
    "不想学",
    "很难学",
    "太难",
    "好难",
    "累了",
    "好累",
    "坚持不住",
    "想放弃",
    "放弃",
    "焦虑",
    "压力大",
    "崩溃",
    "没动力",
    "学不动",
)

#: 礼貌寒暄/轻微闲聊关键词（礼貌回应并拉回学情分析）
_SMALL_TALK_KEYWORDS: tuple[str, ...] = (
    "你好",
    "您好",
    "在吗",
    "哈喽",
    "hello",
    "hi",
    "谢谢",
    "感谢",
    "你是谁",
    "你能干嘛",
    "你能做什么",
    "早安",
    "晚安",
)

#: 学情分析主题关键词（用于识别无关话题并礼貌拒答）
_ANALYTICS_TOPIC_KEYWORDS: tuple[str, ...] = (
    "薄弱",
    "补强",
    "错题",
    "优先",
    "计划",
    "本周",
    "安排",
    "复习",
    "总结",
    "整体",
    "掌握",
    "情况",
    "学情",
    "进度",
    "视频",
    "正确率",
    "练习",
    "考试",
    "分数",
    "均分",
    "成绩",
    "章节",
    "课程",
    "学习",
    "建议",
    "诊断",
    "分析",
    "学得怎么样",
    "最近怎么样",
    "怎么学",
    "题",
    "看哪个",
    "第",
)


def filter_answers_by_session_type(
    answers: Sequence[AnswerRecord],
    session_type: SessionType,
) -> list[AnswerRecord]:
    """按会话类型筛选作答记录（自主练习 PRACTICE / 章节考试 CHAPTER_EXAM）。"""
    return [answer for answer in answers if answer.session_type == session_type]


def calculate_overall_accuracy(answers: Sequence[AnswerRecord]) -> float | None:
    """LA-01：整体正确率 = 已判分作答中答对数 / 已判分作答数。分母为 0 时返回 None。"""
    graded = [a for a in answers if a.is_correct is not None]
    if not graded:
        return None
    correct_count = sum(1 for a in graded if a.is_correct)
    return round(correct_count / len(graded), 4)


def normalize_subjective_score_to_100(
    score: float,
    *,
    question_type: QuestionType,
    max_score: float | None = None,
) -> float:
    """将单道主观题得分折算为百分制（每题满分 100 分）。

    - 已知单题满分 `max_score > 0` 时按 `score / max_score * 100` 精确折算
      （涵盖真实批改 1 分制、演示数据 10/15 分制等）；
    - 未提供 `max_score` 时按常见分制自动识别（1/5/10/15/100 分制）。
    """
    if max_score is not None and max_score > 0:
        normalized = (score / max_score) * 100.0
    elif score <= 1.0:
        normalized = score * 100.0
    elif score <= 5.0:
        normalized = (score / 5.0) * 100.0
    elif score <= 10.0:
        normalized = (score / 10.0) * 100.0
    elif score <= 15.0 and question_type is QuestionType.SCENARIO:
        normalized = (score / 15.0) * 100.0
    else:
        normalized = score
    return max(0.0, min(100.0, normalized))


def calculate_subjective_avg_score(answers: Sequence[AnswerRecord]) -> float | None:
    """LA-01：主观题百分制平均分，仅统计论述/场景题已评分项。无有效评分时返回 None。"""
    scores = [
        normalize_subjective_score_to_100(
            float(a.score),
            question_type=a.question_type,
            max_score=a.max_score,
        )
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
    """构造学生学习画像（FR-022，含练习/考试/综合正确率）。"""
    purchased_course_count = len({p.course_id for p in data.progress_records})
    completed_video_count = sum(1 for p in data.progress_records if p.completed_at is not None)
    practice_answers = filter_answers_by_session_type(data.answer_records, SessionType.PRACTICE)
    exam_answers = filter_answers_by_session_type(data.answer_records, SessionType.CHAPTER_EXAM)
    return StudentProfile(
        purchased_course_count=purchased_course_count,
        completed_video_count=completed_video_count,
        total_video_count=data.purchased_course_total_videos,
        overall_accuracy=calculate_overall_accuracy(data.answer_records),
        practice_accuracy=calculate_overall_accuracy(practice_answers),
        exam_accuracy=calculate_overall_accuracy(exam_answers),
        subjective_avg_score=calculate_subjective_avg_score(data.answer_records),
        last_active_at=calculate_last_active_at(data.progress_records, data.answer_records),
    )


def build_dimension_stats(
    answers: Sequence[AnswerRecord],
    chapter_titles: Mapping[str, str],
    *,
    advice_map: Mapping[str, str] | None = None,
) -> DimensionStats:
    """按单维度作答集合计算作答数、正确率、主观均分、掌握度趋势与薄弱点。"""
    graded = [a for a in answers if a.is_correct is not None]
    correct_count = sum(1 for a in graded if a.is_correct)
    trend = tuple(aggregate_mastery_trend(answers, chapter_titles))
    candidates = select_weak_points(answers, chapter_titles)
    lookup = advice_map or {}
    weak_points = tuple(
        WeakPoint(
            chapter_id=c.chapter_id,
            chapter_title=c.chapter_title,
            accuracy=c.accuracy,
            advice=lookup.get(c.chapter_id) or build_fallback_advice(c.chapter_title, c.accuracy),
        )
        for c in candidates
    )
    return DimensionStats(
        answered_count=len(graded),
        correct_count=correct_count,
        accuracy=calculate_overall_accuracy(answers),
        subjective_avg_score=calculate_subjective_avg_score(answers),
        trend=trend,
        weak_points=weak_points,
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
    chapter_practice = filter_answers_by_session_type(chapter_answers, SessionType.PRACTICE)
    chapter_exam = filter_answers_by_session_type(chapter_answers, SessionType.CHAPTER_EXAM)

    return ChapterDiagnosisEvidence(
        student_id=data.student_id,
        candidate=candidate,
        wrong_answers=wrong_evidences,
        wrong_type_counts=wrong_type_counts,
        unwatched_video_titles=unwatched_titles,
        trend_direction=infer_trend_direction(chapter_points),
        latest_answered_at=latest_answered_at,
        practice_accuracy=calculate_overall_accuracy(chapter_practice),
        exam_accuracy=calculate_overall_accuracy(chapter_exam),
    )


def _build_emotion_support_reply(context: AnalyticsChatContext) -> str:
    """学习受挫/焦虑时的兜底回复：先安慰共情，再结合真实学情给出低门槛建议。"""
    profile = context.analytics.profile
    weak_points = context.analytics.weak_points
    unwatched = context.unwatched_videos

    comfort = "学习遇到瓶颈、觉得难是很正常的，先别给自己太大压力，休息片刻调整一下状态。"
    facts: list[str] = []
    if profile.total_video_count > 0:
        facts.append(f"视频已完成 {profile.completed_video_count}/{profile.total_video_count}")
    if profile.practice_accuracy is not None:
        facts.append(f"练习正确率 {format_accuracy_percent(profile.practice_accuracy)}")
    if profile.exam_accuracy is not None:
        facts.append(f"考试正确率 {format_accuracy_percent(profile.exam_accuracy)}")
    if profile.overall_accuracy is not None:
        facts.append(f"综合正确率 {format_accuracy_percent(profile.overall_accuracy)}")

    fact_text = f"从目前记录看，你已经推进到{'、'.join(facts)}。" if facts else ""
    if weak_points:
        top = weak_points[0]
        step = (
            f"接下来不用一口气啃完所有内容，先花 15 分钟回看「{top.chapter_title}」"
            "的核心片段再做几道基础练习找回手感就好。"
        )
    elif unwatched:
        step = f"接下来可以先轻松看一节「{unwatched[0].title}」，慢慢找回节奏。"
    else:
        step = "等状态恢复后，从最熟悉的一章挑几道练习题热热身就行。"
    return f"{comfort}{fact_text}{step}"


def build_fallback_chat_reply(context: AnalyticsChatContext) -> str:
    """对话诊断 Agent 不可用或走 FakeLLM 时的确定性中文兜底回复（不编造数据）。"""
    profile = context.analytics.profile
    weak_points = context.analytics.weak_points
    unwatched = context.unwatched_videos
    question = (context.message or "").strip()
    lowered = question.lower()

    if question:
        if any(kw in question for kw in _EMOTION_SUPPORT_KEYWORDS):
            return _build_emotion_support_reply(context)

        is_analytics_topic = any(kw in question for kw in _ANALYTICS_TOPIC_KEYWORDS)
        if not is_analytics_topic:
            if any(kw in lowered for kw in _SMALL_TALK_KEYWORDS):
                return (
                    "你好！我是你的学习分析助手，可以帮你查看视频进度、练习与考试正确率对比、"
                    "薄弱章节诊断以及本周复习安排——你想先了解哪一部分的学习情况？"
                )
            return (
                "抱歉，这个问题超出了我的职责范围，我暂时无法回答。"
                "我只能基于你的课程视频进度、练习与考试作答记录提供个人学情分析与复习建议，"
                "需要我帮你总结当前掌握情况或排查薄弱章节吗？"
            )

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
    if profile.practice_accuracy is not None:
        parts.append(f"练习正确率 {format_accuracy_percent(profile.practice_accuracy)}")
    if profile.exam_accuracy is not None:
        parts.append(f"考试正确率 {format_accuracy_percent(profile.exam_accuracy)}")
    if profile.overall_accuracy is not None:
        parts.append(f"综合正确率 {format_accuracy_percent(profile.overall_accuracy)}")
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
    "build_dimension_stats",
    "build_fallback_advice",
    "build_fallback_chat_reply",
    "build_student_profile",
    "calculate_last_active_at",
    "calculate_overall_accuracy",
    "calculate_subjective_avg_score",
    "collect_unwatched_videos",
    "filter_answers_by_session_type",
    "format_accuracy_percent",
    "infer_trend_direction",
    "normalize_subjective_score_to_100",
    "resolve_chapter_id",
    "select_weak_points",
    "truncate_text",
]
