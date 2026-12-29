# Development

## Checks

```powershell
pip install -e ".[dev]" -c constraints.txt
ruff check . ; ruff format --check . ; mypy
pytest -n auto --cov
pip-audit --skip-editable

npm --prefix frontend ci
npm --prefix frontend run lint
npm --prefix frontend test
npm --prefix frontend run build
npx --prefix frontend playwright install chromium
npm --prefix frontend run e2e
```

The browser tests start their own gateway on port 8799 and need the built dashboard. `SHIELD_PYTHON` selects another interpreter than `.venv`.

For work on the dashboard, run `mcp-shield demo` and, in a second terminal, `npm --prefix frontend run dev`.

## Benchmark

```powershell
python -m benchmarks.run       # measures, about one minute
python -m benchmarks.misses    # explains every miss, fails on an enforcement defect
python -m benchmarks.charts    # draws the charts, standard library only
```

## Regenerate the visuals

While `mcp-shield demo` runs with an empty database:

```powershell
node scripts/capture.mjs <console token> docs/assets/screenshots
node scripts/record_demo.mjs <console token> recording
ffmpeg -ss 1 -i recording/<file>.webm -vf "fps=6,scale=900:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=64:stats_mode=diff[p];[b][p]paletteuse=dither=none:diff_mode=rectangle" docs/assets/demo.gif
```

Afterwards:

```powershell
node scripts/render_diagrams.mjs <path to mermaid.min.js>
node scripts/render_brand.mjs
```

## Documentation

```powershell
pip install -e ".[docs]" -c constraints.txt
mkdocs serve
```

The [site](https://miladmohammadi-ai.github.io/mcp-shield/) is published only by starting the workflow *Publish documentation* by hand.

## Dependency updates

Dependabot proposes updates every week. Major versions are reviewed one by one and not merged automatically.

One update is known to fail: TypeScript 6.0.3 to 7.1.2, tried on 29 December 2026. The current `typescript-eslint` 8.79.0 only accepts TypeScript below 6.1, so Dependabot could not resolve the packages and its job is marked as failed. TypeScript stays at 6.0.3 until `typescript-eslint` supports version 7. The dashboard itself is not affected.
