"""开发/联调用的种子数据（决策 P-10）。

用法（项目根目录）：

    python -m scripts.seed

产出：1 门课程、1 个章节、3 个视频（含 contentMd 与 summary）、1 名学生的视频完成记录。
全员联调都用这份数据，不要各自造数据。

注意：contentMd / summary 是**造出来的占位内容**（用 filler 拼到目标字数），
目的是让题量映射（FR-014 :428）与代码题判断（FR-015 :432）能被稳定触发；
真实课件内容由教研提供（需求书 §8.3.15 :469-474）。
"""

from __future__ import annotations

from dotenv import load_dotenv

load_dotenv()  # .env 中的 DATABASE_URL 需在 shared 导入前生效

from shared.common.util.string_util import count_chars, has_long_code_block
from shared.infrastructure.db import SessionLocal, init_db
from shared.infrastructure.db.models import (
    Chapter,
    Course,
    PracticeAnswer,
    PracticeQuestion,
    PracticeSession,
    StudentVideoProgress,
    Video,
)
from shared.common.util.date_util import utc_now_naive

STUDENT_ID = "stu_1001"
COURSE_ID = "course_001"
CHAPTER_ID = "chap_001"

_PARAGRAPH = (
    "机器学习是让程序从数据中学习规律的方法。监督学习使用带标签的数据训练模型，"
    "常见任务包括分类与回归；无监督学习在没有标签的数据里发现结构，常见任务包括聚类与降维。"
    "训练集用来拟合参数，验证集用来挑选超参数，测试集只在最后评估一次，用来估计泛化能力。"
    "过拟合指模型在训练集上表现很好、在测试集上表现很差，通常因为模型容量过大或训练数据不足；"
    "欠拟合则相反，模型连训练集都拟合不好。常见缓解手段包括正则化、交叉验证、早停与数据增强。"
)


def _filler(target_chars: int) -> str:
    """把段落重复到目标字数（去掉代码块与标记后的口径）。"""
    body = _PARAGRAPH
    while count_chars(body) < target_chars:
        body += "\n\n" + _PARAGRAPH
    return body


def _code_block(lines: int = 18) -> str:
    body = "\n".join(f"    step_{i} = value * {i}" for i in range(lines))
    return f"```python\ndef demo(value):\n{body}\n    return step_{lines - 1}\n```"


def build_videos() -> list[Video]:
    return [
        Video(
            video_id="vid_01",
            chapter_id=CHAPTER_ID,
            course_id=COURSE_ID,
            title="1.1 机器学习概述与监督学习",
            duration_seconds=1500,  # 25 分钟
            mp4_url="https://example.com/videos/vid_01.mp4",
            sort_order=1,
            # 目标：1500–4000 字 → 12 不定项 + 4 论述；含 ≥15 行代码块 → 出 1 道代码填空
            content_md=f"# 机器学习概述\n\n{_filler(1800)}\n\n{_code_block(18)}\n",
            summary="监督学习与无监督学习的区别；训练集/验证集/测试集的划分原则。",
        ),
        Video(
            video_id="vid_02",
            chapter_id=CHAPTER_ID,
            course_id=COURSE_ID,
            title="1.2 过拟合与正则化",
            duration_seconds=1800,  # 30 分钟
            mp4_url="https://example.com/videos/vid_02.mp4",
            sort_order=2,
            # 目标：<1500 字 → 10 不定项 + 3 论述；无代码块 → 静默跳过代码填空
            content_md=f"# 过拟合与正则化\n\n{_filler(900)}\n",
            summary="过拟合与欠拟合的判别；L1/L2 正则化、交叉验证与早停的作用。",
        ),
        Video(
            video_id="vid_03",
            chapter_id=CHAPTER_ID,
            course_id=COURSE_ID,
            title="1.3 模型评估指标",
            duration_seconds=2100,  # 35 分钟
            mp4_url="https://example.com/videos/vid_03.mp4",
            sort_order=3,
            # 目标：>4000 字 → 15 不定项 + 5 论述
            content_md=f"# 模型评估指标\n\n{_filler(4500)}\n",
            summary="准确率、精确率、召回率、F1 与 ROC-AUC 的适用场景；类别不平衡时的指标选择。",
        ),
    ]


def seed() -> None:
    init_db()
    with SessionLocal() as session:
        # 幂等：先清掉同 id 的旧数据
        for model, column in (
            (PracticeAnswer, PracticeAnswer.practice_id),
            (PracticeQuestion, PracticeQuestion.practice_id),
            (PracticeSession, PracticeSession.practice_id),
        ):
            session.query(model).filter(column.in_(["pr_seed_001"])).delete(
                synchronize_session=False
            )
        session.query(StudentVideoProgress).filter(
            StudentVideoProgress.student_id == STUDENT_ID
        ).delete(synchronize_session=False)
        session.query(Video).filter(Video.course_id == COURSE_ID).delete(
            synchronize_session=False
        )
        session.query(Chapter).filter(Chapter.chapter_id == CHAPTER_ID).delete(
            synchronize_session=False
        )
        session.query(Course).filter(Course.course_id == COURSE_ID).delete(
            synchronize_session=False
        )
        session.flush()

        session.add(
            Course(
                course_id=COURSE_ID,
                title="机器学习入门",
                subject_level1="人工智能",
                subject_level2="机器学习",
                description="分组项目联调用示例课程",
            )
        )
        # 按依赖顺序 flush：模型里只声明了 FK、没有 ORM relationship，
        # SQLAlchemy 不保证插入顺序；SQLite 默认不校验外键看不出来，
        # MySQL/InnoDB 会直接报 "Cannot add or update a child row"。
        session.flush()
        session.add(
            Chapter(
                chapter_id=CHAPTER_ID,
                course_id=COURSE_ID,
                document_id="doc_001",
                title="第 1 章 机器学习基础",
                content_md="# 第 1 章\n\n章节级课件内容（助教 RAG 数据源）。",
                sort_order=1,
            )
        )
        session.flush()
        videos = build_videos()
        session.add_all(videos)
        session.flush()
        now = utc_now_naive()
        session.add_all(
            [
                StudentVideoProgress(
                    student_id=STUDENT_ID,
                    video_id=video.video_id,
                    chapter_id=CHAPTER_ID,
                    completed_at=now,
                )
                for video in videos
            ]
        )
        session.commit()

        print(f"已写入课程 {COURSE_ID} / 章节 {CHAPTER_ID} / 学生 {STUDENT_ID}")
        for video in videos:
            content = video.content_md or ""
            print(
                f"  {video.video_id} {video.title} | 时长 {video.duration_seconds // 60} 分钟"
                f" | 字数 {count_chars(content)} | 含长代码块 {has_long_code_block(content)}"
            )
        total_minutes = sum(v.duration_seconds for v in videos) // 60
        print(f"  三个视频合计 {total_minutes} 分钟（前端 45–120 分钟校验用）")


if __name__ == "__main__":
    seed()
