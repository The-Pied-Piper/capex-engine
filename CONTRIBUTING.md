# Contributing

## Development with uv

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then run:

```sh
uv sync --extra dev --locked
uv run --extra dev --locked ruff check .
uv run --extra dev --locked ruff format --check .
uv run --extra dev --locked mypy src tests
uv run --extra dev --locked lint-imports
uv run --extra dev --locked python -m pytest
uv build
```

`uv sync` creates a `.venv` in the repository; manual activation is not needed.
The committed lockfile fixes the development environment's dependency versions.
After intentionally changing dependencies, run `uv lock` and commit the updated lockfile.

Optionally, run the same checks on each commit with [pre-commit](https://pre-commit.com): `uv run --extra dev pre-commit install`.

## Development with Python and pip

```sh
python -m venv .venv
source .venv/bin/activate      # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
python -m ruff check .
python -m ruff format --check .
python -m mypy src tests
lint-imports
python -m pytest
python -m build
```

pip does not use the uv lockfile. The tests need the `dev` extra (pytest-xdist).

The `aggregate` cross-check test (`tests/compute/domain/test_aggregate_cross_check.py`) runs only when the `cross-check` dependency group is installed: add `--group cross-check` to `uv sync` and `uv run`. It is skipped otherwise, and CI installs it on 3.12 only.

CI runs on Python 3.12 to 3.15 for pull requests targeting `main` and pushes to `main`. Lint, formatting, type and import checks run once, on 3.12.

## Architecture rules

`docs/architecture.md` is the design, and the import-linter contracts in `pyproject.toml` are its enforced copy: the 92 contracts of `docs/parallel-design/import-contracts.toml`, which `tests/test_import_contracts.py` requires to be equal to the ones in `pyproject.toml`. Change the design, the contracts file and `pyproject.toml` in the same pull request as the code that changes them. The package folders the contracts name exist as empty `__init__.py` files, so every contract resolves, and a new module or package must be given a place by the contracts (several are closed to new modules on purpose). NumPy is allowed only in the compute domain and the numerics halves of the plugins (`numpy-only-in-compute-domain`), and SciPy nowhere (`no-scipy`). import-linter fails on an `ignore_imports` line that matches nothing, unless the contract sets `unmatched_ignore_imports_alerting = "none"`.

## Docstrings

A docstring tells a reader what a module, class or function is and does now.

1. Write in the present tense: one summary line, plus a short paragraph only if the summary is not enough.
2. No change history ("now also", "previously", "replaces"). That belongs in the pull request and in git.
3. Do not restate the signature, types or names. Describe what they cannot show: units, rounding, what a blank means, what it raises.
4. Keep it to the summary line plus about 5 lines. Anything longer is a spec: put it in `docs/` and link it from the docstring.
