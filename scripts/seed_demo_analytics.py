"""为演示账号（张同学 / stu_1001）生成学情分析看板用的演示数据（幂等，可重复执行）。

用法（项目根目录）：

    python -m scripts.seed_demo_analytics                  # 默认 stu_1001
    python -m scripts.seed_demo_analytics --student stu_1001
    python -m scripts.seed_demo_analytics --days 30        # 铺开的时间跨度

产出（学情看板 https://<域名>/analytics 需要的三张表都有数据）：

1. **学习进度**：跨 5 门课程，已学完 11 个视频 / 共 14 个（留 3 个没看完，
   「已完成视频 x/y」面板才有对比意义），完成时间分布在最近 N 天。
2. **练习与章节考试会话**（practice_session + practice_question + practice_answer）：
   - 5 个章节强弱分明：机器学习入门 ~86%、Transformer 实战 ~64%、
     ECharts 可视化 ~50%、Spring Security 实战 ~44%、Vue 3 组件化 ~29%；
   - 覆盖 indefinite / essay / code / scenario 四种题型（主观题带分数，
     「主观题均分」面板才有值）；
   - 少量作答 is_correct 留空（未判分，不计入正确率，模拟"交了卷还没判"）；
   - 每天 1~2 场、日期分散 → 「掌握度趋势」图有多个折线点；
   - 低于 60% 的章节正好 3 个 → 「需要加强」面板有内容。
3. **幂等**：所有生成的会话 / 题目 / 作答 id 都带 `demo_an_` 前缀，
   重复执行先删后建；学习进度按 (student_id, video_id) 幂等 upsert，
   不会与 scripts/seed.py 冲突。

注意：这些是**造出来的占位数据**，用于联调演示看板，
不代表真实学员行为；真实学情由学员自己练出来。
"""

# ruff: noqa: E402  # 必须先加载 .env，再初始化数据库模块
from __future__ import annotations

import argparse
import random
from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal

from dotenv import load_dotenv
from sqlalchemy import delete, select

load_dotenv()  # .env 中的 DATABASE_URL 需在 shared 导入前生效

from shared.common.enums import (
    PracticeStatus,
    QuestionStatus,
    QuestionType,
    SessionType,
)
from shared.common.util.date_util import now_cn_naive
from shared.infrastructure.db import SessionLocal
from shared.infrastructure.db.models import (
    Chapter,
    Course,
    PracticeAnswer,
    PracticeQuestion,
    PracticeSession,
    StudentVideoProgress,
    Video,
)

ID_PREFIX = "demo_an_"

#: 演示学员（scripts/seed.py 建的张同学）
DEFAULT_STUDENT_ID = "stu_1001"

#: 题型在每次会话里轮换，保证四种题型都有数据
TYPE_CYCLE: tuple[QuestionType, ...] = (
    QuestionType.INDEFINITE,
    QuestionType.ESSAY,
    QuestionType.CODE,
    QuestionType.SCENARIO,
)

#: 主观题（论述 / 场景）满分
SUBJECTIVE_FULL_SCORE: dict[QuestionType, float] = {
    QuestionType.ESSAY: 10.0,
    QuestionType.SCENARIO: 15.0,
}

#: 客观题满分
OBJECTIVE_FULL_SCORE: float = 2.0


@dataclass(frozen=True)
class ChapterPlan:
    """一个章节的演示画像：目标正确率、会话场次、完成视频数。"""

    course_keyword: str
    slug: str
    target_accuracy: float
    session_count: int
    completed_videos: int
    exam_sessions: int = 1
    question_min: int = 4
    question_max: int = 6


#: 章节画像（关键词用于在库里定位课程，认不出来会直接报错）
CHAPTER_PLANS: tuple[ChapterPlan, ...] = (
    ChapterPlan("机器学习基础", "ml", 0.86, session_count=8, completed_videos=3, exam_sessions=1),
    ChapterPlan("Transformer", "tf", 0.64, session_count=7, completed_videos=5, exam_sessions=1),
    ChapterPlan("ECharts", "ec", 0.50, session_count=5, completed_videos=1, exam_sessions=0),
    ChapterPlan("Spring Security", "ss", 0.44, session_count=6, completed_videos=1, exam_sessions=1),
    ChapterPlan("Vue", "vue", 0.29, session_count=5, completed_videos=1, exam_sessions=0),
)


