# Contributing

Thank you for helping. Bug reports, missed attacks, false alarms and documentation fixes are all welcome.

## Set up

```powershell
python -m venv .venv
.venv\Scripts\activate          # Linux and macOS: source .venv/bin/activate
pip install -e ".[dev]" -c constraints.txt
npm --prefix frontend ci
```

## Before you open a pull request

```powershell
ruff check .
ruff format --check .
mypy
pytest -n auto
npm --prefix frontend run lint
npm --prefix frontend test
npm --prefix frontend run build
```

Use [Conventional Commits](https://www.conventionalcommits.org), for example `fix: reject expired approvals`. Every change in behaviour needs a test. A change to a security decision needs a test in `tests/security` that fails without it.

## Inspection rules

1. Add the rule in `src/mcp_shield/inspection/rules.py` with an explanation and a recommendation.
2. Add one text that must match and one similar harmless text that must not.
3. Tune only on `benchmarks/datasets/dev_tools.json` and `train_tools.json`. **Do not read or tune on the held-out files.** The benchmark refuses to run if they change.

## Rules for test data

Use synthetic data only. Do not add real credentials, real personal data, or tests that contact external systems.

By contributing you agree that your work is published under the [MIT license](https://github.com/MiladMohammadi-AI/mcp-shield/blob/main/LICENSE) and that you follow the [code of conduct](https://github.com/MiladMohammadi-AI/mcp-shield/blob/main/CODE_OF_CONDUCT.md).
