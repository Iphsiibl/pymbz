from __future__ import annotations

from dataclasses import dataclass

from shared.common.exception import AuthStudentMismatchError

MODULES = {
    # unmatched（销售咨询未命中问题）挂在 api 层的组合根上，见 api/routes/admin.py；
    # 权限位与 conversations 同源，所以有会话抽检权的角色才给这个菜单。
    "admin": ("courses", "questions", "leads", "conversations", "unmatched"),
    "teacher": ("courses", "questions"),
    "sales": ("leads", "conversations", "unmatched"),
}


@dataclass(frozen=True)
class Operator:
    admin_id: str
    username: str
    role: str

    def require(self, area: str, source: str | None = None) -> None:
        if area not in MODULES.get(self.role, ()) or (
            self.role == "sales" and source and source != "sales"
        ):
            raise AuthStudentMismatchError("当前管理账号没有此操作权限")

    def profile(self) -> dict[str, object]:
        return {"username": self.username, "role": self.role, "modules": MODULES[self.role]}