@dataclass
class ChapterBundle:
    """库里定位到的章节及其视频。"""

    course: Course
    chapter: Chapter
    videos: list[Video] = field(default_factory=list)


def _find_course(db, keyword: str) -> Course | None:
    """按课程名关键词定位课程（取第一个命中）。"""
    rows = db.scalars(select(Course).where(Course.title.like(f"%{keyword}%"))).all()
    if not rows:
        return None
    # 优先有章节的课程
    rows = sorted(rows, key=lambda c: c.listed is False)
    return rows[0]


def _bundle_for(db, plan: ChapterPlan) -> ChapterBundle:
    """定位章节及其视频，认不出来就报错（不静默跳过，避免看板缺数据）。

    先按**章节名**找（演示课件的关键词多在章节名里，如「【演示】ECharts …」），
    找不到再按课程名找。
    """
    chapters = list(
        db.scalars(
            select(Chapter).where(Chapter.title.like(f"%{plan.course_keyword}%")).order_by(
                Chapter.chapter_id
            )
        ).all()
    )
    if chapters:
        chapter = chapters[0]
        course = db.get(Course, chapter.course_id)
    else:
        course = _find_course(db, plan.course_keyword)
        if course is None:
            raise SystemExit(f"演示数据生成失败：库里找不到章节或课程「{plan.course_keyword}」")
        chapter = db.scalars(
            select(Chapter).where(Chapter.course_id == course.course_id).order_by(Chapter.chapter_id)
        ).first()
        if chapter is None:
            raise SystemExit(f"演示数据生成失败：课程「{course.title}」下没有章节")
    videos = list(
        db.scalars(
            select(Video)
            .where(Video.chapter_id == chapter.chapter_id)
            .order_by(Video.sort_order, Video.video_id)
        ).all()
    )
    if not videos:
        raise SystemExit(f"演示数据生成失败：章节「{chapter.title}」下没有视频")
    return ChapterBundle(course=course, chapter=chapter, videos=videos)


def _question_payload(
    rng: random.Random, qtype: QuestionType, chapter_title: str, index: int
) -> tuple[dict, dict, str]:
    """造一道题的 (content, reference_answer, explanation)。"""
    stem = f"（{chapter_title}）关于本节核心概念的判断题第 {index} 题，请结合课件内容作答。"
    if qtype is QuestionType.INDEFINITE:
        content = {
            "stem": stem,
            "options": [
                {"label": "A", "text": "该结论在课件给出的前提下成立"},
                {"label": "B", "text": "该结论与课件前提无关"},
                {"label": "C", "text": "课件中未涉及该结论"},
                {"label": "D", "text": "以上说法都不准确"},
            ],
        }
        reference = {"answer": [0]}
        explanation = "课件明确给出了该结论成立的前提，A 项正确。"
    elif qtype is QuestionType.CODE:
        content = {
            "stem": stem,
            "code": "def load(path):\n    ___(1)___\n    return data",
            "blanks": 1,
        }
        reference = {"answer": ["with open(path, encoding='utf-8') as f:"]}
        explanation = "读取文件应使用 with open(...) 上下文管理器，保证资源释放。"
    elif qtype is QuestionType.SCENARIO:
        content = {
            "scenario": f"你在实际项目里遇到「{chapter_title}」相关的线上问题，需要给出处理方案。",
            "stem": stem,
        }
        reference = {
            "points": [
                "先定位问题范围与复现路径",
                "对照课件给出原理层面的解释",
                "给出可落地的排查与修复步骤",
            ]
        }
        explanation = "按「定位-解释-方案」三段式作答，要点齐全即可。"
    else:  # essay
        content = {"stem": stem}
        reference = {
            "points": [
                "说明该概念的定义与适用边界",
                "结合课件案例展开说明",
                "指出常见误区与改进建议",
            ]
        }
        explanation = "论述题按 3 个要点作答，条理清晰即可拿分。"
    return content, reference, explanation


