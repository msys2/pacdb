# pacdb

Pure-Python library for reading pacman sync databases (`.db` / `.files`) and package archives (`.pkg.tar.*`), with helpers for MSYS2 repositories.

Requires Python 3.14+ and has no runtime dependencies (compressed archives, including zstd, are handled via the standard library `tarfile` module).

## Installation

```bash
pip install pacdb
```

or with [uv](https://docs.astral.sh/uv/):

```bash
uv add pacdb
```

In MSYS2 environment use:

```bash
pacboy -S python-pacdb
```

## Usage

### Load a sync database

Open a local database file or any seekable binary stream:

```python
import pacdb

db = pacdb.Database("ucrt64", filename="ucrt64.files")

with open("ucrt64.db", "rb") as f:
    db_from_stream = pacdb.Database("ucrt64", fileobj=f)
```

Or download directly from a mirror URL (or via the MSYS2 helpers):

```python
import pacdb

db = pacdb.Database.from_url("core", "https://mirror.example.org/core/os/x86_64", db_type="db")
ucrt64 = pacdb.fetch_mingw_db("ucrt64", "files")
msys64 = pacdb.fetch_msys_db("x86_64", "files")
```

> `Database.from_url()` reads the entire archive into memory with no timeout, retry, or caching (MSYS2 staging repos can reuse versions with updated contents). If you need hardened downloads, fetch the bytes yourself and pass a seekable `fileobj` to `Database()`.

### Inspect packages and archives

`Database` supports lookup by name (`get_package`), membership checks (`in` for both `str` and `Package`), and iteration:

```python
pkg = db.get_package("mingw-w64-ucrt-x86_64-python")
if pkg is not None:
    print(pkg.name, pkg.base or pkg.name, pkg.version, pkg.filename)
    print(pkg.build_date)  # timezone-aware UTC datetime (or None)
    print(pkg.files[:5])  # populated when reading a .files database
```

Read a standalone package archive with `Package.from_file()` (accepts `filename`, `fileobj`, or both):

```python
pkg = pacdb.Package.from_file("demo-1.0-1-x86_64.pkg.tar.zst")
assert pkg.db is None
print(pkg.name, pkg.version, pkg.files)
```

Important contract details:

- `Package.base` returns `None` when `%BASE%` is absent (pacman uses `pkg.name` in that case).
- `Package.build_date` returns a **timezone-aware UTC** `datetime` (breaking change compared to `0.1.0`, which returned a naive UTC `datetime`).
- `Package.db` is `None` for packages created with `Package.from_file()`.

### Dependencies and reverse dependencies

Dependency properties (`depends`, `makedepends`, `checkdepends`, `optdepends`, `conflicts`, `provides`, `replaces`) return `dict[str, set[DependEntry]]`, where each `DependEntry` exposes `name`, `operator`, `version_str`, `description`, and lazily parsed `version`.

```python
pkg = db.get_package("mingw-w64-ucrt-x86_64-python")
assert pkg is not None

required_by = pkg.required_by()
optional_for = pkg.optional_for()
make_rdeps = pkg.reverse_depends("makedepends")

# Optionally pass any Iterable[Package] instead of querying self.db:
subset = [p for p in db if p.name.startswith("mingw-w64-ucrt-x86_64-python-")]
py_required_by = pkg.required_by(subset)
```

- Reverse-dependency matching succeeds when `self.name` or any name in `self.provides` appears as a key in the candidate package's dependency dict; **version constraints are ignored**.
- When querying `self.db` with a standard dependency attribute (`DependKind`), `Database` lazily builds an immutable reverse index (`MappingProxyType[str, frozenset[str]]`) so repeated lookups are fast and safe under free-threading. This assumes `db.by_name` is not mutated after the index is first built.

### Version comparison

`Version` and `compare_versions()` implement pacman/rpmvercmp ordering and support both Arch (`:`) and MSYS2 (`~`) epoch separators (`pacdb.EPOCH_SEPS`):

```python
import pacdb

assert pacdb.compare_versions("1.0-1", "1.0-2") == -1
assert pacdb.compare_versions("1~1.0-1", "1:1.0-1") == 0

v = pacdb.Version("1~01.02-03")
assert v.canonicalize() == "1:1.2-3"
assert v > "0.9-1"
```

See [CHANGELOG.md](CHANGELOG.md) for deprecated aliases and migration notes.

## Examples

- [examples/both_toml_tomli.py](examples/both_toml_tomli.py) — find packages depending on both `python-toml` and `python-tomli`.
- [examples/mingw64_ucrt64.py](examples/mingw64_ucrt64.py) — compare package sets between `mingw64` and `ucrt64`.
- [examples/pacmirror.py](examples/pacmirror.py) — mirror packages from a remote sync database using `Database.from_url()`.
- [examples/pacmirror_rsync.py](examples/pacmirror_rsync.py) — mirror packages listed in a local sync database via `rsync`.

## Development

### Requirements

- Python 3.14+
- uv 0.14+
- prek 0.6+

### Setup pre-commit hooks

You can install hooks to automatically run the validation checks:

```shell
prek install
```

### Install dependencies

This will install project's dependencies

```bash
uv sync
```

### Basic workflow

```bash
# Run pre-commit checks for changed files
prek

# Run all pre-commit checks
prek --all-files

# Run format
uv run ruff format --check .

# Run lint
uv run ruff check .

# Run typecheck
uv run ty check

# Run tests
uv run pytest
```

### Building

Build both sdist and wheel package:

```bash
uv run build
```

The output will be in the `dist/` directory.
