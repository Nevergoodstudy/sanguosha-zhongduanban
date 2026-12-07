# syntax=docker/dockerfile:1
# ============================================================
# 三国杀终端版 — Docker 部署
# ============================================================
# 多阶段构建: builder(安装依赖) → runtime(精简运行)
# ============================================================

# ---------- Stage 1: Builder ----------
FROM python:3.12-slim AS builder

WORKDIR /build

COPY . .
RUN python -m pip wheel --no-cache-dir --wheel-dir /wheels .

# ---------- Stage 2: Runtime ----------
FROM python:3.12-slim AS runtime

LABEL maintainer="Sanguosha Team"
LABEL description="三国杀终端版 — WebSocket 游戏服务器"

# 安全：非 root 用户运行
RUN groupadd -r sanguosha && useradd -r -g sanguosha -d /app sanguosha

WORKDIR /app

# 运行从 pyproject.toml 构建的 wheel
RUN --mount=type=bind,from=builder,source=/wheels,target=/wheels \
    python -m pip install --no-cache-dir --no-index --find-links /wheels sanguosha && \
    python -m pip check

# 确保数据目录存在且有权限
RUN mkdir -p /app/logs /app/saves && \
    chown -R sanguosha:sanguosha /app

USER sanguosha

# WebSocket 服务端口
EXPOSE 8765

# 健康检查使用与服务端相同的监听端口配置
HEALTHCHECK --interval=30s --start-period=5s --timeout=5s --retries=3 \
    CMD ["python", "-c", "import socket; from game.config import get_config; socket.create_connection(('127.0.0.1', get_config().websocket_port), timeout=3).close()"]

# 默认启动 WebSocket 服务器
CMD ["sanguosha", "--server", "0.0.0.0", "--lan-preview"]
