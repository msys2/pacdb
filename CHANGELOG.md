# Changelog

## [Unreleased]

## [v0.9.0]

### Deprecated (still functional; emit `DeprecationWarning`, will be removed in `v1.0.0`)

- `pacdb.vercmp(v1, v2)` -> `pacdb.compare_versions(v1, v2)`
- `Version.vercmp(other)` -> `Version.compare(other)`
- `Database.byname` -> `Database.by_name`
- `Database.get_pkg(pkgname)` -> `Database.get_package(name)`
- `Package.compute_rdepends(dependattr, db)` -> `Package.reverse_depends(kind, db)`
- `Package.compute_requiredby(db)` -> `Package.required_by(db)`
- `Package.compute_optionalfor(db)` -> `Package.optional_for(db)`
- `Package.size` -> `Package.download_size`
- `Package.isize` -> `Package.installed_size`
- `Package.builddate` -> `Package.build_date`
- `Package.desc` -> `Package.description`
- `Package.base64_sig` -> `Package.signature`
- `pacdb.mingw_db_by_name(name, dbtype)` -> `pacdb.fetch_mingw_db(name, db_type)`
- `pacdb.msys_db_by_arch(arch, dbtype)` -> `pacdb.fetch_msys_db(arch, db_type)`

### Changed

- `Database.from_url(name, url, dbtype="db")` keyword parameter renamed to `db_type="db"` (positional callers unaffected).
- `DependEntry` adds `.operator` (alias of `.mod`) and `.description` (alias of `.desc`) properties; existing tuple fields `(name, mod, version_str, desc)` are unchanged.
- `pacdb.__all__` now also exports `EPOCH_SEPS`, `DependEntry`, `DependKind`, and `Depends`.
- `Package.reverse_depends(kind=...)` is typed with `DependKind` (`Literal["depends", "makedepends", "checkdepends", "optdepends", "conflicts", "provides", "replaces"]`).

### Fixed

- `Version`: multi-zero epochs (`00:1.0-1`, `00~1.0-1`), multi-segment `pkgrel` (`1.0-1.01`, `1.0-1_01`), and empty epochs (`:1.0-1`, `~1.0-1`) now parse, canonicalize, and hash consistently with equality.

## [v0.3.0] (changes since v0.1.0)

### Breaking Changes

- **Python 3.14+ required** (`requires-python = ">=3.14"`). `zstandard` dependency and `ExtTarFile` removed; stdlib `tarfile` handles zstd natively.
- **`Package.build_date` / `Package.builddate` returns a timezone-aware UTC `datetime`** (`datetime.fromtimestamp(ts, tz=datetime.UTC)`).
  - Migration: compare against timezone-aware datetimes or call `.replace(tzinfo=None)` if a naive UTC value is required.
- **`Package.db` is `Database | None`** (`None` for packages created via `Package.from_file()`).
  - Migration: narrow `if pkg.db is not None:` before accessing `pkg.db.url`.

### Added

- `Database.__len__` returns the number of packages in the database.
- `Package.from_file(filename=None, fileobj=None)` accepts a seekable `fileobj` without `filename`.

### Fixed

- Dependency descriptions containing `": "` now split with `split(": ", 1)` instead of `rsplit(": ", 1)`.
- `Package.reverse_depends` / `compute_rdepends` uses `db is None` instead of truthiness (safe with empty `Database`).

### Performance / Structure

- `Database` lazily builds an immutable reverse-dependency index (`MappingProxyType[str, frozenset[str]]`) when querying `self.db` (assumes `by_name` is not mutated after the first index build).
- Module split into `pacdb/{version,depends,package,database,msys2}.py` with public re-exports in `pacdb/__init__.py`.
