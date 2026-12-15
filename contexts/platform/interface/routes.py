"""平台门户 REST 路由。

挂载点：`api/routes/catalog.py` 把 `catalog_router` 挂到 `/api/v1/catalog` 下，
`api/routes/auth.py` 把 `auth_router` 挂到 `/api/v1/auth` 下，
`api/routes/me.py` 把 `me_router` 挂到 `/api/v1/me` 下（组长聚合）。

完整路径：
- `GET  /api/v1/catalog/courses`   课程列表（分类 + 关键词 + 分页）
- `GET  /api/v1/catalog/categories` 分类导航
- `GET  /api/v1/catalog/courses/{course_id}/knowledge-points` 某门课的知识点（= 课时）列表
- `POST /api/v1/auth/login`         学员登录（手机号 + 口令，签发 JWT）
- `POST /api/v1/auth/register`      学员自助注册（手机号 + 口令，决策 D-21，注册即登录）
- `GET  /api/v1/auth/demo-accounts` 演示账号清单（登录页一键填充）
- `GET  /api/v1/me/courses`         我的课程（该学员**已购**的课程，决策 D-20）
- `GET  /api/v1/me/courses/{course_id}/purchase` 某门课的购课状态
- `POST /api/v1/me/courses/{course_id}/purchase` 购课（自助，点一下就算买）
- `DELETE /api/v1/me/courses/{course_id}/purchase` 退课（软删除）
- `GET  /api/v1/me/courses/{course_id}/videos` 某门课的视频目录 + 我的观看进度（仅已购）
- `POST /api/v1/me/videos/{video_id}/progress` 上报观看进度（写 `student_video_progress`）
- `GET  /api/v1/me/videos/{video_id}/note`     读取一节小节的笔记（决策 D-24，登录即可）
- `PUT  /api/v1/me/videos/{video_id}/note`     保存一节小节的笔记（决策 D-24，每小节一条）
- `GET  /api/v1/me/notes`                      我的全部笔记（决策 D-24，登录即可，不查购课/VIP）
- `GET  /api/v1/me/profile`         个人中心（账号信息 + 本地学习事实）
- `GET  /api/v1/me/practice-records` 练习 / 考试记录（只列已提交的）

决策 D-19：`/me/*` 是**受保护接口**，学员 id 一律从令牌里取
（`shared.infrastructure.auth.require_student`）；请求里再带 studentId
且与令牌不一致 → 403。

路由层不写 try/except，异常统一由 api/handlers.py 转成 {code, message, data}。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query

from contexts.platform.application.service import (
    CancelPurchaseUseCase,
    CourseQuery,
    GetCourseUseCase,
    GetHomeCatalogUseCase,
    GetLessonNoteUseCase,
    GetMyProfileUseCase,
    GetPurchaseStatusUseCase,
    ListCategoriesUseCase,
    ListCoursesUseCase,
    ListCourseVideosUseCase,
    ListDemoAccountsUseCase,
    ListKnowledgePointsUseCase,
    ListMyCoursesUseCase,
    ListMyNotesUseCase,
    ListPracticeRecordsUseCase,
    LoginCommand,
    PurchaseCourseUseCase,
    RegisterCommand,
    SaveLessonNoteUseCase,
    SaveVideoProgressUseCase,
    StudentLoginUseCase,
    StudentRegisterUseCase,
)
from contexts.platform.interface.dependencies import (
    get_cancel_purchase_use_case,
    get_course_use_case,
    get_demo_accounts_use_case,
    get_get_lesson_note_use_case,
    get_get_my_profile_use_case,
    get_home_catalog_use_case,
    get_list_categories_use_case,
    get_list_course_videos_use_case,
    get_list_courses_use_case,
    get_list_knowledge_points_use_case,
    get_list_my_courses_use_case,
    get_list_my_notes_use_case,
    get_list_practice_records_use_case,
    get_login_use_case,
    get_purchase_course_use_case,
    get_purchase_status_use_case,
    get_register_use_case,
    get_save_lesson_note_use_case,
    get_save_video_progress_use_case,
)
from contexts.platform.interface.schemas import (
    LessonNoteRequest,
    LoginRequest,
    RegisterRequest,
    VideoProgressRequest,
)
from shared.common.exception.codes import ErrorCode
from shared.common.exception.exceptions import NotFoundError
from shared.infrastructure.auth.dependencies import require_student
from shared.infrastructure.auth.tokens import AuthClaims
from shared.infrastructure.web.response import ok

catalog_router = APIRouter()
auth_router = APIRouter()
me_router = APIRouter()


@catalog_router.get("/home")
def home_catalog(
    use_case: GetHomeCatalogUseCase = Depends(get_home_catalog_use_case),
) -> dict[str, Any]:
    """首页聚合：全部已上架课程 + 一级分类，一次请求完成首屏渲染。"""
    return ok(use_case.execute().to_api())


@catalog_router.get("/courses")
def list_courses(
    level1: str | None = Query(default=None, max_length=100, description="一级分类"),
    level2: str | None = Query(default=None, max_length=100, description="二级分类"),
    keyword: str | None = Query(default=None, max_length=100, description="标题/简介关键词"),
    page: int = Query(default=1, ge=1, le=1000, description="页码，从 1 开始"),
    page_size: int = Query(default=9, ge=1, le=24, alias="pageSize", description="每页条数"),
    include_unlisted: bool = Query(
        default=False,
        alias="includeUnlisted",
        description="是否把不在主页展示的课程也算进来（练习 / 考试页要用）",
    ),
    use_case: ListCoursesUseCase = Depends(get_list_courses_use_case),
) -> dict[str, Any]:
    """课程列表：分类 + 关键词 + 分页。只读本地 course / chapter / video。"""
    outcome = use_case.execute(
        CourseQuery(
            level1=level1,
            level2=level2,
            keyword=keyword,
            page=page,
            page_size=page_size,
            include_unlisted=include_unlisted,
        )
    )
    return ok(outcome.to_api())


@catalog_router.get("/courses/{course_id}")
def get_course(
    course_id: str,
    use_case: GetCourseUseCase = Depends(get_course_use_case),
) -> dict[str, Any]:
    """按课程 id 直查课程卡片；不存在返回 404 + 70006。"""
    course = use_case.execute(course_id=course_id)
    if course is None:
        raise NotFoundError("课程不存在", code=ErrorCode.COURSE_NOT_FOUND)
    return ok(course.to_api())


@catalog_router.get("/courses/{course_id}/knowledge-points")
def list_knowledge_points(
    course_id: str,
    use_case: ListKnowledgePointsUseCase = Depends(get_list_knowledge_points_use_case),
) -> dict[str, Any]:
    """某门课的知识点（= 该课课时 / 视频）列表。

    只给标题 / 时长 / 摘要 / 有没有讲解内容，**不返回课件正文**（决策 D-18 同源）。
    """
    return ok(use_case.execute(course_id=course_id).to_api())


@catalog_router.get("/categories")
def list_categories(
    use_case: ListCategoriesUseCase = Depends(get_list_categories_use_case),
) -> dict[str, Any]:
    """分类导航：一级分类 + 各自的二级分类。"""
    categories = [node.to_api() for node in use_case.execute()]
    return ok({"categories": categories})


@auth_router.post("/login")
def login(
    payload: LoginRequest,
    use_case: StudentLoginUseCase = Depends(get_login_use_case),
) -> dict[str, Any]:
    """学员登录：手机号 + 口令。

    口令错误或账号不存在 → 401 + `70001 AUTH_INVALID_CREDENTIALS`（文案一致，
    不泄露账号是否存在）；账号停用 → 403 + `70005`；成功 → 签发 JWT。
    """
    outcome = use_case.execute(LoginCommand(mobile=payload.mobile, password=payload.password))
    return ok(outcome.to_api())


@auth_router.post("/register", status_code=200)
def register(
    payload: RegisterRequest,
    use_case: StudentRegisterUseCase = Depends(get_register_use_case),
) -> dict[str, Any]:
    """学员自助注册（决策 D-21）：手机号 + 口令创建 `student` 表账号。

    - 注册成功**直接签发 JWT**（注册即登录，响应结构与登录一致）；
    - 手机号已注册 → `409` + `70008 AUTH_MOBILE_REGISTERED`（明确告知，
      不产生第二条记录）；
    - 口令哈希 bcrypt，库里不存明文、日志不落明文；「确认密码」由前端本地校验。
    """
    outcome = use_case.execute(RegisterCommand(mobile=payload.mobile, password=payload.password))
    return ok(outcome.to_api())


@auth_router.get("/demo-accounts")
def demo_accounts(
    use_case: ListDemoAccountsUseCase = Depends(get_demo_accounts_use_case),
) -> dict[str, Any]:
    """演示账号清单（含明文口令，登录页一键填充用；仅演示环境）。

    **正式上线前必须下线该接口或加开关**（决策 D-19 的遗留风险）。
    """
    accounts = [account.to_api() for account in use_case.execute()]
    return ok({"accounts": accounts})


@me_router.get("/practice-records")
def practice_records(
    claims: AuthClaims = Depends(require_student),
    student_id: str | None = Query(
        default=None,
        max_length=64,
        alias="studentId",
        description="学员 id（带令牌时必须与令牌一致，否则 403）",
    ),
    session_type: str | None = Query(
        default=None,
        max_length=32,
        alias="sessionType",
        description="practice / chapter_exam；缺省返回全部",
    ),
    use_case: ListPracticeRecordsUseCase = Depends(get_list_practice_records_use_case),
) -> dict[str, Any]:
    """练习 / 考试记录：只列**已提交**的会话，按提交时间倒序（契约 §2.10）。

    决策 D-19：学员 id 统一从令牌取；请求里再带 `studentId` 且与令牌不一致 → 403。
    """
    records = use_case.execute(student_id=claims.student_id, session_type=session_type)
    return ok({"sessions": [record.to_api() for record in records]})


@me_router.get("/courses")
def my_courses(
    claims: AuthClaims = Depends(require_student),
    keyword: str | None = Query(default=None, max_length=100, description="课程名关键词"),
    page: int = Query(default=1, ge=1, le=1000, description="页码，从 1 开始"),
    page_size: int = Query(default=8, ge=1, le=24, alias="pageSize", description="每页条数"),
    use_case: ListMyCoursesUseCase = Depends(get_list_my_courses_use_case),
) -> dict[str, Any]:
    """我的课程：当前登录学员**已购**的课程（决策 D-20，退课即消失）。

    未带令牌 → 401（`70002`）；令牌无效 → 401（`70003`）。
    """
    outcome = use_case.execute(
        student_id=claims.student_id,
        keyword=keyword,
        page=page,
        page_size=page_size,
    )
    return ok(outcome.to_api())


@me_router.get("/courses/{course_id}/purchase")
def purchase_status(
    course_id: str,
    claims: AuthClaims = Depends(require_student),
    use_case: GetPurchaseStatusUseCase = Depends(get_purchase_status_use_case),
) -> dict[str, Any]:
    """某门课的购课状态（课程详情页「购课」按钮的初始状态）。

    从未购过返回 `purchased: false`（200，**不抛 404**，方便页面直接用）；
    退过课的也返回 `purchased: false`，附带 `cancelledAt`。
    """
    outcome = use_case.execute(student_id=claims.student_id, course_id=course_id)
    if outcome is not None:
        return ok(outcome.to_api())
    return ok(
        {
            "courseId": (course_id or "").strip(),
            "status": None,
            "purchased": False,
            "purchasedAt": None,
            "cancelledAt": None,
        }
    )


@me_router.post("/courses/{course_id}/purchase")
def purchase_course(
    course_id: str,
    claims: AuthClaims = Depends(require_student),
    use_case: PurchaseCourseUseCase = Depends(get_purchase_course_use_case),
) -> dict[str, Any]:
    """购课（决策 D-20：联调阶段自助购课，点一下就算买，无支付 / 订单流程）。

    **幂等**：重复购课原样返回现有记录；退过课的把原记录翻回有效。
    课程不存在 → 404 + `70006 COURSE_NOT_FOUND`。
    """
    outcome = use_case.execute(student_id=claims.student_id, course_id=course_id)
    return ok(outcome.to_api())


@me_router.delete("/courses/{course_id}/purchase")
def cancel_purchase(
    course_id: str,
    claims: AuthClaims = Depends(require_student),
    use_case: CancelPurchaseUseCase = Depends(get_cancel_purchase_use_case),
) -> dict[str, Any]:
    """退课（决策 D-20：软删除——记录保留、标记失效）。

    只动购课表，**不动**学习进度与练习 / 考试记录；
    退课后再购课，课程会重新出现在练习 / 考试 / 「我的课程」。
    没有有效购课记录 → 404 + `70007 PURCHASE_NOT_FOUND`。
    """
    outcome = use_case.execute(student_id=claims.student_id, course_id=course_id)
    return ok(outcome.to_api())


@me_router.get("/profile")
def my_profile(
    claims: AuthClaims = Depends(require_student),
    use_case: GetMyProfileUseCase = Depends(get_get_my_profile_use_case),
) -> dict[str, Any]:
    """个人中心：账号信息 + 本地学习事实。

    手机号一律脱敏；班级 / 学校学号 / VIP 等没填就是 null（前端显示「未填写」），
    **不编造**。
    """
    return ok(use_case.execute(claims.student_id).to_api())


@me_router.get("/courses/{course_id}/videos")
def course_videos(
    course_id: str,
    claims: AuthClaims = Depends(require_student),
    use_case: ListCourseVideosUseCase = Depends(get_list_course_videos_use_case),
) -> dict[str, Any]:
    """某门课的视频目录 + 我的观看进度（**仅已购学员**，2026-12-14 组长批准）。

    章节标题直接来自课程目录（与课程详情 / 学习中心一致）；
    未购课 / 退课 → 404 + `70007 PURCHASE_NOT_FOUND`，课程不存在同码。
    播放页据此渲染假视频（标题与课程相符）并恢复续播位置。
    """
    outcome = use_case.execute(student_id=claims.student_id, course_id=course_id)
    return ok(outcome.to_api())


@me_router.post("/videos/{video_id}/progress")
def save_video_progress(
    video_id: str,
    payload: VideoProgressRequest,
    claims: AuthClaims = Depends(require_student),
    use_case: SaveVideoProgressUseCase = Depends(get_save_video_progress_use_case),
) -> dict[str, Any]:
    """上报一次观看进度（**写 `student_video_progress`**，三方联动）。

    - position 视同看完（四舍五入后 ≥80%，D-23；或 `completed=true`）→ 落 `completed_at`，
      学情分析「已完成视频」与章节考试「可选视频」随之更新；
    - 视频不存在 → 404 + `70009 VIDEO_NOT_FOUND`；
    - 未购课 → 404 + `70007 PURCHASE_NOT_FOUND`。
    """
    outcome = use_case.execute(
        student_id=claims.student_id,
        video_id=video_id,
        position_seconds=payload.position_seconds,
        watched_delta_seconds=payload.watched_delta_seconds,
        completed=payload.completed,
    )
    return ok(outcome.to_api())


@me_router.get("/videos/{video_id}/note")
def get_lesson_note(
    video_id: str,
    claims: AuthClaims = Depends(require_student),
    use_case: GetLessonNoteUseCase = Depends(get_get_lesson_note_use_case),
) -> dict[str, Any]:
    """读取一节小节的笔记（决策 D-24：登录即可，**不查购课 / VIP**）。

    没写过返回空笔记（`contentMd: null`，200 不抛 404），前端直接渲染空编辑器。
    """
    note = use_case.execute(student_id=claims.student_id, video_id=video_id)
    return ok(note.to_api())


@me_router.put("/videos/{video_id}/note")
def save_lesson_note(
    video_id: str,
    payload: LessonNoteRequest,
    claims: AuthClaims = Depends(require_student),
    use_case: SaveLessonNoteUseCase = Depends(get_save_lesson_note_use_case),
) -> dict[str, Any]:
    """保存（upsert）一节小节的笔记，**每一小节一条**（决策 D-24）。

    `contentMd` 存 Markdown（前端富文本编辑器双向转换），空串表示清空；
    视频不存在 → 404 + `70009 VIDEO_NOT_FOUND`。
    登录即可写——学习页本身已购才能进，这里不再重复校验。
    """
    note = use_case.execute(
        student_id=claims.student_id,
        video_id=video_id,
        content_md=payload.content_md,
    )
    return ok(note.to_api())


@me_router.get("/notes")
def my_notes(
    claims: AuthClaims = Depends(require_student),
    use_case: ListMyNotesUseCase = Depends(get_list_my_notes_use_case),
) -> dict[str, Any]:
    """我的全部笔记（个人中心「我的笔记」，决策 D-24）。

    **登录即可**——不查购课 / VIP：VIP 到期或退课后课程不能看，
    但历史笔记仍可在此查看与导出。按更新时间倒序，只含有内容的笔记。
    """
    items = use_case.execute(student_id=claims.student_id)
    return ok({"items": [item.to_api() for item in items], "total": len(items)})


__all__ = ["auth_router", "catalog_router", "me_router"]
