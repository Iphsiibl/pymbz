#!/bin/sh
# 容器入口：拼装 DATABASE_URL（密码做 URL 编码）后 exec 真正的启动命令。
#
# 为什么需要它：docker-compose 里如果直接写
#   DATABASE_URL=mysql+pymysql://mbz:${MYSQL_PASSWORD}@mysql:3306/mbz
# 密码含 `@`、`:`、`/`、`#`、`%` 等字符时 URL 会解析错位
# （例：密码 pyjiaoliu@123 会被解析成 host="123@mysql"），导致连不上库。
# 这里用 MYSQL_USER/MYSQL_PASSWORD/MYSQL_HOST/MYSQL_PORT/MYSQL_DATABASE 现场拼装。
#
# 拼装逻辑与应用侧共用同一份实现（shared/infrastructure/db/url.py），
# 保证 alembic 迁移、应用连接、docker compose exec 里的脚本连的是同一个库。
set -e

if [ -z "${DATABASE_URL}" ]; then
  if [ -z "${MYSQL_PASSWORD}" ]; then
    echo "ERROR: 缺少 MYSQL_PASSWORD，无法拼装 DATABASE_URL" >&2
    exit 1
  fi

  PY_BIN="$(command -v python3 || command -v python || true)"
  if [ -z "${PY_BIN}" ]; then
    echo "ERROR: 容器内找不到 python，无法拼装 DATABASE_URL" >&2
    exit 1
  fi

  # 直接按文件路径加载 url.py（不触发 shared 包的 __init__，避免连带导入 sqlalchemy）
  APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
  DB_URL_MODULE="${APP_DIR}/shared/infrastructure/db/url.py"

  DATABASE_URL="$("${PY_BIN}" -c "
import importlib.util, sys
spec = importlib.util.spec_from_file_location('mbz_db_url', sys.argv[1])
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
print(mod.database_url_from_env() or '')
" "${DB_URL_MODULE}")"
  export DATABASE_URL
fi

exec "$@"
