"""按组员一的 E2E 样例结构导入公开课演示讲义。事务由 scripts.seed 管理。"""

from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy.orm import Session

from shared.infrastructure.db.models import Chapter, Video

ROOT = Path(__file__).parent
TRANSFORMER = ROOT / "e2e" / "fixtures" / "mbz_sample_videos.json"
MATERIALS = ROOT / "data" / "course_materials"


def seed_course_materials(session: Session, rows: list[dict[str, object]]) -> int:
    """只新增缺失的课时。遇到 ID 归属冲突即中止，保护已有课件。"""
    catalog = {row["course_id"]: row["title"] for row in rows}
    covered: set[str] = set()
    seen: set[str] = set()
    added = 0
    for path in [TRANSFORMER, *sorted(MATERIALS.glob("*/*.json"))]:
        data = json.loads(path.read_text(encoding="utf-8"))
        course = data["course"]
        cid, chapter_id = course["courseId"], course["chapterId"]
        if cid not in catalog or course["courseTitle"] != catalog[cid]:
            raise ValueError(f"{path} 与目录快照不符")
        covered.add(cid)
        if not data["videos"] or chapter_id in seen:
            raise ValueError(f"{path} 空章节或章节 ID 重复")
        seen.add(chapter_id)
        chapter = session.get(Chapter, chapter_id)
        if chapter is None:
            title = "Transformer 热身赛" if path == TRANSFORMER else data["videos"][0]["title"]
            session.add(Chapter(chapter_id=chapter_id, course_id=cid, title=title, sort_order=1))
            session.flush()
        elif chapter.course_id != cid:
            raise ValueError(f"{path} 章节已属于其他课程")

        for order, item in enumerate(data["videos"], 1):
            vid = item["videoId"]
            if (
                vid in seen
                or item["durationSeconds"] <= 0
                or not all(
                    item[key].strip() for key in ("videoId", "title", "courseDocument", "summary")
                )
            ):
                raise ValueError(f"{path} 课时 {vid} 重复或缺少有效出题素材")
            seen.add(vid)
            existing = session.get(Video, vid)
            if existing is not None:
                if existing.course_id != cid or existing.chapter_id != chapter_id:
                    raise ValueError(f"{path} 课时 {vid} 已属于其他课程或章节")
                continue
            session.add(
                Video(
                    video_id=vid,
                    chapter_id=chapter_id,
                    course_id=cid,
                    title=item["title"],
                    duration_seconds=item["durationSeconds"],
                    sort_order=order,
                    content_md=item["courseDocument"],
                    summary=item["summary"],
                )
            )
            added += 1
    if missing := catalog.keys() - covered:
        raise ValueError(f"以下课程缺少样例文件：{sorted(missing)}")
    session.flush()
    return added
