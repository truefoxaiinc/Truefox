FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    UV_COMPILE_BYTECODE=1 \
    PATH="/app/.venv/bin:$PATH"
WORKDIR /app

RUN groupadd --system truefox && useradd --system --gid truefox --home-dir /app truefox
COPY pyproject.toml uv.lock alembic.ini ./
COPY app ./app
COPY migrations ./migrations
RUN pip install "uv==0.11.29" && uv sync --frozen --no-dev --no-editable

USER truefox
EXPOSE 8000
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