def _clear_previous(db, student_id: str) -> int:
    """删掉上一次生成的会话 / 题目 / 作答（学习进度走 upsert，不删）。"""
    # 先把 id 查出来再删：MySQL 不允许在 DELETE 的子查询里引用同一张表（1093）
    question_ids = list(
        db.scalars(
            select(PracticeQuestion.question_id).where(
                PracticeQuestion.question_id.like(f"{ID_PREFIX}%")
            )
        )
    )
    answer_ids = list(
        db.scalars(
            select(PracticeAnswer.answer_id).where(
                PracticeAnswer.answer_id.like(f"{ID_PREFIX}%")
            )
        )
    )
    session_ids = list(
        db.scalars(
            select(PracticeSession.practice_id).where(
                PracticeSession.practice_id.like(f"{ID_PREFIX}%")
            )
        )
    )
    removed = db.execute(delete(PracticeAnswer).where(PracticeAnswer.answer_id.in_(answer_ids))).rowcount
    removed += db.execute(
        delete(PracticeQuestion).where(PracticeQuestion.question_id.in_(question_ids))
    ).rowcount
    removed += db.execute(
        delete(PracticeSession).where(PracticeSession.practice_id.in_(session_ids))
    ).rowcount
    return removed


def _seed_progress(db, student_id: str, bundle: ChapterBundle, plan: ChapterPlan, rng, days: int) -> int:
    """写入学习进度：完成前 N 个视频，其余留空（未学完）。"""
    today = now_cn_naive().replace(hour=20, minute=0, second=0, microsecond=0)
    created = 0
    for order, video in enumerate(bundle.videos):
        existing = db.scalars(
            select(StudentVideoProgress).where(
                StudentVideoProgress.student_id == student_id,
                StudentVideoProgress.video_id == video.video_id,
            )
        ).first()
        if order < plan.completed_videos:
            completed_at = today - timedelta(days=days - 1 - rng.randint(0, max(days - 1, 1)))
            if existing is None:
                db.add(
                    StudentVideoProgress(
                        student_id=student_id,
                        video_id=video.video_id,
                        chapter_id=video.chapter_id,
                        completed_at=completed_at,
                    )
                )
                created += 1
            elif existing.completed_at is None:
                existing.completed_at = completed_at
        elif existing is None:
            db.add(
                StudentVideoProgress(
                    student_id=student_id,
                    video_id=video.video_id,
                    chapter_id=video.chapter_id,
                    completed_at=None,
                )
            )
            created += 1
    return created


