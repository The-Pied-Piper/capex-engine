# Contributing

## Development with dev.sh

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then:

```sh
./dev.sh setup     # create .venv from the lockfile
./dev.sh check     # ruff, format check, mypy, import-linter, pytest: what CI runs
./dev.sh help      # every command
./dev.sh hooks     # optional: run the checks on each commit (pre-commit)
```

`dev.sh` is a thin wrapper over `uv run --locked --extra dev ...`; run those commands directly if you prefer.
The committed `uv.lock` fixes the development environment. After intentionally changing dependencies, run `./dev.sh lock` and commit the updated lockfile.

## Development in Docker

With Docker and no local Python:

```sh
./dev.sh docker-check    # run all checks in the container
./dev.sh docker-shell    # a shell in the container, source mounted from your checkout
```

## Development with Python and pip

```sh
python -m venv .venv
source .venv/bin/activate      # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
python -m ruff check .
python -m ruff format --check .
python -m mypy src tests
lint-imports   # only once src/capex_engine/factory.py exists
python -m pytest
```

pip does not use the uv lockfile.

## Architecture rules

`docs/architecture.md` is the design, and the import-linter contracts in `pyproject.toml` are its enforced copy. Change both in the same pull request as the code that changes the design. `./dev.sh layers` skips the contracts until `src/capex_engine/factory.py` exists, because they name modules that are not written yet; the PR that adds the factory must make them pass. When a kernel first needs SciPy, add the `ignore_imports` line described next to the `scipy-contained` contract.

## Docstrings

A docstring tells a reader what a module, class or function is and does now.

1. Write in the present tense: one summary line, plus a short paragraph only if the summary is not enough.
2. No change history ("now also", "previously", "replaces"). That belongs in the pull request and in git.
3. Do not restate the signature, types or names. Describe what they cannot show: units, rounding, what a blank means, what it raises.
4. Keep it to the summary line plus about 5 lines. Anything longer is a spec: put it in `docs/` and link it from the docstring.
