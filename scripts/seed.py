"""开发/联调用的种子数据（决策 P-10）。

用法（项目根目录）：

    python -m scripts.seed
    python -m scripts.seed --materials-only  # 只补缺失的目录课程、章节和课件

产出：
1. **联调课程** `course_001`（机器学习入门）：1 个章节、3 个视频（含 contentMd 与 summary）、
   1 名学生的视频完成记录。学情看板与自主练习的演示数据依赖它，
   但 `listed = False`——**它不出现在主页课程列表里**。
2. **主页课程**：上游课程系统**全部 4 页**去重后的 **32 门**课程（决策 D-14 档位 A：
   一次性导入快照，运行时只读本地库）。上游四页共 38 条记录，按课程 id 去重后
   32 门（JavaSE 六部分在第 1 / 2 / 3 页重复出现）。
   课程名 / 课时数 / 时长 / 简介**与快照逐字一致**，
   快照原文在 `scripts/data/upstream_courses_page1..4.json`，本脚本不改一个字。
   封面按课程名用 H3 生图模型生成后放在 `frontend/public/covers/upstream/`，
   这里只存相对路径。另加载 Transformer 原样例和 31 份演示课件。
3. **演示学员账号**（决策 D-19）：`student` 表里一行 `stu_1001`，
   登录手机号 `13800000000`、口令 `stu123`（库里存 bcrypt 哈希）。
4. **演示学员的购课记录**（决策 D-20）：`stu_1001` × `course_001` 一行有效购课。
   仅在全量模式下补缺，不重置已有账号或退课状态，不为公开课程添加购课记录。

全员联调都用这份数据，不要各自造数据。

注意：course_001 的 contentMd / summary 是**造出来的占位内容**（用 filler 拼到目标字数），
目的是让题量映射（FR-014 :428）与代码题判断（FR-015 :432）能被稳定触发；
真实课件内容由教研提供（需求书 §8.3.15 :469-474）。

老库注意：`course` 表新增过 `cover_url` / `lesson_num` / `duration_seconds` / `listed` 列，
老库先 `alembic stamp head` 再 `alembic upgrade head`（见 AGENTS.md）。
"""

# ruff: noqa: E402  # 必须先加载 .env，再初始化数据库模块
from __future__ import annotations

import argparse
import html as html_lib
import json
import re
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.orm import Session

load_dotenv()  # .env 中的 DATABASE_URL 需在 shared 导入前生效

from contexts.platform.infrastructure.demo_accounts import (
    DEMO_STUDENT_ID,
    DEMO_STUDENT_MOBILE,
    build_demo_student_row,
)
from scripts.course_materials import seed_course_materials
from shared.common.enums import PurchaseStatus
from shared.common.util.date_util import cn_now_naive, now_cn_naive
from shared.common.util.string_util import count_chars, has_long_code_block, mask_phone
from shared.infrastructure.db import SessionLocal, init_db
from shared.infrastructure.db.models import (
    Chapter,
    Course,
    Student,
    StudentCoursePurchase,
    StudentVideoProgress,
    Video,
)

STUDENT_ID = "stu_1001"
COURSE_ID = "course_001"
CHAPTER_ID = "chap_001"

# ---------------------------------------------------------------- 上游课程快照

# 上游课程列表的四页原始返回（上游共 38 门 / 4 页）。
# 四页合计 38 条记录，**按课程 id 去重后 32 门**（JavaSE 六部分在第 1/2/3 页重复出现）。
UPSTREAM_SNAPSHOT_PATHS: tuple[Path, ...] = tuple(
    Path(__file__).parent / "data" / f"upstream_courses_page{page}.json" for page in (1, 2, 3, 4)
)

