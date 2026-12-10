"""营销领域的业务异常。

错误码只用 shared/common/exception/codes.py 里的 ErrorCode，不自造数字；
interface 层不写 try/except，统一由 api/handlers.py 转成 {code, message, data}。
"""

from __future__ import annotations

from shared.common.exception.codes import ErrorCode
from shared.common.exception.exceptions import AppError


class SalesLeadInvalidError(AppError):
    """留资信息不合法：phone 与 wechat 至少填一个（契约 §2.3、FR-005 :375）。"""

    code = ErrorCode.SALES_LEAD_INVALID
    http_status = 422
    message = "请至少留下手机号或微信号，方便老师联系你"


class SalesCourseNotFoundError(AppError):
    """课程不存在（契约 §3 的 50001，预留给后续按课程 id 查询的场景）。"""

    code = ErrorCode.SALES_COURSE_NOT_FOUND
    http_status = 404
    message = "课程不存在"
