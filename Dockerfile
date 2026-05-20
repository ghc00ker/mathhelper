# syntax=docker/dockerfile:1.6
# ===========================================================================
#  AI MathHelper — 生产镜像
#  · 两阶段构建: builder 安装依赖 + 下载前端 vendor, runtime 只带运行所需
#  · 体积优化: 使用 python:3.12-slim, 删除 wheel cache 与 apt 缓存
#  · setup_vendor.py 在 build 时执行一次; 也兼容 build 时无外网的情况
#    (此时容器启动时再跑一次, 见 entrypoint)
# ===========================================================================

############### Stage 1: builder ###############
FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# 构建期需要 build-essential 编译 numpy/scipy 二进制包 (slim 没有)
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential gcc \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --prefix=/install -r /app/backend/requirements.txt

# 复制前端与下载脚本, build 期间先尝试下载 vendor (无网时不致命, runtime 会再试)
COPY frontend/ /app/frontend/
COPY backend/setup_vendor.py /app/backend/setup_vendor.py
RUN python /app/backend/setup_vendor.py || \
    echo "[builder] setup_vendor 在 build 期间失败, runtime 会重试"

############### Stage 2: runtime ###############
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_ENV=production \
    HOST=0.0.0.0 \
    PORT=8000

# 运行期仅需 libgomp (scipy/numpy 用)
RUN apt-get update && apt-get install -y --no-install-recommends \
        libgomp1 ca-certificates curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY --from=builder /install /usr/local
COPY --from=builder /app/frontend /app/frontend
COPY backend/ /app/backend

# data/ 卷挂载, uploads/ 也是
RUN mkdir -p /app/backend/data /app/backend/uploads

EXPOSE 8000

# 健康检查 (容器编排可用)
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -fsS http://127.0.0.1:${PORT}/api/health || exit 1

WORKDIR /app/backend

# 启动: 先兜底跑一次 setup_vendor (若 build 期失败), 再起 uvicorn
# 生产建议 workers >=2; SSE 是长连接, workers 不要开太多 (按 CPU 调)
CMD ["sh", "-c", "python setup_vendor.py || true; exec python -m uvicorn app.main:app --host ${HOST:-0.0.0.0} --port ${PORT:-8000} --workers ${UVICORN_WORKERS:-2} --proxy-headers --forwarded-allow-ips='*'"]
