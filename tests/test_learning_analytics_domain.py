"""学情分析 domain 层单测（LA-01 ~ LA-05 及薄弱点证据裁剪规则）。"""

from __future__ import annotations

from datetime import datetime

from contexts.learning_analytics.domain.models import (
    AnalyticsChatContext,
    AnswerRecord,
    StudentAnalytics,
    StudentLearningData,
    StudentProfile,
    TrendPoint,
    VideoCatalogItem,
    VideoProgressRecord,
    WeakPoint,
    WeakPointCandidate,
)
from contexts.learning_analytics.domain.rules import (
    aggregate_mastery_trend,
    build_chapter_diagnosis_evidence,
    build_dimension_stats,
    build_fallback_advice,
    build_fallback_chat_reply,
    build_student_profile,
    calculate_last_active_at,
    calculate_overall_accuracy,
    calculate_subjective_avg_score,
    collect_unwatched_videos,
    filter_answers_by_session_type,
    format_accuracy_percent,
    infer_trend_direction,
    resolve_chapter_id,
    select_weak_points,
    truncate_text,
)
from shared.common.enums import QuestionType, SessionType


def _answer(
    *,
    answer_id: str = "a1",
    question_id: str = "q1",
    question_type: QuestionType = QuestionType.INDEFINITE,
    is_correct: bool | None = True,
    score: float | None = 1.0,
    answered_at: datetime | None = None,
    video_chapter_id: str | None = "chap_001",
    session_chapter_id: str | None = None,
    question_stem: str = "",
    feedback: str | None = None,
    max_score: float | None = None,
) -> AnswerRecord:
    return AnswerRecord(
        answer_id=answer_id,
        question_id=question_id,
        question_type=question_type,
        is_correct=is_correct,
        score=score,
        answered_at=answered_at or datetime(2026, 12, 9, 10, 0, 0),
        video_chapter_id=video_chapter_id,
        session_chapter_id=session_chapter_id,
        question_stem=question_stem,
        feedback=feedback,
        max_score=max_score,
    )


# ---------------------------------------------------------------- LA-01 正确率与主观题均分


def test_overall_accuracy_only_counts_graded_answers() -> None:
    answers = [
        _answer(answer_id="a1", is_correct=True),
        _answer(answer_id="a2", is_correct=False),
        _answer(answer_id="a3", is_correct=True),
        _answer(answer_id="a4", is_correct=None, score=None),
    ]
    assert calculate_overall_accuracy(answers) == round(2 / 3, 4)


def test_overall_accuracy_returns_none_when_no_graded_answers() -> None:
    assert calculate_overall_accuracy([]) is None
    assert calculate_overall_accuracy([_answer(is_correct=None, score=None)]) is None


def test_subjective_avg_score_only_counts_scored_essay_and_scenario() -> None:
    answers = [
        _answer(answer_id="a1", question_type=QuestionType.INDEFINITE, score=1.0),
        _answer(answer_id="a2", question_type=QuestionType.CODE, score=2.0),
        _answer(answer_id="a3", question_type=QuestionType.ESSAY, score=3.0),
        _answer(answer_id="a4", question_type=QuestionType.SCENARIO, score=3.8),
        _answer(answer_id="a5", question_type=QuestionType.ESSAY, is_correct=None, score=None),
    ]
    # 5 分制 3.0 -> 60 分，3.8 -> 76 分，百分制均分 = 68.0
    assert calculate_subjective_avg_score(answers) == 68.0

    # 1 分制（真实批改口径：每题 1 分）：1.0 -> 100 分，0.0 -> 0 分，均分 50.0
    one_point = [
        _answer(answer_id="b1", question_type=QuestionType.ESSAY, score=1.0, max_score=1.0),
        _answer(answer_id="b2", question_type=QuestionType.SCENARIO, score=0.0, max_score=1.0),
    ]
    assert calculate_subjective_avg_score(one_point) == 50.0

    # 混合自定义满分（如 10 分制与 15 分制演示数据）：8/10=80 分，12/15=80 分，均分 80.0
    mixed = [
        _answer(answer_id="c1", question_type=QuestionType.ESSAY, score=8.0, max_score=10.0),
        _answer(answer_id="c2", question_type=QuestionType.SCENARIO, score=12.0, max_score=15.0),
    ]
    assert calculate_subjective_avg_score(mixed) == 80.0


