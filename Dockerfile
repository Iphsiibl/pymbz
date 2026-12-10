# 后端镜像（码帮智 · 教育智能体平台）
# 构建：docker build -t mbz-backend .
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=Asia/Shanghai

WORKDIR /app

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

EXPOSE 8000

# 启动：先迁移后服务（MySQL 就绪由 compose 的 healthcheck + depends_on 保证）
CMD ["sh", "-c", "alembic upgrade head && uvicorn api.main:app --host 0.0.0.0 --port 8000 --workers 1"]
