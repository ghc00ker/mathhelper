# syntax=docker/dockerfile:1.6
# ===========================================================================
#  AI MathHelper — 生产镜像
#  · 两阶段构建: builder 安装依赖 + 下载前端 vendor, runtime 只带运行所需
#  · 体积优化: 使用 python:3.12-slim, 删除 wheel cache 与 apt 缓存
#  · setup_vendor.py 在 build 时执行一次; 也兼容 build 时无外网的情况
#    (此时容器启动时再跑一次, 见 entrypoint)
#
#  国内构建加速 (推荐!):
#    docker build \
#      --build-arg APT_MIRROR=https://mirrors.huaweicloud.com \
#      --build-arg PIP_INDEX_URL=https://mirrors.huaweicloud.com/repository/pypi/simple/ \
#      -t ai-mathhelper .
#  或者直接走 docker-compose, 已经在 docker-compose.yml 里配好了 build-args.
# ===========================================================================

############### Stage 1: builder ###############
FROM python:3.12-slim AS builder

# 默认空 = 走 Debian/PyPI 官方源; 国内构建建议传镜像源
ARG APT_MIRROR=""
ARG PIP_INDEX_URL=""

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# 如传入 APT_MIRROR, 把 Debian 仓库源替换为镜像 (新 deb822 + 旧 sources.list 都覆盖)
RUN set -eux; \
    if [ -n "$APT_MIRROR" ]; then \
      for f in /etc/apt/sources.list /etc/apt/sources.list.d/debian.sources; do \
        if [ -f "$f" ]; then \
          sed -i \
            -e "s|http://deb.debian.org|$APT_MIRROR|g" \
            -e "s|https://deb.debian.org|$APT_MIRROR|g" \
            -e "s|http://security.debian.org|$APT_MIRROR|g" \
            -e "s|https://security.debian.org|$APT_MIRROR|g" \
            "$f"; \
        fi; \
      done; \
    fi

# 构建期需要 build-essential 编译 numpy/scipy 二进制包 (slim 没有)
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential gcc \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY backend/requirements.txt /app/backend/requirements.txt
# 如传入 PIP_INDEX_URL, 用国内 pypi 镜像加速
RUN if [ -n "$PIP_INDEX_URL" ]; then \
      PIP_HOST=$(echo "$PIP_INDEX_URL" | sed -e 's|^https\?://||' -e 's|/.*$||'); \
      pip install --prefix=/install \
          --index-url "$PIP_INDEX_URL" \
          --trusted-host "$PIP_HOST" \
          -r /app/backend/requirements.txt; \
    else \
      pip install --prefix=/install -r /app/backend/requirements.txt; \
    fi

# 复制前端与下载脚本, build 期间先尝试下载 vendor (无网时不致命, runtime 会再试)
COPY frontend/ /app/frontend/
COPY backend/setup_vendor.py /app/backend/setup_vendor.py
RUN python /app/backend/setup_vendor.py || \
    echo "[builder] setup_vendor 在 build 期间失败, runtime 会重试"

############### Stage 2: runtime ###############
FROM python:3.12-slim AS runtime

ARG APT_MIRROR=""

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_ENV=production \
    HOST=0.0.0.0 \
    PORT=8000

RUN set -eux; \
    if [ -n "$APT_MIRROR" ]; then \
      for f in /etc/apt/sources.list /etc/apt/sources.list.d/debian.sources; do \
        if [ -f "$f" ]; then \
          sed -i \
            -e "s|http://deb.debian.org|$APT_MIRROR|g" \
            -e "s|https://deb.debian.org|$APT_MIRROR|g" \
            -e "s|http://security.debian.org|$APT_MIRROR|g" \
            -e "s|https://security.debian.org|$APT_MIRROR|g" \
            "$f"; \
        fi; \
      done; \
    fi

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