def test_subjective_avg_score_returns_none_when_no_subjective_scores() -> None:
    answers = [
        _answer(answer_id="a1", question_type=QuestionType.INDEFINITE, score=1.0),
        _answer(answer_id="a2", question_type=QuestionType.ESSAY, is_correct=None, score=None),
    ]
    assert calculate_subjective_avg_score(answers) is None
    assert calculate_subjective_avg_score([]) is None


def test_last_active_at_picks_latest_between_video_and_answer() -> None:
    t1 = datetime(2026, 12, 8, 18, 0, 0)
    t2 = datetime(2026, 12, 9, 20, 0, 0)
    progress = [
        VideoProgressRecord("course_001", "vid_01", "chap_001", completed_at=t2),
        VideoProgressRecord("course_001", "vid_02", "chap_001", completed_at=None),
    ]
    answers = [_answer(answered_at=t1)]
    assert calculate_last_active_at(progress, answers) == t2

    t3 = datetime(2026, 12, 10, 9, 0, 0)
    assert calculate_last_active_at(progress, [_answer(answered_at=t3)]) == t3


def test_last_active_at_returns_none_when_no_activity() -> None:
    progress = [VideoProgressRecord("course_001", "vid_01", "chap_001", completed_at=None)]
    assert calculate_last_active_at(progress, []) is None
    assert calculate_last_active_at([], []) is None


def test_build_student_profile_counts_distinct_courses_and_completed_videos() -> None:
    data = StudentLearningData(
        student_id="stu_1001",
        progress_records=(
            VideoProgressRecord("course_001", "vid_01", "chap_001", datetime(2026, 12, 8, 20, 0)),
            VideoProgressRecord("course_001", "vid_02", "chap_001", None),
            VideoProgressRecord("course_002", "vid_03", "chap_002", datetime(2026, 12, 9, 16, 0)),
        ),
        purchased_course_total_videos=5,
        answer_records=(
            _answer(answer_id="a1", is_correct=True, answered_at=datetime(2026, 12, 9, 17, 0)),
            _answer(
                answer_id="a2",
                question_type=QuestionType.ESSAY,
                is_correct=False,
                score=3.5,
                answered_at=datetime(2026, 12, 9, 15, 0),
            ),
        ),
    )
    profile = build_student_profile(data)
    assert profile.purchased_course_count == 2
    assert profile.completed_video_count == 2
    assert profile.total_video_count == 5
    assert profile.overall_accuracy == 0.5
    assert profile.subjective_avg_score == 70.0
    assert profile.last_active_at == datetime(2026, 12, 9, 17, 0)


# ---------------------------------------------------------------- LA-02 章节归属判定（决策 D-16）


def test_resolve_chapter_id_prefers_video_then_session_then_none() -> None:
    practice_answer = _answer(video_chapter_id="chap_video", session_chapter_id="chap_session")
    assert resolve_chapter_id(practice_answer) == "chap_video"

    exam_answer = _answer(video_chapter_id=None, session_chapter_id="chap_exam")
    assert resolve_chapter_id(exam_answer) == "chap_exam"

    orphan_answer = _answer(video_chapter_id=None, session_chapter_id=None)
    assert resolve_chapter_id(orphan_answer) is None


# ---------------------------------------------------------------- LA-03 趋势聚合