# 上游一级 / 二级分类 id → 分类名。
# 来源：上游 GET /eduservice/subject/getAllSubject 的实时返回
# （2026-12-11 拉取，与 data/mbz-edu-frontend/src/api/course.js 的 FALLBACK_SUBJECTS 一致）。
UPSTREAM_SUBJECT_NAMES: dict[str, str] = {
    "1934275035996008450": "人工智能",
    "2114657204919508994": "大模型应用开发岗",
    "2114657205011783682": "大模型算法开发岗",
    "2114657479080189954": "大模型公共知识",
    "1934275036142809090": "前端开发",
    "1934275036176363522": "JavaScript",
    "1934275036218306561": "jquery",
    "1934275036251860994": "后端开发",
    "1934275036285415426": "Java基础",
    "1934275036327358466": "JavaEE",
    "1934275036365107201": "框架技术",
    "1934275036407050241": "操作系统与架构设计",
    "1934275036448993282": "实战项目",
    "1934275036495130625": "数据库开发",
    "1934275036528685058": "数据库与JDBC",
}

# 两门课的二级分类 id **不在**上游分类树里，只能按内容推断：
# 1. 第十一模块 LangChain 与 Agent（1934275036071505921）→ 大模型应用开发岗
# 2. 每章作业详解（1514842693199998977）→ 作业讲解，配套 Java / 大模型课程
#    （同父分类下还有 Mybatis-plus、JavaEE 项目，均为后端 / Java 系课程）
# 上游补分类后应改这里。
UPSTREAM_SUBJECT_NAME_OVERRIDES: dict[str, str] = {
    "1934275036071505921": "大模型应用开发岗",
    "1514842693199998977": "作业讲解",
}

# 一级分类 id 不在上游树里的老分类（父分类 1514842693166444546）：
# 其下三门课（每章作业详解 / Mybatis-plus技术精讲 / JavaEE项目）都是 Java 后端系，
# 按内容归到「后端开发」。同样属**推断**。
UPSTREAM_SUBJECT_PARENT_NAME_OVERRIDES: dict[str, str] = {
    "1514842693166444546": "后端开发",
}

# 课程 id → 本地封面（按课程名用 H3 生成，与主页同一套配色）。
UPSTREAM_COVER_FILES: dict[str, str] = {
    "1947866074820304898": "/covers/upstream/c1-transformer.jpg",
    "2014626224582877186": "/covers/upstream/c2-compute.jpg",
    "2033791137406443522": "/covers/upstream/c3-knowledge-graph.jpg",
    "2047312790451048449": "/covers/upstream/c4-finetune.jpg",
    "2082005650240622594": "/covers/upstream/c5-engineering.jpg",
    "2033792899345473538": "/covers/upstream/c6-agent.jpg",
    "1473766052560158722": "/covers/upstream/c7-java-basics.jpg",
    "1473766052782456834": "/covers/upstream/c8-java-oop-prep.jpg",
    "1473766052836982786": "/covers/upstream/c9-java-oop-core.jpg",
    "1473766052883120130": "/covers/upstream/c10-java-collections.jpg",
    "1473766052925063170": "/covers/upstream/c11-java-patterns.jpg",
    "1473766052967006210": "/covers/upstream/c12-data-structures.jpg",
    "1592816960908980226": "/covers/upstream/c13-springboot.jpg",
    "1594643464903094273": "/covers/upstream/c14-git.jpg",
    "1599714081352347650": "/covers/upstream/c15-elasticsearch.jpg",
    "1623874467156619265": "/covers/upstream/c16-microservices.jpg",
    "1634784102478721025": "/covers/upstream/c17-ssm.jpg",
    "1653295704915972097": "/covers/upstream/c18-linux.jpg",
    "1928275357156421633": "/covers/upstream/c19-mysql.jpg",
    "1473767671121092610": "/covers/upstream/c20-redis.jpg",
    "1473767670588416001": "/covers/upstream/c21-jdbc.jpg",
    "1473767670710050817": "/covers/upstream/c22-js-frameworks.jpg",
    "1473767670965903362": "/covers/upstream/c23-property-system.jpg",
    "1473767671007846402": "/covers/upstream/c24-spring-security.jpg",
    "1473767671158841346": "/covers/upstream/c25-springcloud.jpg",
    "1486870786752380930": "/covers/upstream/c26-vue.jpg",
    "1486876139040800770": "/covers/upstream/c27-rabbitmq.jpg",
    "1486879150530101250": "/covers/upstream/c28-docker.jpg",
    "1507211985778499586": "/covers/upstream/c29-homework.jpg",
    "1516829606630928386": "/covers/upstream/c30-html-css.jpg",
    "1517831806391955457": "/covers/upstream/c31-js-jquery.jpg",
    "1528585827788623874": "/covers/upstream/c32-jsp-servlet.jpg",
}

