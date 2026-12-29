# Checks for the parallel design

These files test the import rules of [docs/parallel-design.md](../parallel-design.md). They are
not engine code and not engine tests. Ruff and pytest do not look at them, and mypy only checks
`src` and `tests`.

| File | What it is |
| --- | --- |
| `import-contracts.toml` | The 92 import-linter contracts of the design. They replace today's 13 contracts in `pyproject.toml` when the milestone's code lands. |
| `gen.py` | Builds a skeleton `capex_engine` package of the planned layout: one stub per planned module, holding only its import lines. |
| `mutate.py` | Adds 134 forbidden imports one at a time. Each must break the contract meant to catch it. |
| `probes.py` | Reads `cases.txt` and adds 222 further probes one at a time (imports in package files, new modules and packages no rule names, other libraries, chains through a new module). Each must break a contract. |
| `cases.txt` | The cases that `probes.py` runs. |
| `needed.py` | Reads `needed.txt` and adds 19 imports the design needs. Each must pass every contract. |
| `needed.txt` | The cases that `needed.py` runs. |

## Running the four checks

Work in a scratch folder, not in the repository, so the generated packages and the copied
`pyproject.toml` stay out of it. `uvx` needs network access.

```sh
mkdir /tmp/design-check && cp docs/parallel-design/* /tmp/design-check/ && cd /tmp/design-check
cp import-contracts.toml pyproject.toml   # the contracts file is the scratch project's pyproject.toml

# 1. The skeleton passes all contracts together. Expected: 92 kept, 0 broken.
python gen.py src
COLUMNS=300 PYTHONPATH=src uvx --from import-linter lint-imports

# 2. Forbidden imports. Expected: 134 mutations, 0 missed.
python mutate.py

# 3. Further probes. Expected: 222 probes, 0 not caught.
python probes.py

# 4. Needed imports. Expected: 19 needed-import cases, 0 blocked.
python needed.py
```

Each script runs `lint-imports` once per case, so checks 2 to 4 take a few minutes.

The checks test the rules against a skeleton, not against real code. What import rules cannot
check is listed at the end of the design document.
