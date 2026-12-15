# Development and CI image: Python plus uv, with the locked dependencies installed.
# The source is not copied in; compose.yaml mounts it. Build: ./dev.sh docker-build
ARG PYTHON_VERSION=3.12
FROM python:${PYTHON_VERSION}-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /uvx /bin/

ENV UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Dependencies first, so this layer is cached until the lockfile changes.
COPY pyproject.toml uv.lock README.md LICENSE ./
RUN mkdir -p src/capex_engine && touch src/capex_engine/__init__.py \
    && uv sync --extra dev --locked --no-editable --no-install-project \
    && rm -rf src

CMD ["bash"]