def test_aggregate_mastery_trend_groups_by_chapter_and_cn_date_sorted_asc() -> None:
    answers = [
        _answer(
            answer_id="a1",
            is_correct=True,
            answered_at=datetime(2026, 12, 9, 1, 0, 0),
            video_chapter_id="chap_001",
        ),
        _answer(
            answer_id="a2",
            is_correct=False,
            answered_at=datetime(2026, 12, 9, 10, 0, 0),
            video_chapter_id=None,
            session_chapter_id="chap_001",
        ),
        _answer(
            answer_id="a3",
            is_correct=True,
            answered_at=datetime(2026, 12, 8, 10, 0, 0),
            video_chapter_id="chap_001",
        ),
        _answer(
            answer_id="a4",
            is_correct=False,
            answered_at=datetime(2026, 12, 8, 11, 0, 0),
            video_chapter_id="chap_002",
        ),
        _answer(
            answer_id="a5",
            is_correct=None,
            score=None,
            answered_at=datetime(2026, 12, 8, 12, 0, 0),
            video_chapter_id="chap_001",
        ),
        _answer(
            answer_id="a6",
            is_correct=True,
            answered_at=datetime(2026, 12, 8, 13, 0, 0),
            video_chapter_id=None,
            session_chapter_id=None,
        ),
    ]
    titles = {"chap_001": "第 1 章 机器学习基础"}
    trend = aggregate_mastery_trend(answers, titles)

    assert len(trend) == 3
    assert (trend[0].date, trend[0].chapter_id, trend[0].chapter_title, trend[0].accuracy) == (
        "2026-12-08",
        "chap_001",
        "第 1 章 机器学习基础",
        1.0,
    )
    assert (trend[1].date, trend[1].chapter_id, trend[1].chapter_title, trend[1].accuracy) == (
        "2026-12-08",
        "chap_002",
        "chap_002",
        0.0,
    )
    assert (trend[2].date, trend[2].chapter_id, trend[2].accuracy) == (
        "2026-12-09",
        "chap_001",
        0.5,
    )


# ---------------------------------------------------------------- LA-04 薄弱点筛选


def test_select_weak_points_filters_strictly_below_60_percent_and_limits_top_3() -> None:
    answers: list[AnswerRecord] = []
    for i in range(5):
        answers.append(
            _answer(answer_id=f"e_{i}", is_correct=(i < 3), video_chapter_id="chap_exact_60")
        )
    for i in range(5):
        answers.append(
            _answer(answer_id=f"w1_{i}", is_correct=(i < 1), video_chapter_id="chap_weak_1")
        )
    for i in range(5):
        answers.append(
            _answer(
                answer_id=f"w2_{i}",
                is_correct=(i < 2),
                video_chapter_id=None,
                session_chapter_id="chap_weak_2",
            )
        )
    for i in range(2):
        answers.append(
            _answer(answer_id=f"w3_{i}", is_correct=(i < 1), video_chapter_id="chap_weak_3")
        )
    for i in range(20):
        answers.append(
            _answer(answer_id=f"w4_{i}", is_correct=(i < 11), video_chapter_id="chap_weak_4")
        )
    answers.append(_answer(answer_id="orphan", is_correct=False, video_chapter_id=None))
    answers.append(_answer(answer_id="ungraded", is_correct=None, video_chapter_id="chap_weak_1"))

    titles = {
        "chap_weak_1": "第 1 章",
        "chap_weak_2": "第 2 章",
        "chap_weak_3": "第 3 章",
        "chap_weak_4": "第 4 章",
    }
    weak = select_weak_points(answers, titles)

    assert [w.chapter_id for w in weak] == ["chap_weak_1", "chap_weak_2", "chap_weak_3"]
    assert [w.accuracy for w in weak] == [0.2, 0.4, 0.5]
    assert weak[0].correct_count == 1
    assert weak[0].total_count == 5


def test_select_weak_points_returns_fewer_than_3_when_few_qualify() -> None:
    answers = [_answer(answer_id="a1", is_correct=False, video_chapter_id="chap_001")]
    weak = select_weak_points(answers, {"chap_001": "第 1 章"})
    assert len(weak) == 1
    assert weak[0].chapter_id == "chap_001"
    assert weak[0].accuracy == 0.0


