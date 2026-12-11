# 后端镜像（码帮智 · 教育智能体平台）
# 构建：docker build -t mbz-backend .
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=Asia/Shanghai

WORKDIR /app

# pip 源：直连 pypi.org 在本网络下极慢/间歇失败（表现为
# "ERROR: Could not find a version that satisfies the requirement pydantic"，
# 因为索引页拉取被掐断）。默认走国内镜像（索引与 wheel 同源，实测 ~1.7MB/s）+ 官方源兜底，
# 可通过 build arg 覆盖：
#   docker compose build --build-arg PIP_INDEX_URL=https://pypi.org/simple
ARG PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple
ARG PIP_EXTRA_INDEX_URL=https://mirrors.aliyun.com/pypi/simple
ENV PIP_INDEX_URL=${PIP_INDEX_URL} \
    PIP_EXTRA_INDEX_URL=${PIP_EXTRA_INDEX_URL} \
    PIP_DEFAULT_TIMEOUT=30 \
    PIP_RETRIES=5

# 依赖层（requirements 不变时利用缓存）
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 源码与迁移
COPY alembic.ini ./
COPY alembic ./alembic
COPY api ./api
COPY shared ./shared
COPY contexts ./contexts
COPY scripts ./scripts
RUN chmod +x scripts/docker-entrypoint.sh

EXPOSE 8000

# 入口负责拼装 URL 编码后的 DATABASE_URL（密码含 @ 等特殊字符时必需）
ENTRYPOINT ["/app/scripts/docker-entrypoint.sh"]

# 启动：先迁移后服务（MySQL 就绪由 compose 的 healthcheck + depends_on 保证）
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn api.main:app --host 0.0.0.0 --port 8000 --workers 1"]
