from .database import Database


def mingw_db_by_name(name: str, dbtype: str = "db") -> Database:
    """Download an MSYS2 mingw sync database (e.g. ``"ucrt64"``, ``"clang64"``)."""
    return Database.from_url(name, f"https://mirror.msys2.org/mingw/{name}", dbtype)


def msys_db_by_arch(arch: str = "x86_64", dbtype: str = "db") -> Database:
    """Download an MSYS2 runtime sync database for ``arch``."""
    return Database.from_url("msys", f"https://mirror.msys2.org/msys/{arch}", dbtype)
