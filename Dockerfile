# KnowledgeMate 后端镜像
# 同时用于 API、Celery Worker、Celery Beat 与 Outbox Dispatcher

FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=UTC

WORKDIR /app

# psycopg / 编译依赖 + 健康检查用 curl
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential \
        libpq-dev \
        curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .

RUN pip install --upgrade pip \
    && pip install -r requirements.txt

COPY . .

# 上传文件与日志目录
RUN mkdir -p storage/uploads data

EXPOSE 8000

# 默认启动 API；worker / beat / dispatcher 在 compose 中覆盖 command
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
