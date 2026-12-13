from __future__ import annotations

from dataclasses import dataclass

from shared.common.exception import AuthStudentMismatchError

MODULES = {
    "admin": ("courses", "questions", "leads", "conversations"),
    "teacher": ("courses", "questions"),
    "sales": ("leads", "conversations"),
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