# ---------------------------------------------------------------- LA-05 归因兜底话术


def test_fallback_advice_format_matches_contract() -> None:
    assert (
        build_fallback_advice("第 1 章 机器学习基础", 0.55)
        == "章节「第 1 章 机器学习基础」正确率 55%，建议回看对应视频并加强练习"
    )
    assert (
        build_fallback_advice("第 2 章 神经网络", 1 / 3)
        == "章节「第 2 章 神经网络」正确率 33.3%，建议回看对应视频并加强练习"
    )
    assert format_accuracy_percent(0.0) == "0%"


# ---------------------------------------------------------------- 薄弱点深度归因证据裁剪


def test_truncate_text_and_infer_trend_direction() -> None:
    assert truncate_text(None) == ""
    assert truncate_text("  a   b\n c ") == "a b c"
    assert truncate_text("1234567890", max_len=5) == "1234…"

    p1 = TrendPoint("c1", "章1", "2026-12-08", 0.5)
    assert infer_trend_direction([p1]) == "insufficient"
    assert infer_trend_direction([p1, TrendPoint("c1", "章1", "2026-12-09", 0.7)]) == "improving"
    assert infer_trend_direction([p1, TrendPoint("c1", "章1", "2026-12-09", 0.3)]) == "declining"
    assert infer_trend_direction([p1, TrendPoint("c1", "章1", "2026-12-09", 0.52)]) == "stable"


def test_build_chapter_diagnosis_evidence_truncates_and_sorts_newest_wrong_answers() -> None:
    answers = tuple(
        _answer(
            answer_id=f"a_{i}",
            question_id=f"q_{i}",
            question_type=QuestionType.ESSAY if i % 2 == 0 else QuestionType.INDEFINITE,
            is_correct=False,
            answered_at=datetime(2026, 12, 8, i, 0, 0),
            video_chapter_id="chap_001",
            question_stem=f"题干 {i} " + "长" * 120,
            feedback=f"批改反馈 {i}",
        )
        for i in range(7)
    )
    data = StudentLearningData(
        student_id="stu_1001",
        progress_records=(
            VideoProgressRecord("course_001", "vid_01", "chap_001", datetime(2026, 12, 8, 9, 0)),
        ),
        purchased_course_total_videos=2,
        answer_records=answers,
        chapter_titles={"chap_001": "第 1 章"},
        course_videos=(
            VideoCatalogItem("vid_01", "chap_001", "course_001", "1.1 已看完", sort_order=1),
            VideoCatalogItem("vid_02", "chap_001", "course_001", "1.2 未看完", sort_order=2),
        ),
    )
    candidate = WeakPointCandidate("chap_001", "第 1 章", 0.0, 0, 7)
    trend = [
        TrendPoint("chap_001", "第 1 章", "2026-12-07", 0.4),
        TrendPoint("chap_001", "第 1 章", "2026-12-08", 0.0),
    ]
    evidence = build_chapter_diagnosis_evidence(data, candidate, trend)

    assert [v.video_id for v in collect_unwatched_videos(data)] == ["vid_02"]
    assert len(evidence.wrong_answers) == 5
    assert evidence.wrong_answers[0].question_id == "q_6"
    assert evidence.wrong_answers[0].stem.endswith("…")
    assert evidence.wrong_type_counts == {"essay": 4, "indefinite": 3}
    assert evidence.unwatched_video_titles == ("1.2 未看完",)
    assert evidence.trend_direction == "declining"
    assert evidence.latest_answered_at == datetime(2026, 12, 8, 6, 0, 0)


# ---------------------------------------------------------------- 对话式诊断确定性兜底


