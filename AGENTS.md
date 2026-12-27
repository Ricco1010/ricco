# ricco

A Python ETL & geospatial utility library. Published to PyPI as `ricco`. Version `3.0.0` (source of truth: `src/ricco/__init__.py`).

## Setup

```bash
pip install -e ".[test]"
```

- Requires Python `>=3.10,<3.14`; CI tests 3.10–3.13. On Linux, GDAL system packages are needed (`sudo apt-get install -y libgdal-dev gdal-bin`).
- A project-local `.venv` (CPython 3.13, created with `uv`, `.[test]` installed) already exists on this machine; it is gitignored. Windows: `.venv/Scripts/python.exe`; elsewhere: `.venv/bin/python`.
- `src/` layout — install the package (editable) before importing `ricco`.
- Extras: `test` (pylint, pytest, pytest-cov, ruff), `docs` (Sphinx stack), `dev` (bump2version, devpi), `oss` (oss2), `sftp` (paramiko).

## Commands

```bash
# Run all tests
pytest -v
pytest -q                      # baseline: 100 tests pass

# Run a single test file / function
pytest tests/test_base.py -v
pytest tests/test_base.py::test_is_empty -v

# Lint (ruff config in pyproject.toml)
ruff check src/ricco/

# Sort imports (ruff isort, force-single-line)
ruff check --select I --fix src/ricco/

# Version bump (updates src/ricco/__init__.py and doc/source/conf.py, commits locally)
bump2version patch   # or minor / major

# Build docs
cd doc && make html   # needs .[docs]
```

## Project Structure

- `src/ricco/__init__.py` — `__version__` and most public re-exports.
- `src/ricco/base.py` — core helpers (`is_empty`, `ensure_list`, `ensure_ext`, date/time formatting, ...).
- `src/ricco/etl/` — reading/writing files and table transforms:
  - `extract.py` (`rdf`, `rdf_by_dir`, `read_all_sheets`), `load.py` (`to_file`, `to_csv_by_line`), `file.py` (`file_to_x`, `split2x`, `reshape_files`), `transformer.py`, `graph.py`, `stat.py`, `entropy.py`, `data_reporter.py`.
  - `etl/__init__.py` holds `ALL_EXTS` (supported file extensions).
- `src/ricco/geometry/` — `df.py` (GeoDataFrame helpers), `util.py` (geometry format detection/conversion), `topology.py` (validation/repair), `coord_trans.py` (WGS84/GCJ-02/BD-09 transforms).
- `src/ricco/util/` — `strings.py`, `dt.py` (`DT`, date helpers), `district.py` (`District`, region lookups), `assertion.py`, `decorator.py` (`timer`, `progress`, `process_multi`, ...), `os.py`, `id_number.py`, `phone_number.py`, `docx.py`, `kdtree.py`, `media.py`, `address_tools.py`, `building_address.py`, `postcode.py`, `random.py`, `id_generator.py`, `util.py`.
- `src/ricco/geocode/` — Baidu/Amap geocoding over HTTP (`geocode.py`, `request.py`, `parallel.py`, `amap.py`, `baidu.py`).
- `src/ricco/fs/` — Aliyun OSS (`oss.py`) and SFTP (`sftp.py`) helpers.
- `src/ricco/resource/` — bundled data (`bd_region.csv`, `postcode.csv`, `stopwords.txt`) and lookup tables; resource files are located with `resource_path()` (`os.path.join(__path__[0], filename)`).
- `tests/` — plain pytest tests (14 files, 100 tests at baseline).
- `doc/` — Sphinx docs (`doc/source/*.rst`, `conf.py`).
- `.github/workflows/` — `pytest.yml` (push), `doc_deploy.yml` (push to `master` → gh-pages), `to_pypi.yml` (GitHub release).

## Key Conventions

- **Lint**: ruff with `line-length = 80`, `select = ["E", "F", "W", "I"]`, `ignore = ["E111", "E114"]`; `F401` ignored in `__init__.py`; isort `force-single-line = true`, `known-first-party = ["test", "ricco"]`.
- **Indentation**: 2 spaces in both `src/` and `tests/` (not 4) — this is why E111/E114 are ignored; do not reformat to 4 spaces.
- **Imports**: one import per line (`from x import a`, then `from x import b`), grouped stdlib / third-party / first-party.
- **Types**: modern Python 3.10+ syntax (`X | Y`, `list[str]`); the codebase was modernized in b9a2e96, so `typing.Union` is not used.
- **Style**: single quotes, Chinese docstrings/comments, plain `pytest` functions with direct asserts (no fixture framework).
- **Version**: `__version__ = '3.0.0'` in `src/ricco/__init__.py` is the single source; `bump2version` syncs `doc/source/conf.py` (`release`) and commits locally (`commit = True`, `tag = False`).
- **Dependencies**: declared in `pyproject.toml`; `requires-python = ">=3.10,<3.14"`; `pandas>=1.5,<3`.
- **CI**: push runs pytest on Ubuntu with Python 3.10–3.13 after apt-installing `libgdal-dev gdal-bin`; ruff runs with `continue-on-error: true`. PyPI publish happens on a published GitHub release.

## Gotchas

- `src/ricco/local.py` (the author's personal local dataset config) was removed from the repo and is now gitignored (`.gitignore`: `src/ricco/local.py`); never commit personal local config. If a local file is added back, don't import it from `src/ricco/__init__.py`.
- `import ricco` eagerly imports nearly all submodules (pandas, geopandas, shapely, pandarallel, ...), so it is heavy; keep new top-level imports light and side-effect-free.
- `src/ricco/geometry/topology.py:16` calls `warnings.filterwarnings('ignore', category=ShapelyDeprecationWarning)` at import time, mutating global warning filters.
- `oss2` (`src/ricco/fs/oss.py`) and `paramiko` (`src/ricco/fs/sftp.py`) are imported lazily inside functions and declared as optional extras (`ricco[oss]`, `ricco[sftp]`); install them to use OSS/SFTP (`import ricco` works without them).
- Bundled data: `.gitignore` ignores `src/ricco/*/*.csv` except `resource/bd_region.csv` and `resource/postcode.csv` (`stopwords.txt` is whitelisted). New bundled data needs a `.gitignore` exception and a `[tool.setuptools.package-data]` entry.
- Baseline: 100 tests pass (~7 warnings); `ruff check src/ricco/` reports 58 pre-existing errors (6 auto-fixable) and CI lint is non-blocking. Do not mix broad lint cleanup into functional changes.
- `pandas 3.x` is outside the declared range, and `src/ricco/util/dt.py:13` imports the private `pandas._libs.tslibs.parsing.DateParseError` — pandas upgrades are risky.
- Tests are local/offline; network-dependent modules (`geocode/`, `fs/`) are untested — do not add tests that call real Baidu/Amap/OSS/SFTP services.
- `ISSUE.md` at repo root (untracked) is a prior audit list of 36 known issues; it is reference only, not package content.
- `.mimocode/` (prior agent's plans/tooling), `.idea/`, `.venv/` are local and gitignored.
