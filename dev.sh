#!/usr/bin/env bash
# Developer entry point. Runs the same checks as CI. Usage: ./dev.sh <command> [args]
set -euo pipefail
cd "$(dirname "$0")"

UV_RUN=(uv run --locked --extra dev)

usage() {
  cat <<'USAGE'
Usage: ./dev.sh <command> [args]

Setup
  setup        Create .venv and install locked dependencies (uv sync)
  hooks        Install the pre-commit git hooks
  lock         Update uv.lock after changing dependencies

Checks (what CI runs)
  lint         ruff check
  fmt          ruff format (rewrites files)
  fmt-check    ruff format --check
  types        mypy src tests
  layers       import-linter contracts
  test [args]  pytest, extra args go to pytest (e.g. ./dev.sh test -n 0 -k renewal)
  check        lint + fmt-check + types + layers + test

Build
  build        Build the sdist and wheel into dist/

Docker (no local Python needed)
  docker-check  Run `check` in the container
  docker-shell  Open a shell in the container
  docker-build  Build the dev image
USAGE
}

cmd="${1:-help}"
shift || true

case "$cmd" in
  setup) uv sync --extra dev --locked ;;
  hooks) "${UV_RUN[@]}" pre-commit install ;;
  lock) uv lock ;;
  lint) "${UV_RUN[@]}" ruff check . ;;
  fmt) "${UV_RUN[@]}" ruff format . ;;
  fmt-check) "${UV_RUN[@]}" ruff format --check . ;;
  types) "${UV_RUN[@]}" mypy src tests ;;
  layers)
    # The contracts name modules that do not exist yet; they switch on with the composition root.
    if [ -f src/capex_engine/factory.py ]; then
      "${UV_RUN[@]}" lint-imports
    else
      echo "layers: skipped (src/capex_engine/factory.py does not exist yet)"
    fi
    ;;
  test) "${UV_RUN[@]}" python -m pytest "$@" ;;
  check)
    "$0" lint
    "$0" fmt-check
    "$0" types
    "$0" layers
    "$0" test "$@"
    ;;
  build) uv build ;;
  docker-check) docker compose run --rm --build -T dev ./dev.sh check ;;
  docker-shell) docker compose run --rm --build dev bash ;;
  docker-build) docker compose build dev ;;
  help | -h | --help) usage ;;
  *)
    echo "Unknown command: $cmd" >&2
    usage >&2
    exit 1
    ;;
esac