def _seed_sessions(
    db, student_id: str, bundle: ChapterBundle, plan: ChapterPlan, rng, days: int
) -> tuple[int, int, int]:
    """写入练习 / 章节考试会话、题目与作答记录。

    三张表之间有外键（session <- question <- answer），MySQL/InnoDB 立即校验，
    而 ORM 没有声明 relationship 时不保证插入顺序，
    所以这里按「会话 -> 题目 -> 作答」显式 flush（与 scripts/seed.py 同一处理）。
    """
    today = now_cn_naive().replace(hour=21, minute=0, second=0, microsecond=0)
    # 不铺到「今天」：自主练习每天限 2 场、章节考试限 1 场（FR-040），
    # 演示数据占了今天的额度，学员就练不了了；学习进度不受影响（可以算今天）。
    day_offsets = sorted(
        {rng.randint(1, max(days - 1, 1)) for _ in range(plan.session_count)},
        reverse=True,
    )
    sessions = questions = answers = 0
    for session_index, day_offset in enumerate(day_offsets[: plan.session_count]):
        session_type = (
            SessionType.CHAPTER_EXAM
            if session_index < plan.exam_sessions
            else SessionType.PRACTICE
        )
        started_at = (today - timedelta(days=day_offset)).replace(
            hour=19, minute=30 + (session_index % 3) * 10
        )
        practice_id = f"{ID_PREFIX}s_{student_id}_{plan.slug}_{session_index:02d}"
        count = rng.randint(plan.question_min, plan.question_max)
        session = PracticeSession(
            practice_id=practice_id,
            student_id=student_id,
            course_id=bundle.course.course_id,
            course_title=bundle.course.title,
            chapter_id=bundle.chapter.chapter_id,
            video_ids=[v.video_id for v in bundle.videos],
            session_type=session_type,
            started_at=started_at,
            submitted_at=started_at + timedelta(minutes=count * 3),
            total_score=Decimal("0"),
            full_score=Decimal("0"),
            status=PracticeStatus.SUBMITTED,
        )
        db.add(session)
        db.flush()
        sessions += 1

        # 先把题目落库
        plans: list[tuple[str, QuestionType, str]] = []
        for q_index in range(count):
            qtype = TYPE_CYCLE[(session_index + q_index) % len(TYPE_CYCLE)]
            question_id = f"{ID_PREFIX}q_{student_id}_{plan.slug}_{session_index:02d}_{q_index:02d}"
            content, reference, explanation = _question_payload(
                rng, qtype, bundle.chapter.title, q_index + 1
            )
            db.add(
                PracticeQuestion(
                    question_id=question_id,
                    practice_id=practice_id,
                    video_id=bundle.videos[q_index % len(bundle.videos)].video_id,
                    question_type=qtype,
                    content=content,
                    reference_answer=reference,
                    explanation=explanation,
                    status=QuestionStatus.ACTIVE,
                    created_at=started_at,
                )
            )
            plans.append((question_id, qtype, explanation))
            questions += 1
        db.flush()

        # 再写作答
        total_score = Decimal("0")
        full_score = Decimal("0")
        for q_index, (question_id, qtype, explanation) in enumerate(plans):
            # 学习曲线：越近的场次正确率越高（早期弱、后期强）
            progress = session_index / max(len(day_offsets[: plan.session_count]) - 1, 1)
            accuracy_now = min(0.97, max(0.05, plan.target_accuracy * (0.72 + 0.56 * progress)))
            is_correct = rng.random() < accuracy_now
            # 约 6% 的作答留空未判分（不计入正确率，模拟"交了卷还没判"）
            ungraded = rng.random() < 0.06
            if qtype in SUBJECTIVE_FULL_SCORE:
                item_full = SUBJECTIVE_FULL_SCORE[qtype]
                score = round(item_full * (1.0 if is_correct else rng.uniform(0.3, 0.7)), 1)
            else:
                item_full = OBJECTIVE_FULL_SCORE
                score = item_full if is_correct else 0.0
            full_score += Decimal(str(item_full))
            if not ungraded:
                total_score += Decimal(str(score))
            answered_at = started_at + timedelta(minutes=q_index * 3 + 2)
            db.add(
                PracticeAnswer(
                    answer_id=f"{ID_PREFIX}a_{student_id}_{plan.slug}_{session_index:02d}_{q_index:02d}",
                    practice_id=practice_id,
                    question_id=question_id,
                    student_id=student_id,
                    answer_content={"text": f"演示作答 {q_index + 1}"},
                    is_correct=None if ungraded else is_correct,
                    score=Decimal(str(score)),
                    feedback="回答正确，继续保持。" if is_correct else explanation,
                    answered_at=answered_at,
                )
            )
            answers += 1
        session.total_score = total_score
        session.full_score = full_score
    return sessions, questions, answers


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--student", default=DEFAULT_STUDENT_ID, help="学员 id（默认 stu_1001 张同学）")
    parser.add_argument("--days", type=int, default=21, help="数据铺开的天数（默认 21）")
    parser.add_argument("--seed", type=int, default=20261213, help="随机种子（保证可复现）")
    args = parser.parse_args()

    rng = random.Random(args.seed)
    with SessionLocal.begin() as db:
        removed = _clear_previous(db, args.student)
        progress_created = sessions = questions = answers = 0
        for plan in CHAPTER_PLANS:
            bundle = _bundle_for(db, plan)
            progress_created += _seed_progress(db, args.student, bundle, plan, rng, args.days)
            s, q, a = _seed_sessions(db, args.student, bundle, plan, rng, args.days)
            sessions += s
            questions += q
            answers += a
    print(
        f"学情演示数据已写入 {args.student}："
        f"清理旧行 {removed}，新增进度 {progress_created}，"
        f"会话 {sessions}，题目 {questions}，作答 {answers}（跨度 {args.days} 天）"
    )


if __name__ == "__main__":
    main()
