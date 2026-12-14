"""自主练习 / 章节考试路由聚合（组员 1 负责的领域）。

Day 6 已由组长取消注释完成聚合；领域 router 定义在
`contexts/self_practice/interface/routes.py`，这里只做装配。

契约见 docs/契约/API契约.md 的练习部分（注意决策 D-03：路径用 generate / grade，
不是规划文档里的 start / submit）。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from contexts.platform.domain.membership import study_source
from contexts.platform.domain.ports import CoursePurchasePort
from contexts.platform.interface.dependencies import get_purchases
from contexts.self_practice.interface.routes import router as practice_router
from shared.common.exception import ErrorCode, NotFoundError, ValidationError
from shared.infrastructure.auth.dependencies import require_student
from shared.infrastructure.auth.tokens import AuthClaims
from shared.infrastructure.db import get_session
from shared.infrastructure.db.models import Video


async def require_generation_access(
    request: Request,
    user: AuthClaims = Depends(require_student),
    db: Session = Depends(get_session),
    purchases: CoursePurchasePort = Depends(get_purchases),
) -> None:
    """只在新建试卷前检查权益，不拦截交卷、判分和历史回顾。"""
    action = request.url.path.rstrip("/").rsplit("/", 1)[-1]
    if request.method != "POST" or action not in {"generate", "chapter-exam"}:
        return
    body = await request.json()
    videos = body.get("videos") if isinstance(body, dict) else None
    if not isinstance(videos, list) or not videos:
        raise ValidationError("请选择本课程的有效课时")
    ids = set()
    for video in videos:
        key = video.get("videoId") if isinstance(video, dict) else None
        if not isinstance(key, str) or not key.strip():
            raise ValidationError("无效的课时编号")
        ids.add(key)
    # courseId 在冻结接口中可选，必须从课时反查并核对，不能只信客户端。
    rows = db.execute(
        select(Video.video_id, Video.course_id, Video.chapter_id).where(Video.video_id.in_(ids))
    ).all()
    if len(rows) != len(ids) or len({row.course_id for row in rows}) != 1:
        raise ValidationError("请选择同一门课程的有效课时")
    course_id = rows[0].course_id
    if body.get("courseId") not in (None, course_id):
        raise ValidationError("所选课时与课程不匹配")
    if body.get("chapterId") and any(row.chapter_id != body["chapterId"] for row in rows):
        raise ValidationError("所选课时与章节不匹配")
    if not study_source(purchases, user.student_id, course_id):
        raise NotFoundError(
            "课程权限已失效，请续订 VIP 或单独购买", code=ErrorCode.PURCHASE_NOT_FOUND
        )


router = APIRouter(dependencies=[Depends(require_generation_access)])
router.include_router(practice_router)
