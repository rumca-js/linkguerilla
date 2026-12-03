FROM python:3.12-slim AS python-base

ENV POETRY_VERSION=1.8.2 \
    POETRY_HOME=/opt/poetry \
    POETRY_VENV=/opt/poetry-venv \
    POETRY_CACHE_DIR=/opt/.cache \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Stage 1: Install Poetry in an isolated venv
FROM python-base AS poetry-base

RUN python3 -m venv "$POETRY_VENV" \
    && "$POETRY_VENV/bin/pip" install --no-cache-dir -U pip setuptools \
    && "$POETRY_VENV/bin/pip" install --no-cache-dir "poetry==${POETRY_VERSION}"

# Stage 2: Application image
FROM python-base AS app

COPY --from=poetry-base "${POETRY_VENV}" "${POETRY_VENV}"
ENV PATH="${PATH}:${POETRY_VENV}/bin"

WORKDIR /app

# Install dependencies first for layer caching
COPY poetry.lock pyproject.toml README.md ./
RUN poetry check \
    && poetry install --no-interaction --no-cache --without dev --no-root

# Copy application source
COPY . /app

RUN mkdir -p /app/data /app/import \
    && chmod +x /app/docker-entrypoint.sh

EXPOSE 5000

ENTRYPOINT ["/app/docker-entrypoint.sh"]
