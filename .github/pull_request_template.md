## What changes and why

## How it was checked

- [ ] `ruff check .`, `ruff format --check .` and `mypy` pass
- [ ] `pytest` passes, and new behaviour has a test
- [ ] Dashboard changes: `npm run lint`, `npm test` and `npm run build` pass
- [ ] Rule changes: a positive and a negative test exist, and the held-out set was not used for tuning
- [ ] Documentation matches the new behaviour
