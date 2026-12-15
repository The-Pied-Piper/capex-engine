# capex-engine: an open-source capital-expenditure reserve engine in Python

[![CI](https://github.com/The-Pied-Piper/capex-engine/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/The-Pied-Piper/capex-engine/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/downloads/)

**capex-engine computes how much cash to hold for capital expenditure over time.** Each asset or event has a lifetime distribution and a replacement cost. The engine returns the full distribution of spend per period and cumulatively, so any risk level (P90, P95, ...) is a query on the result.

> Status: pre-alpha. The package skeleton, tooling and dependency rules are in place; the engine itself is built ticket by ticket. The design is in [docs/architecture.md](docs/architecture.md).

The engine assumes nothing about its caller: a web service, a CLI or a notebook all use the same entry points.

## Development

Requires Python 3.12 or newer and [uv](https://docs.astral.sh/uv/getting-started/installation/), or Docker.

```sh
git clone https://github.com/The-Pied-Piper/capex-engine.git
cd capex-engine
./dev.sh setup    # install locked dependencies into .venv
./dev.sh check    # ruff, format check, mypy, import-linter, pytest
```

`./dev.sh help` lists every command. With Docker instead of a local Python: `./dev.sh docker-check`. See [CONTRIBUTING.md](CONTRIBUTING.md).

| Tool | What it enforces |
| --- | --- |
| ruff | lint and formatting |
| mypy (strict) | types for `src` and `tests` |
| import-linter | the layer and plugin rules from the architecture doc (`lint-imports`) |
| pytest | tests, in parallel |
| pre-commit | optional, runs the same checks on each commit (`./dev.sh hooks`) |

CI runs the same checks on Python 3.12 to 3.15, plus a run inside the dev container.

## License

[Apache-2.0](LICENSE)