# 早期为演示临时补的样例课程（course_002~009）：全量导入时下架，保留已有引用。
LEGACY_CATALOG_COURSE_IDS: tuple[str, ...] = tuple(f"course_{i:03d}" for i in range(2, 10))


def _plain_text(raw_html: str | None) -> str:
    """把上游 HTML 简介洗成纯文本：去标签、解实体（&nbsp; &ldquo; …）、压空白。"""
    if not raw_html:
        return ""
    text = re.sub(r"<[^>]+>", " ", raw_html)
    text = html_lib.unescape(text)
    text = text.replace("\xa0", " ")
    return re.sub(r"\s+", " ", text).strip()


def _subject_name(subject_id: str | None) -> str | None:
    if not subject_id:
        return None
    return UPSTREAM_SUBJECT_NAME_OVERRIDES.get(subject_id) or UPSTREAM_SUBJECT_NAMES.get(subject_id)


def _subject_parent_name(subject_id: str | None) -> str | None:
    """一级分类名。老分类树里有一级分类 id 也不在上游树中，按内容推断。"""
    if not subject_id:
        return None
    return UPSTREAM_SUBJECT_PARENT_NAME_OVERRIDES.get(subject_id) or UPSTREAM_SUBJECT_NAMES.get(
        subject_id
    )


def load_upstream_courses() -> list[dict[str, object]]:
    """读上游课程快照（四页），**按课程 id 去重**后转成本地 course 表需要的字段。

    上游四页合计 38 条记录，去重后 **32 门**：JavaSE 六部分在第 1 / 2 / 3 页各出现两次。
    去重按**首次出现**的顺序保留（先到先得），课程名、课时数、时长**原样取用**，一个字都不改。
    """
    rows: list[dict[str, object]] = []
    seen: set[str] = set()
    for path in UPSTREAM_SNAPSHOT_PATHS:
        raw = json.loads(path.read_text(encoding="utf-8"))
        for item in raw["data"]["items"]:
            course_id = str(item["id"])
            if course_id in seen:
                continue
            seen.add(course_id)
            # 上游 duration 可能是 null（如 MYSQL技术）——如实存 None，不编造 0。
            duration = item.get("duration")
            rows.append(
                {
                    "course_id": course_id,
                    "title": str(item["title"]),
                    "description": _plain_text(item.get("description")),
                    "subject_level1": _subject_parent_name(item.get("subjectParentId")),
                    "subject_level2": _subject_name(item.get("subjectId")),
                    "cover_url": UPSTREAM_COVER_FILES.get(course_id),
                    "lesson_num": int(item["lessonNum"]),
                    "duration_seconds": int(duration) if duration is not None else None,
                    "listed": True,
                }
            )
    return rows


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


def seed_upstream_courses(
    session: Session, *, missing_only: bool = False
) -> list[dict[str, object]]:
    """同步目录快照，保留已有章节、课件及其关联记录。"""
    rows = load_upstream_courses()
    if not missing_only:
        session.query(Course).filter(Course.course_id.in_(LEGACY_CATALOG_COURSE_IDS)).update(
            {Course.listed: False}
        )
    for row in rows:
        course = session.get(Course, row["course_id"])
        if course is None:
            session.add(Course(**row))
        elif not missing_only:
            for key, value in row.items():
                setattr(course, key, value)
    session.flush()
    return rows


def seed_demo_student(session: Session) -> None:
    """仅在首次导入时创建演示学员。保留已有密码、停用状态和个人资料。"""
    existing = session.query(Student).filter(Student.student_id == DEMO_STUDENT_ID).one_or_none()
    if existing is None:
        session.add(build_demo_student_row(now=cn_now_naive()))
    elif existing.mobile != DEMO_STUDENT_MOBILE:
        raise ValueError("演示学员编号已被其他账号占用，请改用 --materials-only")


