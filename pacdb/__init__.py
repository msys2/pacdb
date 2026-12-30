"""Pure-Python reader for pacman sync databases and package archives."""

from .database import Database
from .depends import DependEntry, Depends
from .msys2 import (
    fetch_mingw_db,
    fetch_msys_db,
    mingw_db_by_name,  # ty: ignore[deprecated]
    msys_db_by_arch,  # ty: ignore[deprecated]
)
from .package import DependKind, Package
from .version import (
    EPOCH_SEPS,
    Version,
    compare_versions,
    vercmp,  # ty: ignore[deprecated]
)

__all__ = [
    "EPOCH_SEPS",
    "Database",
    "DependEntry",
    "DependKind",
    "Depends",
    "Package",
    "Version",
    "compare_versions",
    "fetch_mingw_db",
    "fetch_msys_db",
    "mingw_db_by_name",
    "msys_db_by_arch",
    "vercmp",
]