def test_fallback_chat_reply_covers_empty_weak_priority_and_summary_branches() -> None:
    empty_analytics = StudentAnalytics(
        student_id="stu_empty",
        profile=StudentProfile(0, 0, 0, None, None, None),
        trend=(),
        weak_points=(),
    )
    empty_reply = build_fallback_chat_reply(AnalyticsChatContext("stu_empty", empty_analytics))
    assert "暂无课程学习与作答记录" in empty_reply

    weak_analytics = StudentAnalytics(
        student_id="stu_1001",
        profile=StudentProfile(1, 2, 3, 0.5, 3.4, datetime(2026, 12, 9, 2, 0)),
        trend=(),
        weak_points=(WeakPoint("chap_002", "第 2 章 特征工程", 0.4, "建议回看 2.2 视频"),),
    )
    unwatched = (VideoCatalogItem("vid_03", "chap_002", "course_001", "2.2 特征缩放", 2),)

    # 问薄弱点
    weak_reply = build_fallback_chat_reply(
        AnalyticsChatContext(
            "stu_1001", weak_analytics, unwatched, message="重点分析薄弱项怎么补强"
        )
    )
    assert "第 2 章 特征工程" in weak_reply
    assert "40%" in weak_reply

    # 问优先级/复习计划
    prio_reply = build_fallback_chat_reply(
        AnalyticsChatContext(
            "stu_1001", weak_analytics, unwatched, message="帮我安排本周复习优先级"
        )
    )
    assert "2.2 特征缩放" in prio_reply
    assert "第 2 章 特征工程" in prio_reply

    # 默认首屏总结（有薄弱项）
    summary_reply = build_fallback_chat_reply(
        AnalyticsChatContext("stu_1001", weak_analytics, unwatched, message=None)
    )
    assert "50%" in summary_reply
    assert "主观题均分 3.4 分" in summary_reply

    # 无薄弱项 + 有未看视频 / 全部掌握
    good_analytics = StudentAnalytics(
        student_id="stu_good",
        profile=StudentProfile(1, 2, 3, 0.85, None, datetime(2026, 12, 9, 2, 0)),
        trend=(),
        weak_points=(),
    )
    assert "未发现正确率低于 60%" in build_fallback_chat_reply(
        AnalyticsChatContext("stu_good", good_analytics, message="有哪些薄弱点")
    )
    assert "2.2 特征缩放" in build_fallback_chat_reply(
        AnalyticsChatContext("stu_good", good_analytics, unwatched, message="总结")
    )
    assert "章节考试" in build_fallback_chat_reply(
        AnalyticsChatContext("stu_good", good_analytics, (), message="总结")
    )

    # 仅看视频无作答
    seed_analytics = StudentAnalytics(
        student_id="stu_seed",
        profile=StudentProfile(1, 1, 1, None, None, datetime(2026, 12, 9, 2, 0)),
        trend=(),
        weak_points=(),
    )
    assert "暂未产生已判分作答" in build_fallback_chat_reply(
        AnalyticsChatContext("stu_seed", seed_analytics, (), message="帮我安排复习优先级")
    ) or "建议按以下优先级" in build_fallback_chat_reply(
        AnalyticsChatContext("stu_seed", seed_analytics, (), message="帮我安排复习优先级")
    )
    assert "暂未产生已判分作答" in build_fallback_chat_reply(
        AnalyticsChatContext("stu_seed", seed_analytics, (), message=None)
    )