def seed_demo_purchase(session: Session) -> None:
    """首次预置演示课；已退课的记录保留原状。"""
    row = (
        session.query(StudentCoursePurchase)
        .filter(
            StudentCoursePurchase.student_id == DEMO_STUDENT_ID,
            StudentCoursePurchase.course_id == COURSE_ID,
        )
        .one_or_none()
    )
    if row is None:
        session.add(
            StudentCoursePurchase(
                student_id=DEMO_STUDENT_ID,
                course_id=COURSE_ID,
                status=PurchaseStatus.ACTIVE,
                purchased_at=cn_now_naive(),
            )
        )


def seed(*, materials_only: bool = False) -> None:
    init_db()
    with SessionLocal() as session:
        upstream_rows = seed_upstream_courses(session, missing_only=materials_only)
        added = seed_course_materials(session, upstream_rows)
        if materials_only:
            session.commit()
            print(f"已检查 {len(upstream_rows)} 门目录课程，新增 {added} 节样例，已有课时保留。")
            return

        # 仅补缺少的演示数据。已有课件和其他学员的进度可能引用相同视频，不能先删后建。
        if session.get(Course, COURSE_ID) is None:
            session.add(
                Course(
                    course_id=COURSE_ID,
                    title="机器学习入门",
                    subject_level1="人工智能",
                    subject_level2="机器学习",
                    description="分组项目联调用示例课程",
                    cover_url="/covers/ai-ml.jpg",
                    listed=False,
                )
            )
            session.flush()

        chapter = session.get(Chapter, CHAPTER_ID)
        if chapter is None:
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
        elif chapter.course_id != COURSE_ID:
            raise ValueError("演示章节已关联其他课程")

        videos = []
        for sample in build_videos():
            existing = session.get(Video, sample.video_id)
            if existing is None:
                session.add(sample)
                videos.append(sample)
            elif existing.course_id != COURSE_ID or existing.chapter_id != CHAPTER_ID:
                raise ValueError(f"演示课时 {sample.video_id} 已关联其他章节")
            else:
                videos.append(existing)
        session.flush()

        now = now_cn_naive()
        for video in videos:
            progress = session.query(StudentVideoProgress).filter_by(
                student_id=STUDENT_ID, video_id=video.video_id
            ).one_or_none()
            if progress is None:
                session.add(
                    StudentVideoProgress(
                        student_id=STUDENT_ID,
                        video_id=video.video_id,
                        chapter_id=CHAPTER_ID,
                        completed_at=now,
                    )
                )
        print(f"新增目录课程样例 {added} 节")
        seed_demo_student(session)
        seed_demo_purchase(session)
        session.commit()

        print(f"已写入课程 {COURSE_ID} / 章节 {CHAPTER_ID} / 学生 {STUDENT_ID}（listed=False）")
        for video in videos:
            content = video.content_md or ""
            print(
                f"  {video.video_id} {video.title} | 时长 {video.duration_seconds // 60} 分钟"
                f" | 字数 {count_chars(content)} | 含长代码块 {has_long_code_block(content)}"
            )
        total_minutes = sum(v.duration_seconds for v in videos) // 60
        print(f"  三个视频合计 {total_minutes} 分钟（前端 45–120 分钟校验用）")
        print(f"  上游快照课程 {len(upstream_rows)} 门（四页去重后）")
        print(
            f"  演示学员 {DEMO_STUDENT_ID} | 登录手机号 {mask_phone(DEMO_STUDENT_MOBILE)}"
            "（口令在库里是 bcrypt 哈希；手机号对外展示一律脱敏）"
        )
        print(f"  已检查演示购课记录 {DEMO_STUDENT_ID} × {COURSE_ID}，保留已有状态")
        for row in upstream_rows:
            duration = row["duration_seconds"]
            duration_text = (
                f"{int(duration) // 60} 分钟" if duration is not None else "上游未提供时长"
            )
            print(
                f"    {row['course_id']} {row['title']} | {row['subject_level1']} / "
                f"{row['subject_level2']} | {row['lesson_num']} 课时"
                f" | {duration_text}"
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="本地联调种子数据")
    parser.add_argument(
        "--materials-only", action="store_true", help="只补目录与课件，不写账号、购课或进度"
    )
    seed(materials_only=parser.parse_args().materials_only)
