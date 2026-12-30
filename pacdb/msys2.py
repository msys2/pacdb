import warnings

from .database import Database


def fetch_mingw_db(name: str, db_type: str = "db") -> Database:
    """Download an MSYS2 mingw sync database (e.g. ``"ucrt64"``, ``"clang64"``)."""
    return Database.from_url(name, f"https://mirror.msys2.org/mingw/{name}", db_type)


def fetch_msys_db(arch: str = "x86_64", db_type: str = "db") -> Database:
    """Download an MSYS2 runtime sync database for ``arch``."""
    return Database.from_url("msys", f"https://mirror.msys2.org/msys/{arch}", db_type)


@warnings.deprecated("Use fetch_mingw_db() instead; will be removed in 1.0.0.")
def mingw_db_by_name(name: str, dbtype: str = "db") -> Database:
    """Deprecated alias for :func:`fetch_mingw_db`."""
    return fetch_mingw_db(name, dbtype)


@warnings.deprecated("Use fetch_msys_db() instead; will be removed in 1.0.0.")
def msys_db_by_arch(arch: str = "x86_64", dbtype: str = "db") -> Database:
    """Deprecated alias for :func:`fetch_msys_db`."""
    return fetch_msys_db(arch, dbtype)