def test_practice_exam_overall_split_and_fallback_reply() -> None:
    answers = (
        AnswerRecord(
            answer_id="p1",
            question_id="q1",
            question_type=QuestionType.INDEFINITE,
            is_correct=True,
            score=1.0,
            answered_at=datetime(2026, 12, 8, 10, 0, 0),
            video_chapter_id="chap_001",
            session_type=SessionType.PRACTICE,
        ),
        AnswerRecord(
            answer_id="p2",
            question_id="q2",
            question_type=QuestionType.ESSAY,
            is_correct=True,
            score=0.8,
            answered_at=datetime(2026, 12, 8, 10, 5, 0),
            video_chapter_id="chap_001",
            session_type=SessionType.PRACTICE,
        ),
        AnswerRecord(
            answer_id="e1",
            question_id="q3",
            question_type=QuestionType.INDEFINITE,
            is_correct=False,
            score=0.0,
            answered_at=datetime(2026, 12, 9, 10, 0, 0),
            session_chapter_id="chap_001",
            session_type=SessionType.CHAPTER_EXAM,
        ),
        AnswerRecord(
            answer_id="e2",
            question_id="q4",
            question_type=QuestionType.SCENARIO,
            is_correct=False,
            score=0.4,
            answered_at=datetime(2026, 12, 9, 10, 10, 0),
            session_chapter_id="chap_001",
            session_type=SessionType.CHAPTER_EXAM,
        ),
    )
    titles = {"chap_001": "第 1 章 基础"}
    data = StudentLearningData(
        student_id="stu_split",
        progress_records=(
            VideoProgressRecord("c1", "v1", "chap_001", datetime(2026, 12, 8, 9, 0, 0)),
        ),
        purchased_course_total_videos=2,
        answer_records=answers,
        chapter_titles=titles,
    )

    profile = build_student_profile(data)
    assert profile.practice_accuracy == 1.0
    assert profile.exam_accuracy == 0.0
    assert profile.overall_accuracy == 0.5

    practice_only = filter_answers_by_session_type(answers, SessionType.PRACTICE)
    exam_only = filter_answers_by_session_type(answers, SessionType.CHAPTER_EXAM)
    p_stats = build_dimension_stats(practice_only, titles)
    e_stats = build_dimension_stats(exam_only, titles, advice_map={"chap_001": "复用归因"})
    assert p_stats.answered_count == 2
    assert p_stats.correct_count == 2
    assert p_stats.accuracy == 1.0
    assert p_stats.weak_points == ()
    assert e_stats.answered_count == 2
    assert e_stats.correct_count == 0
    assert e_stats.accuracy == 0.0
    assert e_stats.weak_points[0].advice == "复用归因"

    # 仅练习时考试正确率为 None；仅考试时练习正确率为 None
    only_p_profile = build_student_profile(
        StudentLearningData(student_id="stu_p", answer_records=tuple(practice_only))
    )
    assert only_p_profile.practice_accuracy == 1.0
    assert only_p_profile.exam_accuracy is None
    only_e_profile = build_student_profile(
        StudentLearningData(student_id="stu_e", answer_records=tuple(exam_only))
    )
    assert only_e_profile.practice_accuracy is None
    assert only_e_profile.exam_accuracy == 0.0

    # 对话兜底回复应同时体现视频进度、练习正确率、考试正确率、综合正确率
    analytics = StudentAnalytics(
        student_id="stu_split",
        profile=profile,
        trend=(),
        weak_points=(),
    )
    reply = build_fallback_chat_reply(AnalyticsChatContext("stu_split", analytics))
    assert "视频完成进度 1/2" in reply
    assert "练习正确率 100%" in reply
    assert "考试正确率 0%" in reply
    assert "综合正确率 50%" in reply

    # 情绪安抚 + 学情分析
    emotion_reply = build_fallback_chat_reply(
        AnalyticsChatContext("stu_split", analytics, message="学不下去了，真的很难学")
    )
    assert "别给自己太大压力" in emotion_reply
    assert "练习正确率 100%" in emotion_reply
    assert "考试正确率 0%" in emotion_reply

    # 礼貌寒暄拉回学情分析
    small_talk_reply = build_fallback_chat_reply(
        AnalyticsChatContext("stu_split", analytics, message="你好，你是谁")
    )
    assert "学习分析助手" in small_talk_reply
    assert "视频进度" in small_talk_reply

    # 无关话题礼貌拒答
    off_topic_reply = build_fallback_chat_reply(
        AnalyticsChatContext("stu_split", analytics, message="今天天气怎么样，帮我推荐股票")
    )
    assert "无法回答" in off_topic_reply
    assert "学情分析" in off_topic_reply
