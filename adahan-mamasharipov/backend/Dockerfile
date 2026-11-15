FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=0 \
    PATH="/app/.venv/bin:$PATH"

RUN pip install --no-cache-dir uv==0.13.7 \
    && useradd --create-home --uid 10001 fixflow \
    && mkdir -p /app /data/uploads \
    && chown -R fixflow:fixflow /app /data

WORKDIR /app
USER fixflow

# Dependencies first (cached layer); the lockfile is authoritative (TECH-05).
COPY --chown=fixflow:fixflow pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev

COPY --chown=fixflow:fixflow . .

ENV UPLOAD_DIR=/data/uploads
VOLUME ["/data/uploads"]
EXPOSE 8000

# Applies migrations, then serves (TECH-06). Worker count is configurable (SEC-07).
ENTRYPOINT ["sh", "./docker-entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
