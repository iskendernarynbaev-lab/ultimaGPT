# Один файл для всех сервисов: docker build --build-arg SERVICE=api .
FROM python:3.13-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /bin/
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1
WORKDIR /app
# Сначала только списки зависимостей: пока они не меняются, слой берётся из кеша.
COPY pyproject.toml uv.lock ./
COPY services/api/pyproject.toml services/api/
COPY services/auth/pyproject.toml services/auth/
COPY services/harness/pyproject.toml services/harness/
COPY services/rag/pyproject.toml services/rag/
ARG SERVICE
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-workspace --package "ultima-${SERVICE:?}"

FROM python:3.13-slim
ARG SERVICE
WORKDIR /app
COPY --from=build /app/.venv .venv
COPY services/${SERVICE}/src src
ENV PATH=/app/.venv/bin:$PATH PYTHONPATH=/app/src PYTHONUNBUFFERED=1 \
    APP=ultima_${SERVICE}.main:create_app PORT=8000
USER 10001
HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --start-interval=1s \
    CMD ["python", "-c", "import os, urllib.request as r; r.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/health', timeout=2)"]
# exec: uvicorn должен сам получить сигнал остановки. Таймаут меньше 10 секунд,
# после которых Docker убивает контейнер: незаконченные ответы успеют сохраниться.
CMD ["sh", "-c", "exec uvicorn --factory \"$APP\" --host 0.0.0.0 --port \"$PORT\" --timeout-graceful-shutdown 5"]
