"""交互式创建独立管理账号或停用账号，不接受命令行明文密码。"""

from __future__ import annotations

import argparse
import getpass
import re
import uuid

from dotenv import load_dotenv
from sqlalchemy import select

from contexts.admin_console.domain.access import MODULES


def main() -> None:
    load_dotenv()
    from shared.infrastructure.auth.passwords import hash_password
    from shared.infrastructure.db import SessionLocal
    from shared.infrastructure.db.models import AdminUser

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("username")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--role", choices=list(MODULES))
    group.add_argument("--disable", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_.-]{2,63}", args.username):
        parser.error("用户名以字母开头，长度 3 到 64，只允许字母、数字、点、下划线和短横线")
    with SessionLocal.begin() as db:
        row = db.scalar(select(AdminUser).where(AdminUser.username == args.username))
        if args.disable:
            if row is None:
                parser.error("账号不存在")
            row.enabled = False
        else:
            if row:
                parser.error("账号已存在，不能覆盖")
            password = getpass.getpass("密码（至少 12 位）：")
            if len(password) < 12 or len(password.encode()) > 72 or password.isspace():
                parser.error("密码至少 12 个字符，最多 72 字节")
            if getpass.getpass("确认密码：") != password:
                parser.error("两次密码不一致")
            db.add(
                AdminUser(
                    admin_id=uuid.uuid4().hex,
                    username=args.username,
                    role=args.role,
                    password_hash=hash_password(password),
                )
            )
    print("管理账号已停用" if args.disable else "管理账号已创建")


if __name__ == "__main__":
    main()
